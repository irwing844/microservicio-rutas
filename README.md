# Microservicio de Generación de Rutas Escolares

Microservicio en Python para la generación automática de rutas de transporte escolar.

## Estructura del Proyecto

```
├── main.py                      # API REST Flask
├── Dockerfile                   # Contenedor Docker
├── requirements.txt             # Dependencias Python
├── .env.example                 # Variables de entorno ejemplo
├── src/
│   ├── models.py               # Modelos de datos
│   └── services/
│       ├── firebase_service.py  # Integración Firebase
│       ├── osrm_service.py      # Cálculo de tiempos (OSRM)
│       ├── clustering.py        # Agrupamiento geográfico
│       ├── vrp_optimizer.py     # Optimización VRP (OR-Tools)
│       └── route_generator.py   # Orquestador principal
└── config/
    └── firebase-credentials.json  # Credenciales (no incluir en git)
```

## Instalación Local

```bash
# Crear entorno virtual
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
cp .env.example .env
# Editar .env con tus configuraciones
```

## Ejecución Local

```bash
# Desarrollo
python main.py

# O con gunicorn
gunicorn --bind :8080 --workers 1 --threads 8 main:app
```

## API Endpoints

### Health Check
```
GET /health
Response: {"status": "healthy", "service": "rutas-ia", "version": "1.0.0"}
```

### Generar Rutas
```
POST /generar-rutas
Content-Type: application/json

{
    "idColegio": "CS",
    "usuarioEjecutor": "coordinador@trayectotec.com"
}
```

**Respuesta exitosa (200):**
```json
{
    "mensaje": "Se generaron 64 rutas exitosamente",
    "idColegio": "CS",
    "totalFichasLeidas": 1018,
    "totalEstudiantesProcesados": 1018,
    "totalRutasGeneradas": 64,
    "porcentajeAsignacion": 0.92,
    "noAsignados": [],
    "historialPath": "/produccionV2/historialGeneracionRutas/CS/1707123456789",
    "estadisticas": {
        "rutasEntrada": 52,
        "rutasSalida": 12,
        "promedioEstudiantesPorRuta": 11.25,
        "tiempoEjecucion": 12.5
    }
}
```

## Despliegue en Cloud Run

```bash
# Autenticación
gcloud auth login
gcloud config set project trayecto-ec

# Build
gcloud builds submit --tag gcr.io/trayecto-ec/rutas-ia

# Deploy
gcloud run deploy rutas-ia \
  --image gcr.io/trayecto-ec/rutas-ia \
  --platform managed \
  --region us-central1 \
  --cpu 4 \
  --memory 8Gi \
  --timeout 900 \
  --concurrency 1 \
  --no-allow-unauthenticated
```

## Variables de Entorno

| Variable | Descripción | Valor por defecto |
|----------|-------------|-------------------|
| `FIREBASE_DB_URL` | URL de Firebase Realtime Database | - |
| `FIREBASE_CREDENTIALS_PATH` | Path a credenciales Firebase | `config/firebase-credentials.json` |
| `OSRM_URL` | URL del servidor OSRM | `https://router.project-osrm.org` |
| `LOG_LEVEL` | Nivel de logging | `INFO` |
| `PORT` | Puerto del servidor | `8080` |

## Restricciones de Negocio

- **Mínimo estudiantes por ruta:** 5
- **Máximo estudiantes por ruta:** 16
- **Máximo tiempo por ruta:** 90 minutos
- **Tipo de vehículo:** Buseta (capacidad 16)
