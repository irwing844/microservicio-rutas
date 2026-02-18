"""
Servicio de clustering geográfico.
"""
import logging
import math
from typing import List, Tuple
import numpy as np
from sklearn.cluster import KMeans, AgglomerativeClustering

logger = logging.getLogger(__name__)


class ClusteringService:
    """Servicio para agrupamiento geográfico de estudiantes."""

    def __init__(self, max_por_cluster: int = 16, min_por_cluster: int = 5):
        self.max_por_cluster = max_por_cluster
        self.min_por_cluster = min_por_cluster

    def agrupar_kmeans(
        self, 
        coordenadas: List[Tuple[float, float]],
        matriz_tiempos: np.ndarray,
        n_clusters: int = None
    ) -> List[List[int]]:
        """
        Agrupa puntos usando K-means.
        
        Args:
            coordenadas: Lista de (lat, lng)
            matriz_tiempos: Matriz de tiempos entre puntos
            n_clusters: Número de clusters (si None, se calcula automáticamente)
            
        Returns:
            Lista de listas con índices de puntos por cluster
        """
        n_puntos = len(coordenadas)
        
        if n_puntos == 0:
            return []
        
        if n_puntos <= self.max_por_cluster:
            return [list(range(n_puntos))]
        
        # Calcular número óptimo de clusters
        if n_clusters is None:
            n_clusters = max(1, math.ceil(n_puntos / 12))  # Promedio de 12 por cluster
        
        n_clusters = min(n_clusters, n_puntos)
        
        # Usar coordenadas para K-means
        coords_array = np.array(coordenadas)
        
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        labels = kmeans.fit_predict(coords_array)
        
        # Organizar por cluster
        clusters = [[] for _ in range(n_clusters)]
        for idx, label in enumerate(labels):
            clusters[label].append(idx)
        
        # Filtrar clusters vacíos
        clusters = [c for c in clusters if len(c) > 0]
        
        logger.info(f"Creados {len(clusters)} clusters con K-means")
        return clusters

    def ajustar_clusters(
        self, 
        clusters: List[List[int]],
        matriz_tiempos: np.ndarray,
        max_tiempo_ruta: float = 90.0
    ) -> List[List[int]]:
        """
        Ajusta clusters para cumplir restricciones.
        
        - Divide clusters muy grandes
        - Fusiona clusters muy pequeños con vecinos
        """
        clusters_ajustados = []
        
        for cluster in clusters:
            if len(cluster) > self.max_por_cluster:
                # Dividir cluster grande
                sub_clusters = self._dividir_cluster(cluster, matriz_tiempos)
                clusters_ajustados.extend(sub_clusters)
            elif len(cluster) < self.min_por_cluster:
                # Marcar para fusión
                clusters_ajustados.append(cluster)
            else:
                clusters_ajustados.append(cluster)
        
        # Fusionar clusters pequeños
        clusters_finales = self._fusionar_clusters_pequenos(clusters_ajustados, matriz_tiempos)
        
        logger.info(f"Ajustados a {len(clusters_finales)} clusters finales")
        return clusters_finales

    def _dividir_cluster(
        self, 
        cluster: List[int], 
        matriz_tiempos: np.ndarray
    ) -> List[List[int]]:
        """Divide un cluster grande en sub-clusters."""
        n_sub = math.ceil(len(cluster) / 12)
        
        if n_sub <= 1:
            return [cluster]
        
        # Usar clustering jerárquico para división
        indices = np.array(cluster)
        sub_matriz = matriz_tiempos[np.ix_(indices, indices)]
        
        try:
            agg = AgglomerativeClustering(n_clusters=n_sub, metric='precomputed', linkage='average')
            labels = agg.fit_predict(sub_matriz)
            
            sub_clusters = [[] for _ in range(n_sub)]
            for i, label in enumerate(labels):
                sub_clusters[label].append(cluster[i])
            
            return [c for c in sub_clusters if len(c) > 0]
        except Exception as e:
            logger.warning(f"Error dividiendo cluster: {e}")
            # Fallback: dividir secuencialmente
            return [cluster[i:i+self.max_por_cluster] for i in range(0, len(cluster), self.max_por_cluster)]

    def _fusionar_clusters_pequenos(
        self, 
        clusters: List[List[int]], 
        matriz_tiempos: np.ndarray
    ) -> List[List[int]]:
        """Fusiona clusters pequeños con su vecino más cercano."""
        if len(clusters) <= 1:
            return clusters
        
        resultado = []
        usados = set()
        
        for i, cluster in enumerate(clusters):
            if i in usados:
                continue
                
            if len(cluster) >= self.min_por_cluster:
                resultado.append(cluster)
                usados.add(i)
                continue
            
            # Buscar vecino más cercano
            mejor_j = -1
            mejor_dist = float('inf')
            
            for j, otro in enumerate(clusters):
                if i == j or j in usados:
                    continue
                if len(cluster) + len(otro) > self.max_por_cluster:
                    continue
                
                # Calcular distancia promedio entre clusters
                dist = np.mean([
                    matriz_tiempos[a][b] 
                    for a in cluster 
                    for b in otro
                ])
                
                if dist < mejor_dist:
                    mejor_dist = dist
                    mejor_j = j
            
            if mejor_j >= 0:
                fusion = cluster + clusters[mejor_j]
                resultado.append(fusion)
                usados.add(i)
                usados.add(mejor_j)
            else:
                resultado.append(cluster)
                usados.add(i)
        
        return resultado
