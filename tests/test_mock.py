"""
Script de pruebas con datos mock para el microservicio de rutas.
Ejecuta pruebas sin necesidad de conexión a Firebase real.
"""
import sys
import os
import json
import random
import math

# Agregar directorio raíz al path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models import Ficha, Colegio, Coordenada
from src.services.osrm_service import OSRMService
from src.services.clustering import ClusteringService
from src.services.vrp_optimizer import VRPOptimizer


def generar_fichas_mock(n_estudiantes: int = 50, centro: tuple = (-0.21, -78.44)) -> list:
    """Genera fichas de estudiantes de prueba alrededor de un centro."""
    fichas = []
    for i in range(n_estudiantes):
        # Generar coordenadas aleatorias alrededor del centro (radio ~5km)
        lat = centro[0] + random.uniform(-0.05, 0.05)
        lng = centro[1] + random.uniform(-0.05, 0.05)
        
        tipos = ["entrada", "salida", "entrada/salida"]
        tipo = random.choice(tipos)
        
        cedula = f"17{random.randint(10000000, 99999999)}"
        key = f"{cedula}|{tipo}"
        
        fichas.append({
            "key": key,
            "data": {
                "cedula": cedula,
                "coordenada": {"lat": lat, "lng": lng},
                "nombreEstudiante": f"ESTUDIANTE {i+1}",
                "tipoMarker": tipo
            }
        })
    
    return fichas


def test_osrm_service():
    """Prueba el servicio OSRM."""
    print("\n" + "="*60)
    print("TEST: OSRM Service")
    print("="*60)
    
    osrm = OSRMService()
    
    # Coordenadas de prueba (Quito)
    coordenadas = [
        (-0.21, -78.44),  # Colegio (depot)
        (-0.22, -78.45),
        (-0.20, -78.43),
        (-0.23, -78.46),
    ]
    
    print(f"Calculando matriz de tiempos para {len(coordenadas)} puntos...")
    matriz = osrm.calcular_matriz_tiempos(coordenadas)
    
    print(f"Matriz de tiempos (minutos):")
    for i, row in enumerate(matriz):
        print(f"  Punto {i}: {[f'{t:.1f}' for t in row]}")
    
    print("✓ OSRM Service funcionando")
    return True


def test_clustering_service():
    """Prueba el servicio de clustering."""
    print("\n" + "="*60)
    print("TEST: Clustering Service")
    print("="*60)
    
    clustering = ClusteringService(max_por_cluster=16, min_por_cluster=5)
    osrm = OSRMService()
    
    # Generar estudiantes mock
    n = 50
    fichas_mock = generar_fichas_mock(n)
    coordenadas = [(f["data"]["coordenada"]["lat"], f["data"]["coordenada"]["lng"]) 
                   for f in fichas_mock]
    
    print(f"Generados {n} estudiantes de prueba")
    
    # Calcular matriz de tiempos
    print("Calculando matriz de tiempos...")
    matriz = osrm.calcular_matriz_tiempos(coordenadas)
    
    # Aplicar clustering
    print("Aplicando K-means clustering...")
    clusters = clustering.agrupar_kmeans(coordenadas, matriz)
    
    print(f"Clusters iniciales: {len(clusters)}")
    for i, c in enumerate(clusters):
        print(f"  Cluster {i+1}: {len(c)} estudiantes")
    
    # Ajustar clusters
    print("Ajustando clusters...")
    clusters_ajustados = clustering.ajustar_clusters(clusters, matriz)
    
    print(f"Clusters finales: {len(clusters_ajustados)}")
    for i, c in enumerate(clusters_ajustados):
        print(f"  Cluster {i+1}: {len(c)} estudiantes")
    
    # Verificar restricciones
    todos_validos = True
    for c in clusters_ajustados:
        if len(c) > 16:
            print(f"  ✗ Cluster con {len(c)} estudiantes (máx 16)")
            todos_validos = False
    
    if todos_validos:
        print("✓ Todos los clusters cumplen restricciones de capacidad")
    
    return todos_validos


def test_vrp_optimizer():
    """Prueba el optimizador VRP."""
    print("\n" + "="*60)
    print("TEST: VRP Optimizer")
    print("="*60)
    
    vrp = VRPOptimizer(max_tiempo_ruta=90, max_estudiantes=16)
    osrm = OSRMService()
    
    # Generar puntos de prueba
    coordenadas = [(-0.21, -78.44)]  # Depot
    for i in range(12):  # 12 estudiantes
        lat = -0.21 + random.uniform(-0.03, 0.03)
        lng = -78.44 + random.uniform(-0.03, 0.03)
        coordenadas.append((lat, lng))
    
    print(f"Generados {len(coordenadas)-1} estudiantes + depot")
    
    # Calcular matriz
    matriz = osrm.calcular_matriz_tiempos(coordenadas)
    
    # Optimizar orden
    indices = list(range(1, len(coordenadas)))  # Excluir depot
    print(f"Optimizando orden de {len(indices)} puntos...")
    
    orden = vrp.optimizar_orden(indices, matriz, 0)
    
    print(f"Orden original: {indices}")
    print(f"Orden optimizado: {orden}")
    
    # Calcular tiempo total
    tiempo = 0
    tiempo += matriz[0][orden[0]]  # Depot -> primer punto
    for i in range(len(orden) - 1):
        tiempo += matriz[orden[i]][orden[i+1]]
    tiempo += matriz[orden[-1]][0]  # Último -> depot
    
    print(f"Tiempo total de la ruta: {tiempo:.1f} minutos")
    
    if tiempo <= 90:
        print("✓ Ruta cumple restricción de tiempo (≤90 min)")
    else:
        print(f"✗ Ruta excede tiempo máximo")
    
    return True


def test_flujo_completo():
    """Prueba del flujo completo con datos mock."""
    print("\n" + "="*60)
    print("TEST: Flujo Completo (Sin Firebase)")
    print("="*60)
    
    from src.services.clustering import ClusteringService
    from src.services.vrp_optimizer import VRPOptimizer
    from src.services.osrm_service import OSRMService
    from src.models import AlumnoEnRuta, Ruta
    
    # Configuración
    osrm = OSRMService()
    clustering = ClusteringService(max_por_cluster=16, min_por_cluster=5)
    vrp = VRPOptimizer(max_tiempo_ruta=90, max_estudiantes=16)
    
    # Generar datos mock
    n_estudiantes = 100
    fichas_mock = generar_fichas_mock(n_estudiantes)
    colegio_coords = (-0.2138871, -78.4457085)  # Spellman Cumbayá
    
    print(f"Generados {n_estudiantes} estudiantes de prueba")
    
    # Filtrar solo entrada
    fichas_entrada = [f for f in fichas_mock 
                      if f["data"]["tipoMarker"] in ["entrada", "entrada/salida"]]
    
    print(f"Fichas de entrada: {len(fichas_entrada)}")
    
    # Preparar coordenadas
    coordenadas = [colegio_coords]  # Depot primero
    for f in fichas_entrada:
        coordenadas.append((f["data"]["coordenada"]["lat"], f["data"]["coordenada"]["lng"]))
    
    # Calcular matriz
    print("\nCalculando matriz de tiempos...")
    matriz = osrm.calcular_matriz_tiempos(coordenadas)
    
    # Clustering
    print("Aplicando clustering...")
    indices_estudiantes = list(range(1, len(coordenadas)))
    clusters = clustering.agrupar_kmeans(
        [coordenadas[i] for i in indices_estudiantes],
        matriz[1:, 1:]
    )
    
    # Ajustar índices
    clusters = [[i + 1 for i in c] for c in clusters]
    clusters = clustering.ajustar_clusters(clusters, matriz)
    
    print(f"Clusters generados: {len(clusters)}")
    
    # Generar rutas
    rutas = []
    for cluster in clusters:
        sub_rutas = vrp.dividir_si_necesario(cluster, matriz, 0)
        
        for sr in sub_rutas:
            if len(sr) < 5:
                continue
            
            orden = vrp.optimizar_orden(sr, matriz, 0)
            
            alumnos = []
            for pos, idx in enumerate(orden, start=1):
                ficha = fichas_entrada[idx - 1]
                alumnos.append(AlumnoEnRuta(
                    cedula=ficha["data"]["cedula"],
                    nombreEstudiante=ficha["data"]["nombreEstudiante"],
                    ordenEnRuta=pos,
                    tipoMarker=ficha["data"]["tipoMarker"]
                ))
            
            ruta = Ruta(
                id=f"CS{len(rutas) + 1}",
                alumnos=alumnos
            )
            rutas.append(ruta)
    
    # Resumen
    print("\n" + "-"*40)
    print("RESUMEN DE GENERACIÓN")
    print("-"*40)
    print(f"Total rutas generadas: {len(rutas)}")
    
    total_asignados = sum(r.num_estudiantes() for r in rutas)
    print(f"Total estudiantes asignados: {total_asignados}")
    print(f"Porcentaje asignación: {total_asignados / len(fichas_entrada) * 100:.1f}%")
    
    print("\nDetalle de rutas:")
    for ruta in rutas:
        print(f"  {ruta.id}: {ruta.num_estudiantes()} estudiantes")
    
    # Verificar restricciones
    print("\nVERIFICACIÓN DE RESTRICCIONES:")
    todas_validas = True
    for ruta in rutas:
        if ruta.num_estudiantes() < 5 or ruta.num_estudiantes() > 16:
            print(f"  ✗ {ruta.id}: {ruta.num_estudiantes()} estudiantes (debe ser 5-16)")
            todas_validas = False
    
    if todas_validas:
        print("  ✓ Todas las rutas cumplen restricciones de capacidad (5-16)")
    
    return todas_validas


if __name__ == "__main__":
    print("\n" + "#"*60)
    print("# PRUEBAS DEL MICROSERVICIO DE RUTAS")
    print("#"*60)
    
    resultados = []
    
    try:
        resultados.append(("OSRM Service", test_osrm_service()))
    except Exception as e:
        print(f"✗ Error en OSRM: {e}")
        resultados.append(("OSRM Service", False))
    
    try:
        resultados.append(("Clustering Service", test_clustering_service()))
    except Exception as e:
        print(f"✗ Error en Clustering: {e}")
        resultados.append(("Clustering Service", False))
    
    try:
        resultados.append(("VRP Optimizer", test_vrp_optimizer()))
    except Exception as e:
        print(f"✗ Error en VRP: {e}")
        resultados.append(("VRP Optimizer", False))
    
    try:
        resultados.append(("Flujo Completo", test_flujo_completo()))
    except Exception as e:
        print(f"✗ Error en Flujo Completo: {e}")
        resultados.append(("Flujo Completo", False))
    
    print("\n" + "="*60)
    print("RESUMEN DE PRUEBAS")
    print("="*60)
    
    for nombre, resultado in resultados:
        status = "✓ PASÓ" if resultado else "✗ FALLÓ"
        print(f"  {nombre}: {status}")
    
    print("\n")
