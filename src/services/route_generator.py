"""
Orquestador principal de generación de rutas.
Optimizado para ejecución paralela de clusters.
"""
import logging
import time
from datetime import datetime
from typing import List, Dict, Tuple
import concurrent.futures

from src.models import (
    Ficha, Colegio, Ruta, AlumnoEnRuta, 
    Estadisticas, ResultadoGeneracion
)
from src.services.firebase_service import FirebaseService
from src.services.osrm_service import OSRMService
from src.services.clustering import ClusteringService
from src.services.vrp_optimizer import VRPOptimizer

logger = logging.getLogger(__name__)


class RouteGenerator:
    """Generador principal de rutas escolares."""

    def __init__(
        self,
        firebase: FirebaseService,
        osrm: OSRMService,
        clustering: ClusteringService,
        vrp: VRPOptimizer
    ):
        self.firebase = firebase
        self.osrm = osrm
        self.clustering = clustering
        self.vrp = vrp
        self.warnings: List[str] = []

    def generar_rutas(
        self, 
        id_colegio: str, 
        usuario_ejecutor: str
    ) -> ResultadoGeneracion:
        """
        Genera todas las rutas para un colegio.
        """
        inicio = time.time()
        self.warnings = []
        
        self.firebase.actualizar_estado(id_colegio, "INICIADO", 10, "Leyendo datos...")
        
        # 1. Leer datos
        logger.info(f"Leyendo datos para colegio {id_colegio}")
        fichas_raw = self.firebase.get_fichas(id_colegio)
        colegio_data = self.firebase.get_colegio(id_colegio)
        if not fichas_raw:
            self.firebase.actualizar_estado(id_colegio, "ERROR", 0, "No hay fichas")
            raise ValueError(f"No hay fichas para el colegio {id_colegio}")
        
        if not colegio_data:
            self.firebase.actualizar_estado(id_colegio, "ERROR", 0, "Colegio no existe")
            raise ValueError(f"No existe el colegio {id_colegio}")

        # LIMPIEZA: Eliminar rutas antiguas y resetear contador para generación limpia
        logger.info(f"Limpiando rutas antiguas para {id_colegio}")
        self.firebase.limpiar_rutas_colegio(id_colegio)
        max_id = 0
        
        # 2. Parsear datos
        fichas = [Ficha.from_dict(k, v) for k, v in fichas_raw.items()]
        colegio = Colegio.from_dict(id_colegio, colegio_data)
        
        self.firebase.actualizar_estado(id_colegio, "PROCESANDO", 20, f"Procesando {len(fichas)} estudiantes")
        logger.info(f"Total fichas: {len(fichas)}")
        
        # 3. Separar por tipo
        fichas_entrada = [f for f in fichas if f.es_entrada()]
        fichas_salida = [f for f in fichas if f.es_salida()]
        
        logger.info(f"Fichas entrada/completo: {len(fichas_entrada)}")
        logger.info(f"Fichas salida: {len(fichas_salida)}")
        
        # 4. Generar rutas
        self.firebase.actualizar_estado(id_colegio, "PROCESANDO", 30, "Generando rutas de entrada (paralelo)...")
        rutas_entrada = self._generar_rutas_tipo(
            fichas_entrada, colegio, "entrada", max_id, id_colegio
        )
        
        self.firebase.actualizar_estado(id_colegio, "PROCESANDO", 60, "Generando rutas de salida (paralelo)...")
        
        nuevo_max_id = max_id + len(rutas_entrada)
        
        rutas_salida = self._generar_rutas_tipo(
            fichas_salida, colegio, "salida", nuevo_max_id, id_colegio
        )
        
        todas_rutas = rutas_entrada + rutas_salida
        
        self.firebase.actualizar_estado(id_colegio, "GUARDANDO", 90, f"Guardando {len(todas_rutas)} rutas...")
        
        # 5. Guardar en Firebase
        rutas_dict = {r.id: r.to_dict() for r in todas_rutas}
        self.firebase.guardar_rutas_batch(id_colegio, rutas_dict)
        
        nuevo_max_id_final = max_id + len(todas_rutas)
        self.firebase.actualizar_max_id(id_colegio, nuevo_max_id_final)
        
        # 6. Calcular estadísticas
        tiempo_ejecucion = time.time() - inicio
        total_asignados = sum(r.num_estudiantes() for r in todas_rutas)
        
        # Calcular desglose de estudiantes por tipo de servicio
        # "entrada/salida"=Completo, "salida"=Solo Salida, "entrada"=Solo Entrada
        count_completo = sum(1 for f in fichas if f.tipoMarker == "entrada/salida")
        count_entrada = sum(1 for f in fichas if f.tipoMarker == "entrada")
        count_salida = sum(1 for f in fichas if f.tipoMarker == "salida")
        
        estadisticas = Estadisticas(
            estudiantesCompleto=count_completo,
            estudiantesSoloEntrada=count_entrada,
            estudiantesSoloSalida=count_salida,
            estudiantesDobleRuta=0, # TODO: Requiere campo tipoServicio para distinguir de Completo
            rutasEntrada=len(rutas_entrada),
            rutasSalida=len(rutas_salida),
            promedioEstudiantesPorRuta=total_asignados / len(todas_rutas) if todas_rutas else 0,
            tiempoEjecucion=tiempo_ejecucion
        )
        
        # 7. Guardar historial
        timestamp = int(datetime.now().timestamp() * 1000)
        historial = {
            "metadata": {
                "timestamp": timestamp,
                "fechaHora": datetime.now().isoformat(),
                "usuarioEjecutor": usuario_ejecutor,
                "totalEstudiantes": len(fichas),
                "totalRutasGeneradas": len(todas_rutas),
                "tiempoEjecucion": tiempo_ejecucion
            },
            "estadisticas": estadisticas.to_dict(),
            # "rutasGeneradas": rutas_dict,  <-- ELIMINADO: Demasiado pesado para guardar en un solo nodo
            "warnings": self.warnings,
            "errores": []
        }
        
        historial_path = self.firebase.guardar_historial(id_colegio, timestamp, historial)
        
        self.firebase.actualizar_estado(id_colegio, "COMPLETADO", 100, f"Generación exitosa: {len(todas_rutas)} rutas")
        
        return ResultadoGeneracion(
            mensaje=f"Se generaron {len(todas_rutas)} rutas exitosamente",
            idColegio=id_colegio,
            totalFichasLeidas=len(fichas),
            totalEstudiantesProcesados=total_asignados,
            totalRutasGeneradas=len(todas_rutas),
            porcentajeAsignacion=total_asignados / len(fichas) if fichas else 0,
            noAsignados=[],
            historialPath=historial_path,
            estadisticas=estadisticas,
            warnings=self.warnings
        )

    def _generar_rutas_tipo(
        self,
        fichas: List[Ficha],
        colegio: Colegio,
        tipo: str,
        max_id_inicial: int,
        id_colegio: str
    ) -> List[Ruta]:
        """Genera rutas para un tipo (entrada o salida), procesando clusters en paralelo."""
        if not fichas:
            return []
        
        logger.info(f"Generando rutas de {tipo} para {len(fichas)} estudiantes")
        
        # Preparar coordenadas (depot + estudiantes)
        coordenadas = [(colegio.coordenada.lat, colegio.coordenada.lng)]
        coordenadas.extend([(f.coordenada.lat, f.coordenada.lng) for f in fichas])
        
        # Calcular matriz de tiempos
        matriz = self.osrm.calcular_matriz_tiempos(coordenadas)
        
        # Clustering (excluir depot)
        indices_estudiantes = list(range(1, len(coordenadas)))
        clusters = self.clustering.agrupar_kmeans(
            [coordenadas[i] for i in indices_estudiantes],
            matriz[1:, 1:]  # Submatriz sin depot
        )
        
        # Ajustar para índices reales
        clusters = [[i + 1 for i in c] for c in clusters]
        
        # Ajustar clusters
        clusters = self.clustering.ajustar_clusters(
            clusters, 
            matriz,
            max_tiempo_ruta=90.0
        )
        
        # Generar rutas optimizadas en paralelo
        rutas = []
        
        # Usamos ThreadPoolExecutor para paralelizar
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            futuros = {
                executor.submit(
                    self._procesar_cluster, 
                    cluster, matriz, fichas, colegio, id_colegio, coordenadas
                ): i for i, cluster in enumerate(clusters)
            }
            
            # Recolectar resultados
            resultados_con_indice = []
            for futuro in concurrent.futures.as_completed(futuros):
                try:
                    indice = futuros[futuro]
                    res_rutas, res_warnings = futuro.result()
                    resultados_con_indice.append((indice, res_rutas))
                    self.warnings.extend(res_warnings)
                except Exception as e:
                    logger.error(f"Error procesando cluster: {e}")

        # Ordenar por índice original para determinismo
        resultados_con_indice.sort(key=lambda x: x[0])
        
        # Aplanar y asignar IDs secuenciales
        id_contador = max_id_inicial
        for _, batch_rutas in resultados_con_indice:
            for ruta in batch_rutas:
                id_contador += 1
                ruta.id = f"{id_colegio}{id_contador}"
                rutas.append(ruta)
        
        logger.info(f"Generadas {len(rutas)} rutas de {tipo}")
        return rutas

    def _procesar_cluster(
        self,
        cluster: List[int],
        matriz,
        fichas: List[Ficha],
        colegio: Colegio,
        id_colegio: str,
        coordenadas: List[Tuple[float, float]]
    ) -> Tuple[List[Ruta], List[str]]:
        """
        Procesa un solo cluster: divide (VRP), optimiza (TSP) y crea objetos Ruta.
        Retorna una tupla (lista_de_rutas, lista_de_warnings).
        """
        sub_rutas_cluster = []
        cluster_warnings = []
        
        # Dividir si es necesario
        sub_rutas = self.vrp.dividir_si_necesario(cluster, matriz, 0)
        
        for sr in sub_rutas:
            if len(sr) < 5:
                cluster_warnings.append(f"Ruta con {len(sr)} estudiantes (<5)")
                continue
            
            # Optimizar orden
            orden = self.vrp.optimizar_orden(sr, matriz, 0)
            
            # Crear alumnos en ruta
            alumnos = []
            for pos, idx in enumerate(orden, start=1):
                ficha = fichas[idx - 1]  # Ajustar por depot
                alumnos.append(AlumnoEnRuta(
                    cedula=ficha.cedula,
                    nombreEstudiante=ficha.nombreEstudiante,
                    ordenEnRuta=pos,
                    tipoMarker=ficha.tipoMarker
                ))
            
            ruta = Ruta(
                id="temp",  # Se asignará después
                alumnos=alumnos,
                descRuta="Generado con IA"
            )
            
            # Calcular tiempo estimado
            # Reconstruir coordenadas del path completo
            ruta_coords = [coordenadas[0]] + [coordenadas[i] for i in orden] + [coordenadas[0]]
            tiempo = self.osrm.calcular_tiempo_ruta(ruta_coords)
            ruta.tiempoEstimado = tiempo
            
            if tiempo > 80:
                cluster_warnings.append(f"Ruta con {len(alumnos)} est. tiempo: {tiempo:.1f} min")
            
            sub_rutas_cluster.append(ruta)
            
        return sub_rutas_cluster, cluster_warnings
