"""
Optimizador VRP usando OR-Tools.
"""
import logging
from typing import List, Tuple, Optional
import numpy as np

try:
    from ortools.constraint_solver import routing_enums_pb2
    from ortools.constraint_solver import pywrapcp
    ORTOOLS_AVAILABLE = True
except ImportError:
    ORTOOLS_AVAILABLE = False
    logging.warning("OR-Tools no disponible. Usando heurística simple.")

logger = logging.getLogger(__name__)


class VRPOptimizer:
    """Optimizador de rutas usando Vehicle Routing Problem."""

    def __init__(
        self, 
        max_tiempo_ruta: float = 90,
        max_estudiantes: int = 16,
        min_estudiantes: int = 5
    ):
        self.max_tiempo_ruta = max_tiempo_ruta
        self.max_estudiantes = max_estudiantes
        self.min_estudiantes = min_estudiantes

    def optimizar_orden(
        self, 
        indices_cluster: List[int],
        matriz_tiempos: np.ndarray,
        indice_depot: int = 0
    ) -> List[int]:
        """
        Optimiza el orden de visita en un cluster (TSP).
        
        Args:
            indices_cluster: Índices de estudiantes en el cluster
            matriz_tiempos: Matriz completa de tiempos
            indice_depot: Índice del depot (colegio) en la matriz
            
        Returns:
            Lista de índices en orden óptimo
        """
        if len(indices_cluster) <= 2:
            return indices_cluster

        if ORTOOLS_AVAILABLE:
            return self._optimizar_ortools(indices_cluster, matriz_tiempos, indice_depot)
        else:
            return self._optimizar_heuristica(indices_cluster, matriz_tiempos, indice_depot)

    def _optimizar_ortools(
        self, 
        indices: List[int], 
        matriz: np.ndarray,
        depot_idx: int
    ) -> List[int]:
        """Optimización usando OR-Tools."""
        # Crear submatriz incluyendo depot
        todos_indices = [depot_idx] + indices
        n = len(todos_indices)
        
        # Convertir tiempos a enteros (multiplicar por 100 para precisión)
        sub_matriz = np.zeros((n, n), dtype=int)
        for i in range(n):
            for j in range(n):
                tiempo = matriz[todos_indices[i]][todos_indices[j]]
                sub_matriz[i][j] = int(tiempo * 100)

        # Crear manager
        manager = pywrapcp.RoutingIndexManager(n, 1, 0)  # n nodos, 1 vehículo, depot=0
        routing = pywrapcp.RoutingModel(manager)

        def distance_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return sub_matriz[from_node][to_node]

        transit_callback_index = routing.RegisterTransitCallback(distance_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

        # Configurar búsqueda
        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
        search_parameters.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        search_parameters.time_limit.FromSeconds(10)

        solution = routing.SolveWithParameters(search_parameters)
        
        if solution:
            orden = []
            index = routing.Start(0)
            while not routing.IsEnd(index):
                node = manager.IndexToNode(index)
                if node > 0:  # Excluir depot
                    orden.append(indices[node - 1])
                index = solution.Value(routing.NextVar(index))
            return orden
        else:
            logger.warning("OR-Tools no encontró solución, usando heurística")
            return self._optimizar_heuristica(indices, matriz, depot_idx)

    def _optimizar_heuristica(
        self, 
        indices: List[int], 
        matriz: np.ndarray,
        depot_idx: int
    ) -> List[int]:
        """Heurística del vecino más cercano."""
        restantes = set(indices)
        orden = []
        
        # Comenzar desde el punto más cercano al depot
        actual = min(restantes, key=lambda x: matriz[depot_idx][x])
        orden.append(actual)
        restantes.remove(actual)
        
        while restantes:
            siguiente = min(restantes, key=lambda x: matriz[actual][x])
            orden.append(siguiente)
            restantes.remove(siguiente)
            actual = siguiente
        
        return orden

    def dividir_si_necesario(
        self, 
        indices: List[int],
        matriz_tiempos: np.ndarray,
        indice_depot: int
    ) -> List[List[int]]:
        """
        Divide un grupo si excede restricciones.
        
        Returns:
            Lista de sub-grupos que cumplen restricciones
        """
        if len(indices) <= self.max_estudiantes:
            tiempo = self._calcular_tiempo_ruta(indices, matriz_tiempos, indice_depot)
            if tiempo <= self.max_tiempo_ruta:
                return [indices]

        # Necesita división
        return self._dividir_vrp(indices, matriz_tiempos, indice_depot)

    def _dividir_vrp(
        self, 
        indices: List[int], 
        matriz: np.ndarray,
        depot_idx: int
    ) -> List[List[int]]:
        """Divide usando VRP multi-vehículo."""
        n_vehiculos = max(2, len(indices) // 10)
        
        if not ORTOOLS_AVAILABLE:
            # Dividir equitativamente
            chunk_size = len(indices) // n_vehiculos
            return [indices[i:i+chunk_size] for i in range(0, len(indices), chunk_size)]

        todos_indices = [depot_idx] + indices
        n = len(todos_indices)
        
        sub_matriz = np.zeros((n, n), dtype=int)
        for i in range(n):
            for j in range(n):
                sub_matriz[i][j] = int(matriz[todos_indices[i]][todos_indices[j]] * 100)

        manager = pywrapcp.RoutingIndexManager(n, n_vehiculos, 0)
        routing = pywrapcp.RoutingModel(manager)

        def time_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return sub_matriz[from_node][to_node]

        transit_callback_index = routing.RegisterTransitCallback(time_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

        # Restricción de tiempo
        routing.AddDimension(
            transit_callback_index,
            0,  # slack
            int(self.max_tiempo_ruta * 100),
            True,
            'Time'
        )

        # Restricción de capacidad
        def demand_callback(from_index):
            node = manager.IndexToNode(from_index)
            return 0 if node == 0 else 1

        demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
        routing.AddDimensionWithVehicleCapacity(
            demand_callback_index,
            0,
            [self.max_estudiantes] * n_vehiculos,
            True,
            'Capacity'
        )

        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
        search_parameters.time_limit.FromSeconds(30)

        solution = routing.SolveWithParameters(search_parameters)

        if solution:
            rutas = []
            for vehicle_id in range(n_vehiculos):
                ruta = []
                index = routing.Start(vehicle_id)
                while not routing.IsEnd(index):
                    node = manager.IndexToNode(index)
                    if node > 0:
                        ruta.append(indices[node - 1])
                    index = solution.Value(routing.NextVar(index))
                if ruta:
                    rutas.append(ruta)
            return rutas
        else:
            # Fallback
            chunk_size = max(1, len(indices) // n_vehiculos)
            return [indices[i:i+chunk_size] for i in range(0, len(indices), chunk_size)]

    def _calcular_tiempo_ruta(
        self, 
        indices: List[int], 
        matriz: np.ndarray,
        depot_idx: int
    ) -> float:
        """Calcula tiempo aproximado de una ruta."""
        if len(indices) == 0:
            return 0.0
        
        tiempo = matriz[depot_idx][indices[0]]  # Del depot al primer punto
        for i in range(len(indices) - 1):
            tiempo += matriz[indices[i]][indices[i + 1]]
        tiempo += matriz[indices[-1]][depot_idx]  # Del último al depot
        
        return tiempo
