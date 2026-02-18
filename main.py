"""
API REST Flask para el microservicio de rutas escolares.
"""
import os
import logging
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

# Configurar logging
logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Servicios (inicialización lazy)
_firebase = None
_osrm = None
_clustering = None
_vrp = None
_generator = None


def get_generator():
    """Obtiene instancia del generador (singleton)."""
    global _firebase, _osrm, _clustering, _vrp, _generator
    
    if _generator is None:
        from src.services.firebase_service import FirebaseService
        from src.services.osrm_service import OSRMService
        from src.services.clustering import ClusteringService
        from src.services.vrp_optimizer import VRPOptimizer
        from src.services.route_generator import RouteGenerator
        
        _firebase = FirebaseService()
        _osrm = OSRMService()
        _clustering = ClusteringService()
        _vrp = VRPOptimizer()
        _generator = RouteGenerator(_firebase, _osrm, _clustering, _vrp)
    
    return _generator


@app.route('/health', methods=['GET'])
def health():
    """Endpoint de salud."""
    return jsonify({
        "status": "healthy",
        "service": "rutas-ia",
        "version": "1.0.0"
    })


@app.route('/generar-rutas', methods=['POST'])
def generar_rutas():
    """
    Endpoint principal para generación de rutas.
    
    Body:
        {
            "idColegio": "CS",
            "usuarioEjecutor": "coordinador@trayectotec.com",
            "modo": "full"  // opcional
        }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "Body JSON requerido"}), 400
        
        id_colegio = data.get("idColegio")
        usuario_ejecutor = data.get("usuarioEjecutor", "sistema")
        
        if not id_colegio:
            return jsonify({"error": "idColegio es requerido"}), 400
        
        logger.info(f"Iniciando generación de rutas para {id_colegio}")
        
        generator = get_generator()
        resultado = generator.generar_rutas(id_colegio, usuario_ejecutor)
        
        logger.info(f"Generación completada: {resultado.totalRutasGeneradas} rutas")
        
        return jsonify(resultado.to_dict()), 200
        
    except ValueError as e:
        logger.warning(f"Error de validación: {e}")
        return jsonify({"error": str(e)}), 400
    except FileNotFoundError as e:
        logger.warning(f"Recurso no encontrado: {e}")
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        logger.error(f"Error interno: {e}", exc_info=True)
        return jsonify({"error": "Error interno del servidor"}), 500

@app.route('/visualizar', methods=['GET'])
def seleccionar_colegio():
    """Endpoint para seleccionar colegio a visualizar."""
    try:
        generator = get_generator()
        firebase = generator.firebase
        
        # Obtener lista de colegios
        # Por ahora hardcodeamos los conocidos, después se puede hacer dinámico
        colegios = [
            {"id": "CS", "nombre": "Colegio CS"},
        ]
        
        return render_template('seleccion.html', colegios=colegios)
        
    except Exception as e:
        logger.error(f"Error cargando colegios: {e}", exc_info=True)
        return f"Error: {str(e)}", 500


@app.route('/visualizar/<id_colegio>', methods=['GET'])
def visualizar(id_colegio):
    """Endpoint para visualizar las rutas generadas en un mapa."""
    try:
        api_key = os.getenv("GOOGLE_MAPS_KEY")
        if not api_key:
            logger.warning("GOOGLE_MAPS_KEY not found in environment variables.")
            return "Error de configuración: API Key de Google Maps no encontrada", 500
        
        # Obtener datos usando el servicio
        generator = get_generator()
        firebase = generator.firebase
        
        # 1. Obtener colegio
        colegio_data = firebase.get_colegio(id_colegio)
        logger.info(f"Visualizar - Datos colegio: {colegio_data}")
        
        if not colegio_data:
            return f"Colegio '{id_colegio}' no encontrado en BD", 404
            
        # Intentar obtener coordenadas de varios campos posibles
        lat_colegio = None
        lng_colegio = None
        
        # Firebase puede tener coordenadas en diferentes formatos
        coords = colegio_data.get("coordenada") or colegio_data.get("coordenadas") or colegio_data.get("location")
        if coords:
            lat_colegio = coords.get("lat")
            lng_colegio = coords.get("lng")
        # Fallback: Latitud/Longitud como campos directos
        if lat_colegio is None:
            lat_colegio = colegio_data.get("Latitud")
        if lng_colegio is None:
            lng_colegio = colegio_data.get("Longitud")
            
        # 2. Obtener fichas (para coordenadas de estudiantes)
        fichas_raw = firebase.get_fichas(id_colegio)
        logger.info(f"Visualizar - Fichas encontradas: {len(fichas_raw) if fichas_raw else 0}")
        
        if not fichas_raw:
            return "No hay fichas (estudiantes) para este colegio", 404
            
        # Mapear cédula -> ficha (extraer cédula del key "cedula|tipo")
        fichas_map = {}
        from src.models import Ficha
        for key, datos in fichas_raw.items():
            f = Ficha.from_dict(key, datos)
            # Usar la cédula extraída (sin |tipo) como key
            fichas_map[f.cedula] = f
            
        # 3. Obtener rutas generadas
        rutas_raw = firebase.get_rutas(id_colegio)
        logger.info(f"Visualizar - Rutas raw tipo: {type(rutas_raw)}")
        if rutas_raw:
            logger.info(f"Visualizar - Rutas count: {len(rutas_raw)}")
        else:
            logger.warning("Visualizar - Rutas raw es vacío o None")

        if not rutas_raw:
            # Si no hay rutas, verificamos si está en proceso
            estado_data = firebase.get_estado(id_colegio)
            if estado_data and estado_data.get("estado") != "COMPLETADO":
                pass # Dejamos pasar para que el template maneje el loading
            else:
                return "No hay rutas generadas para este colegio. Ejecute la generación primero.", 404
            
        # 4. Construir objeto de datos para el frontend
        data = {
            "colegio": {
                "lat": lat_colegio,
                "lng": lng_colegio,
                "nombre": colegio_data.get("nombre")
            },
            "rutas": []
        }
        
        # Manejar si rutas_raw es lista (keys enteros) o dict
        rutas_raw = rutas_raw or {} # Handle None if checking status
        iterator = rutas_raw.items() if isinstance(rutas_raw, dict) else enumerate(rutas_raw)
        
        for id_ruta, ruta_data in iterator:
            if not ruta_data: continue # Skip nulos en lista

            ruta_obj = {
                "id": id_ruta,
                "alumnos": []
            }
            
            alumnos_dict = ruta_data.get("alumnos", {})
            # Manejar alumnos como lista o dict
            alumnos_iter = alumnos_dict.items() if isinstance(alumnos_dict, dict) else enumerate(alumnos_dict)
            
            for _, alumno in alumnos_iter:
                # Buscar coordenadas en el mapa de fichas
                nombre = alumno.get("nombreEstudiante")
                cedula = alumno.get("cedula")
                ficha = fichas_map.get(cedula)
                
                lat = None
                lng = None
                
                if ficha:
                     lat = ficha.coordenada.lat
                     lng = ficha.coordenada.lng
                
                ruta_obj["alumnos"].append({
                    "nombre": nombre,
                    "lat": lat,
                    "lng": lng,
                    "ordenEnRuta": alumno.get("ordenEnRuta")
                })
            
            data["rutas"].append(ruta_obj)
            
        estado_data = firebase.get_estado(id_colegio)
        
        # Obtener estadísticas del último historial
        estadisticas = None
        try:
            from firebase_admin import db
            historial_ref = db.reference(f"/produccionV2/historialGeneracionRutas/{id_colegio}")
            historial = historial_ref.order_by_key().limit_to_last(1).get()
            if historial:
                ultimo = list(historial.values())[0]
                estadisticas = ultimo.get("estadisticas")
        except Exception as e:
            logger.warning(f"No se pudieron obtener estadísticas: {e}")
        
        return render_template('mapa.html', data=data, api_key=api_key, estado=estado_data, estadisticas=estadisticas)
        
    except Exception as e:
        logger.error(f"Error generando visualización: {e}", exc_info=True)
        return f"Error interno: {str(e)}", 500


if __name__ == '__main__':
    port = int(os.getenv("PORT", 8080))
    app.run(host='0.0.0.0', port=port, debug=False)
