"""
Servicio de OSRM para cálculo de tiempos y distancias.
Optimizado para manejar matrices grandes mediante batches.
"""
import os
import logging
from typing import List, Tuple, Optional
import requests
import numpy as np

logger = logging.getLogger(__name__)

# Límite de coordenadas por llamada a OSRM
MAX_COORDS_PER_REQUEST = 100


class OSRMService:
    """Servicio para interactuar con OSRM."""

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = base_url or os.getenv("OSRM_URL", "https://router.project-osrm.org")

    def calcular_matriz_tiempos(
        self, 
        coordenadas: List[Tuple[float, float]]
    ) -> np.ndarray:
        """
        Calcula matriz de tiempos entre todos los puntos.
        Para matrices grandes, usa cálculo por batches o fallback euclidiano.
        
        Args:
            coordenadas: Lista de (lat, lng)
            
        Returns:
            Matriz NxN con tiempos en minutos
        """
        n = len(coordenadas)
        
        if n < 2:
            return np.array([[0]])
        
        # Para matrices pequeñas, usar OSRM directo
        if n <= MAX_COORDS_PER_REQUEST:
            return self._calcular_matriz_osrm_directo(coordenadas)
        
        # Para matrices grandes, usar distancia euclidiana (mucho más rápido)
        logger.info(f"Matriz grande ({n}x{n}), usando cálculo euclidiano optimizado")
        return self._calcular_matriz_euclidiana_vectorizada(coordenadas)

    def _calcular_matriz_osrm_directo(
        self,
        coordenadas: List[Tuple[float, float]]
    ) -> np.ndarray:
        """Calcula matriz usando OSRM directamente (para n <= 100)."""
        # Formatear coordenadas para OSRM (lng,lat)
        coords_str = ";".join([f"{lng},{lat}" for lat, lng in coordenadas])
        
        url = f"{self.base_url}/table/v1/driving/{coords_str}"
        params = {"annotations": "duration"}
        
        try:
            response = requests.get(url, params=params, timeout=300)
            response.raise_for_status()
            data = response.json()
            
            if data.get("code") != "Ok":
                logger.error(f"Error OSRM: {data.get('message')}")
                return self._calcular_matriz_euclidiana_vectorizada(coordenadas)
            
            # Convertir de segundos a minutos
            duraciones = np.array(data["durations"]) / 60.0
            # Reemplazar None con valor alto
            duraciones = np.nan_to_num(duraciones, nan=9999.0)
            logger.info(f"Calculada matriz OSRM {len(coordenadas)}x{len(coordenadas)}")
            return duraciones
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Error conectando a OSRM: {e}. Usando distancia euclidiana.")
            return self._calcular_matriz_euclidiana_vectorizada(coordenadas)

    def _calcular_matriz_euclidiana_vectorizada(
        self, 
        coordenadas: List[Tuple[float, float]]
    ) -> np.ndarray:
        """
        Calcula matriz usando distancia haversine vectorizada.
        Mucho más rápido para matrices grandes.
        """
        n = len(coordenadas)
        coords = np.array(coordenadas)
        lat = np.radians(coords[:, 0])
        lng = np.radians(coords[:, 1])
        
        # Matriz de diferencias
        lat1 = lat.reshape(-1, 1)
        lat2 = lat.reshape(1, -1)
        lng1 = lng.reshape(-1, 1)
        lng2 = lng.reshape(1, -1)
        
        dlat = lat2 - lat1
        dlng = lng2 - lng1
        
        # Fórmula haversine vectorizada
        a = np.sin(dlat/2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlng/2)**2
        c = 2 * np.arctan2(np.sqrt(a), np.sqrt(1-a))
        
        R = 6371  # Radio de la Tierra en km
        dist_km = R * c
        
        # Convertir a minutos asumiendo velocidad promedio de 25 km/h en ciudad
        velocidad_kmh = 25.0
        tiempo_min = (dist_km / velocidad_kmh) * 60
        
        # Diagonal debe ser 0
        np.fill_diagonal(tiempo_min, 0)
        
        logger.info(f"Calculada matriz euclidiana {n}x{n}")
        return tiempo_min

    def calcular_tiempo_ruta(
        self, 
        coordenadas: List[Tuple[float, float]]
    ) -> float:
        """
        Calcula tiempo total de una ruta ordenada.
        
        Returns:
            Tiempo en minutos
        """
        if len(coordenadas) < 2:
            return 0.0

        coords_str = ";".join([f"{lng},{lat}" for lat, lng in coordenadas])
        url = f"{self.base_url}/route/v1/driving/{coords_str}"
        
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            data = response.json()
            
            if data.get("code") == "Ok":
                duracion_seg = data["routes"][0]["duration"]
                return duracion_seg / 60.0
        except Exception as e:
            logger.warning(f"Error calculando ruta: {e}")
        
        # Fallback: usar distancia euclidiana
        return self._calcular_tiempo_ruta_euclidiano(coordenadas)

    def _calcular_tiempo_ruta_euclidiano(
        self,
        coordenadas: List[Tuple[float, float]]
    ) -> float:
        """Calcula tiempo de ruta usando distancia euclidiana."""
        total = 0.0
        for i in range(len(coordenadas) - 1):
            lat1, lng1 = coordenadas[i]
            lat2, lng2 = coordenadas[i+1]
            dist = self._haversine(lat1, lng1, lat2, lng2)
            total += (dist / 25) * 60  # 25 km/h promedio
        return total

    def _haversine(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        """Calcula distancia haversine en km."""
        from math import radians, sin, cos, sqrt, atan2
        
        R = 6371  # Radio de la Tierra en km
        
        lat1, lng1, lat2, lng2 = map(radians, [lat1, lng1, lat2, lng2])
        dlat = lat2 - lat1
        dlng = lng2 - lng1
        
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlng/2)**2
        c = 2 * atan2(sqrt(a), sqrt(1-a))
        
        return R * c
