"""
Modelos de datos para el microservicio de rutas escolares.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional
from datetime import datetime


@dataclass
class Coordenada:
    """Coordenadas GPS."""
    lat: float
    lng: float

    def to_dict(self) -> Dict:
        return {"lat": self.lat, "lng": self.lng}

    @classmethod
    def from_dict(cls, data: Dict) -> 'Coordenada':
        return cls(lat=data["lat"], lng=data["lng"])


@dataclass
class Ficha:
    """Ficha de estudiante."""
    cedula: str
    coordenada: Coordenada
    nombreEstudiante: str
    tipoMarker: str  # "entrada" | "salida" | "entrada/salida"

    @classmethod
    def from_dict(cls, key: str, data: Dict) -> 'Ficha':
        # Extraer cedula del key (formato: "cedula|tipo")
        cedula = key.split("|")[0]
        return cls(
            cedula=cedula,
            coordenada=Coordenada.from_dict(data["coordenada"]),
            nombreEstudiante=data["nombreEstudiante"],
            tipoMarker=data["tipoMarker"]
        )

    def es_entrada(self) -> bool:
        return self.tipoMarker in ["entrada", "entrada/salida"]

    def es_salida(self) -> bool:
        return self.tipoMarker in ["salida", "entrada/salida"]


@dataclass
class Colegio:
    """Datos del colegio."""
    id: str
    nombre: str
    coordenada: Coordenada

    @classmethod
    def from_dict(cls, id_colegio: str, data: Dict) -> 'Colegio':
        # Estructura real de Firebase usa Colegio, Latitud, Longitud
        return cls(
            id=id_colegio,
            nombre=data.get("Colegio", data.get("nombre", "Sin nombre")),
            coordenada=Coordenada(
                lat=data.get("Latitud", data.get("coordenada", {}).get("lat", 0)),
                lng=data.get("Longitud", data.get("coordenada", {}).get("lng", 0))
            )
        )


@dataclass
class AlumnoEnRuta:
    """Alumno asignado a una ruta."""
    cedula: str
    nombreEstudiante: str
    ordenEnRuta: int
    tipoMarker: str

    def to_dict(self) -> Dict:
        return {
            "cedula": self.cedula,
            "nombreEstudiante": self.nombreEstudiante,
            "ordenEnRuta": self.ordenEnRuta,
            "tipoMarker": self.tipoMarker
        }


@dataclass
class Ruta:
    """Ruta generada."""
    id: str
    alumnos: List[AlumnoEnRuta]
    descRuta: str = ""
    tipoTransporte: str = "Buseta"

    def to_dict(self) -> Dict:
        return {
            "alumnos": {
                alumno.cedula: alumno.to_dict() 
                for alumno in self.alumnos
            },
            "descRuta": self.descRuta,
            "tipoTransporte": self.tipoTransporte
        }

    def num_estudiantes(self) -> int:
        return len(self.alumnos)


@dataclass
class EstadisticasRuta:
    """Estadísticas de una ruta."""
    idRuta: str
    estudiantes: int
    tiempoEstimado: float  # minutos


@dataclass
class Estadisticas:
    """Estadísticas de generación."""
    estudiantesCompleto: int = 0
    estudiantesSoloEntrada: int = 0
    estudiantesSoloSalida: int = 0
    estudiantesDobleRuta: int = 0
    rutasEntrada: int = 0
    rutasSalida: int = 0
    promedioEstudiantesPorRuta: float = 0.0
    tiempoEjecucion: float = 0.0
    rutaMasLarga: Optional[EstadisticasRuta] = None
    rutaMasCorta: Optional[EstadisticasRuta] = None

    def to_dict(self) -> Dict:
        result = {
            "estudiantesCompleto": self.estudiantesCompleto,
            "estudiantesSoloEntrada": self.estudiantesSoloEntrada,
            "estudiantesSoloSalida": self.estudiantesSoloSalida,
            "estudiantesDobleRuta": self.estudiantesDobleRuta,
            "rutasEntrada": self.rutasEntrada,
            "rutasSalida": self.rutasSalida,
            "promedioEstudiantesPorRuta": self.promedioEstudiantesPorRuta,
            "tiempoEjecucion": self.tiempoEjecucion,
        }
        if self.rutaMasLarga:
            result["rutaMasLarga"] = {
                "idRuta": self.rutaMasLarga.idRuta,
                "estudiantes": self.rutaMasLarga.estudiantes,
                "tiempoEstimado": self.rutaMasLarga.tiempoEstimado
            }
        if self.rutaMasCorta:
            result["rutaMasCorta"] = {
                "idRuta": self.rutaMasCorta.idRuta,
                "estudiantes": self.rutaMasCorta.estudiantes,
                "tiempoEstimado": self.rutaMasCorta.tiempoEstimado
            }
        return result


@dataclass
class Historial:
    """Historial de generación."""
    timestamp: int
    fechaHora: str
    usuarioEjecutor: str
    totalEstudiantes: int
    totalRutasGeneradas: int
    tiempoEjecucion: float
    estadisticas: Estadisticas
    rutasGeneradas: Dict[str, Dict]
    warnings: List[str]
    errores: List[str]

    def to_dict(self) -> Dict:
        return {
            "metadata": {
                "timestamp": self.timestamp,
                "fechaHora": self.fechaHora,
                "usuarioEjecutor": self.usuarioEjecutor,
                "totalEstudiantes": self.totalEstudiantes,
                "totalRutasGeneradas": self.totalRutasGeneradas,
                "tiempoEjecucion": self.tiempoEjecucion
            },
            "estadisticas": self.estadisticas.to_dict(),
            "rutasGeneradas": self.rutasGeneradas,
            "warnings": self.warnings,
            "errores": self.errores
        }


@dataclass
class ResultadoGeneracion:
    """Resultado de la generación de rutas."""
    mensaje: str
    idColegio: str
    totalFichasLeidas: int
    totalEstudiantesProcesados: int
    totalRutasGeneradas: int
    porcentajeAsignacion: float
    noAsignados: List[str]
    historialPath: str
    estadisticas: Estadisticas
    warnings: List[str] = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []

    def to_dict(self) -> Dict:
        return {
            "mensaje": self.mensaje,
            "idColegio": self.idColegio,
            "totalFichasLeidas": self.totalFichasLeidas,
            "totalEstudiantesProcesados": self.totalEstudiantesProcesados,
            "totalRutasGeneradas": self.totalRutasGeneradas,
            "porcentajeAsignacion": self.porcentajeAsignacion,
            "noAsignados": self.noAsignados,
            "historialPath": self.historialPath,
            "estadisticas": self.estadisticas.to_dict(),
            "warnings": self.warnings
        }
