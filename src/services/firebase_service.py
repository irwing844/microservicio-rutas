"""
Servicio de Firebase Realtime Database.
"""
import os
import logging
from typing import Dict, List, Optional
import firebase_admin
from firebase_admin import credentials, db

logger = logging.getLogger(__name__)


class FirebaseService:
    """Servicio para interactuar con Firebase Realtime Database."""

    def __init__(self, credentials_path: Optional[str] = None, database_url: Optional[str] = None):
        self.database_url = database_url or os.getenv("FIREBASE_DB_URL")
        
        if not firebase_admin._apps:
            cred_path = credentials_path or os.getenv("FIREBASE_CREDENTIALS_PATH")
            if cred_path and os.path.exists(cred_path):
                cred = credentials.Certificate(cred_path)
                firebase_admin.initialize_app(cred, {"databaseURL": self.database_url})
            else:
                # Usar credenciales por defecto en Cloud Run
                firebase_admin.initialize_app(options={"databaseURL": self.database_url})

    def get_fichas(self, id_colegio: str) -> Dict:
        """Obtiene todas las fichas de un colegio."""
        ref = db.reference(f"/produccionV2/fichasParaIA/{id_colegio}")
        fichas = ref.get()
        if not fichas:
            return {}
        logger.info(f"Leídas {len(fichas)} fichas para colegio {id_colegio}")
        return fichas

    def get_colegio(self, id_colegio: str) -> Optional[Dict]:
        """Obtiene datos del colegio."""
        ref = db.reference(f"/produccionV2/colegios/{id_colegio}")
        return ref.get()

    def get_max_id(self, id_colegio: str) -> int:
        """Obtiene el maxId actual de rutas."""
        ref = db.reference(f"/produccionV2/rutasAlumnosIds/{id_colegio}/maxId")
        max_id = ref.get()
        return max_id if max_id else 0

    def guardar_ruta(self, id_colegio: str, id_ruta: str, ruta_data: Dict) -> None:
        """Guarda una ruta en Firebase."""
        ref = db.reference(f"/produccionV2/rutasAlumnos/{id_colegio}/{id_ruta}")
        ref.set(ruta_data)
        logger.info(f"Guardada ruta {id_ruta}")

    def guardar_rutas_batch(self, id_colegio: str, rutas: Dict[str, Dict]) -> None:
        """Guarda múltiples rutas en batch (chunks)."""
        ref = db.reference(f"/produccionV2/rutasAlumnos/{id_colegio}")
        
        # Guardar en chunks para evitar timeouts con payloads grandes
        CHUNK_SIZE = 50
        rutas_items = list(rutas.items())
        
        total = len(rutas_items)
        logger.info(f"Guardando {total} rutas en chunks de {CHUNK_SIZE}...")
        
        for i in range(0, total, CHUNK_SIZE):
            chunk = dict(rutas_items[i:i + CHUNK_SIZE])
            try:
                ref.update(chunk)
                logger.info(f"Guardado chunk {i//CHUNK_SIZE + 1}/{(total-1)//CHUNK_SIZE + 1}")
            except Exception as e:
                logger.error(f"Error guardando chunk {i}: {e}")
                raise e # Re-raise para que el proceso falle visiblemente

    def get_rutas(self, id_colegio: str) -> Dict:
        """Obtiene las rutas guardadas de un colegio (para visualización)."""
        ref = db.reference(f"/produccionV2/rutasAlumnos/{id_colegio}")
        rutas = ref.get()
        return rutas if rutas else {}

    def actualizar_max_id(self, id_colegio: str, nuevo_max_id: int) -> None:
        """Actualiza el maxId de rutas."""
        ref = db.reference(f"/produccionV2/rutasAlumnosIds/{id_colegio}")
        ref.update({"maxId": nuevo_max_id})
        logger.info(f"Actualizado maxId a {nuevo_max_id}")

    def limpiar_rutas_colegio(self, id_colegio: str) -> None:
        """Elimina todas las rutas existentes y resetea el contador de IDs de un colegio."""
        # 1. Eliminar rutas
        ref_rutas = db.reference(f"/produccionV2/rutasAlumnos/{id_colegio}")
        ref_rutas.delete()
        
        # 2. Resetear contador
        ref_ids = db.reference(f"/produccionV2/rutasAlumnosIds/{id_colegio}")
        ref_ids.set({"maxId": 0})
        
        logger.info(f"Limpieza completada para colegio {id_colegio}: Rutas eliminadas y contador a 0.")

    def guardar_historial(self, id_colegio: str, timestamp: int, historial_data: Dict) -> str:
        """Guarda el historial de generación."""
        path = f"/produccionV2/historialGeneracionRutas/{id_colegio}/{timestamp}"
        ref = db.reference(path)
        ref.set(historial_data)
        logger.info(f"Guardado historial en {path}")
        return path

    def actualizar_estado(self, id_colegio: str, estado: str, progreso: int, mensaje: str) -> None:
        """Actualiza el estado actual del proceso para visualización en frontend."""
        import time
        ref = db.reference(f"/produccionV2/estadoGeneracion/{id_colegio}")
        ref.set({
            "estado": estado,
            "progreso": progreso,
            "mensaje": mensaje,
            "timestamp": int(time.time() * 1000)
        })
        logger.info(f"Estado actualizado: {progreso}% - {mensaje}")

    def get_estado(self, id_colegio: str) -> Optional[Dict]:
        """Obtiene el estado actual de la generación."""
        ref = db.reference(f"/produccionV2/estadoGeneracion/{id_colegio}")
        return ref.get()
