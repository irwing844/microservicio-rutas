---
name: Microservicio Generación Rutas Escolares
description: Skill para desarrollar, configurar y mantener el microservicio de generación automática de rutas de transporte escolar para Trayectotec.
---

# Microservicio de Generación de Rutas Escolares

Este skill proporciona las instrucciones completas para desarrollar, desplegar y mantener el microservicio de generación automática de rutas escolares.

## Contexto del Proyecto

**Empresa:** Trayectotec S.A.  
**Proyecto GCP:** `trayecto-ec`  
**Colegio Piloto:** Spellman Cumbayá (identificador: `CS`)  
**Base de Datos:** Firebase Realtime Database  

### Problemática que Resuelve

El proceso manual de generación de rutas toma 1.5-2 semanas y requiere 4 coordinadoras. Este microservicio automatiza el proceso para completarse en menos de 15 minutos o incluso horas.

---

## Arquitectura del Sistema

```
┌─────────────────────────┐
│   Backoffice Angular    │  (Frontend existente)
└───────────┬─────────────┘
            │ POST /generar-rutas
            ▼
┌─────────────────────────┐
│   Cloud Run Service     │  (Python 3.11+)
│   Microservicio Rutas   │  Flask/FastAPI
└───────────┬─────────────┘
            │
    ┌───────┴───────┐
    ▼               ▼
┌───────────┐  ┌───────────┐
│  Firebase │  │   OSRM    │
│  Realtime │  │  Router   │
└───────────┘  └───────────┘
```

### Componentes Principales

| Componente | Tecnología | Función |
|------------|------------|---------|
| Microservicio | Python 3.11+ (Flask/FastAPI) | Leer fichas, ejecutar algoritmos, escribir rutas |
| Motor de Ruteo | OSRM (OpenStreetMap) | Calcular tiempos reales por carretera |
| Optimizador VRP | Google OR-Tools | Resolver problema de ruteo con restricciones |
| Base de Datos | Firebase Realtime Database | Almacenamiento de fichas, rutas, historial |
| Hosting | Google Cloud Run | Servicio serverless |

---

## Estructura de Nodos Firebase

### Nodos de Lectura

```
/produccionV2/
├── colegios/{idColegio}/
│   ├── coordenada/
│   │   ├── lat: number
│   │   └── lng: number
│   └── nombre: string
│
├── fichasParaIA/{idColegio}/
│   └── {cedula}|{tipoMarker}/
│       ├── cedula: string (10 dígitos)
│       ├── coordenada/
│       │   ├── lat: number
│       │   └── lng: number
│       ├── nombreEstudiante: string
│       └── tipoMarker: "entrada" | "salida" | "entrada/salida"
│
└── rutasAlumnosIds/{idColegio}/
    └── maxId: number
```

### Nodos de Escritura

```
/produccionV2/
├── rutasAlumnos/{idColegio}/{idRuta}/
│   ├── alumnos/
│   │   └── {cedula}/
│   │       ├── nombreEstudiante: string
│   │       ├── ordenEnRuta: number (1, 2, 3...)
│   │       └── tipoMarker: string
│   ├── descRuta: string (puede estar vacío)
│   └── tipoTransporte: "Buseta"
│
├── rutasAlumnosIds/{idColegio}/
│   └── maxId: number (actualizar al finalizar)
│
└── historialGeneracionRutas/{idColegio}/{timestamp}/
    ├── metadata/
    │   ├── timestamp: number (UNIX ms)
    │   ├── fechaHora: string (ISO 8601)
    │   ├── usuarioEjecutor: string
    │   ├── totalEstudiantes: number
    │   ├── totalRutasGeneradas: number
    │   ├── tiempoEjecucion: number (segundos)
    │   └── parametrosEntrada/
    ├── estadisticas/
    ├── rutasGeneradas/ (snapshot completo)
    ├── warnings: string[]
    └── errores: string[]
```

---

## Restricciones de Negocio (OBLIGATORIAS)

| Restricción | Valor | Nota |
|-------------|-------|------|
| **Mín. estudiantes por ruta** | 5 | Sin excepciones |
| **Máx. estudiantes por ruta** | 16 | Capacidad de buseta |
| **Máx. duración por ruta** | 90 minutos | Sin excepciones |
| **Tipo de vehículo** | Buseta (16 pasajeros) | Tipo único |
| **Tiempo máximo ejecución** | 15 minutos | SLA del servicio |
| **% asignación esperado** | ≥90% | KPI de calidad |

---

## Flujo del Algoritmo

### 1. Lectura de Datos
```python
# Leer desde Firebase
fichas = firebase.get(f"/produccionV2/fichasParaIA/{id_colegio}/")
colegio = firebase.get(f"/produccionV2/colegios/{id_colegio}/")
max_id = firebase.get(f"/produccionV2/rutasAlumnosIds/{id_colegio}/maxId")
```

### 2. Clasificación de Estudiantes
```python
# Separar por tipo de servicio
for key, ficha in fichas.items():
    tipo = ficha["tipoMarker"]
    if tipo in ["entrada", "entrada/salida"]:
        estudiantes_entrada.append(ficha)
    if tipo in ["salida", "entrada/salida"]:
        estudiantes_salida.append(ficha)
```

### 3. Construcción de Matriz de Tiempos
```python
# Usar OSRM table service
response = requests.get(
    f"{OSRM_URL}/table/v1/driving/{coordinates}",
    params={"annotations": "duration"}
)
time_matrix = response.json()["durations"]
```

### 4. Clustering Geográfico
```python
# K-means con matriz de tiempos
from sklearn.cluster import KMeans

k = math.ceil(n_estudiantes / 12)  # Estimación inicial
kmeans = KMeans(n_clusters=k)
clusters = kmeans.fit_predict(time_matrix)
```

### 5. Optimización VRP con OR-Tools
```python
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp

# Configurar VRP
manager = pywrapcp.RoutingIndexManager(
    len(locations), num_vehicles, depot
)
routing = pywrapcp.RoutingModel(manager)

# Restricción de tiempo (90 min máx)
routing.AddDimension(
    transit_callback_index,
    slack_max=0,
    capacity=90,
    fix_start_cumul_to_zero=True,
    name='Time'
)

# Restricción de capacidad (5-16 estudiantes)
routing.AddDimensionWithVehicleCapacity(
    demand_callback_index,
    slack_max=0,
    vehicle_capacities=[16] * num_vehicles,
    fix_start_cumul_to_zero=True,
    name='Capacity'
)
```

### 6. Persistencia en Firebase
```python
# Asignar IDs secuenciales
for i, ruta in enumerate(rutas_generadas):
    id_ruta = f"{id_colegio}{max_id + i + 1}"
    firebase.update(
        f"/produccionV2/rutasAlumnos/{id_colegio}/{id_ruta}",
        ruta.to_dict()
    )

# Actualizar maxId
firebase.update(
    f"/produccionV2/rutasAlumnosIds/{id_colegio}/",
    {"maxId": max_id + len(rutas_generadas)}
)
```

---

## API REST

### Endpoint Principal

```
POST /generar-rutas
Authorization: Bearer {OIDC_TOKEN}
Content-Type: application/json

{
    "idColegio": "CS",
    "usuarioEjecutor": "coordinador@trayectotec.com",
    "modo": "full"  // opcional, default: "full"
}
```

### Respuesta Exitosa (200 OK)

```json
{
    "mensaje": "Se generaron 64 rutas exitosamente",
    "idColegio": "CS",
    "totalFichasLeidas": 1018,
    "totalEstudiantesProcesados": 1018,
    "totalRutasGeneradas": 64,
    "porcentajeAsignacion": 0.92,
    "noAsignados": ["1721834735|entrada"],
    "historialPath": "/produccionV2/historialGeneracionRutas/CS/1707123456789",
    "estadisticas": {
        "rutasEntrada": 52,
        "rutasSalida": 12,
        "promedioEstudiantesPorRuta": 11.25,
        "tiempoEjecucion": 12.5
    }
}
```

### Códigos de Error

| Código | Descripción |
|--------|-------------|
| 400 | Parámetros inválidos o idColegio faltante |
| 404 | Colegio no encontrado o sin fichas |
| 500 | Error interno del servidor |

### Endpoint de Salud

```
GET /health
Response: {"status": "healthy", "timestamp": "..."}
```

---

## Configuración de Cloud Run

### Variables de Entorno

```bash
PROJECT_ID=trayecto-ec
ID_COLEGIO_DEFAULT=CS
FIREBASE_DB_URL=https://trayecto-ec-default-rtdb.firebaseio.com
OSRM_URL=https://router.project-osrm.org
LOG_LEVEL=INFO
TIMEOUT_GLOBAL_MIN=15
```

### Recursos Computacionales

```yaml
cpu: 4
memory: 8Gi
timeout: 900s  # 15 minutos
max-instances: 5
min-instances: 0
concurrency: 1  # Una solicitud a la vez
```

### Service Account

```
cr-rutas-ia@trayecto-ec.iam.gserviceaccount.com
```

Roles necesarios:
- Firebase Realtime Database Admin
- Secret Manager Secret Accessor
- Cloud Logging Writer

---

## Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Instalar dependencias del sistema
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copiar requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar código
COPY . .

EXPOSE 8080

CMD exec gunicorn --bind :8080 --workers 1 --threads 8 --timeout 0 main:app
```

---

## Dependencias (requirements.txt)

```
flask>=2.3.0
gunicorn>=21.0.0
firebase-admin>=6.2.0
google-cloud-firestore>=2.13.0
ortools>=9.7.0
scikit-learn>=1.3.0
numpy>=1.24.0
pandas>=2.0.0
requests>=2.31.0
python-dotenv>=1.0.0
```

---

## Comandos de Despliegue

### Build y Deploy

```bash
# Autenticación
gcloud auth login
gcloud config set project trayecto-ec

# Build de la imagen
gcloud builds submit --tag gcr.io/trayecto-ec/rutas-ia

# Despliegue a Cloud Run
gcloud run deploy rutas-ia \
  --image gcr.io/trayecto-ec/rutas-ia \
  --platform managed \
  --region us-central1 \
  --service-account cr-rutas-ia@trayecto-ec.iam.gserviceaccount.com \
  --set-env-vars PROJECT_ID=trayecto-ec,FIREBASE_DB_URL=https://trayecto-ec-default-rtdb.firebaseio.com \
  --set-secrets FIREBASE_CREDENTIALS=firebase-credentials:latest \
  --cpu 4 \
  --memory 8Gi \
  --timeout 900 \
  --max-instances 5 \
  --min-instances 0 \
  --concurrency 1 \
  --no-allow-unauthenticated
```

---

## Pruebas

### Test Unitario Ejemplo

```python
def test_clustering_respeta_capacidad():
    estudiantes = generar_estudiantes_sinteticos(100)
    clusters = aplicar_clustering(estudiantes, max_size=16)
    
    for cluster in clusters:
        assert len(cluster) <= 16
        assert len(cluster) >= 5

def test_ruta_cumple_tiempo_maximo():
    ruta = generar_ruta_test()
    tiempo_total = calcular_tiempo_ruta(ruta)
    
    assert tiempo_total <= 90
```

### Test E2E

```bash
curl -X POST https://rutas-ia-xxxx-uc.a.run.app/generar-rutas \
  -H "Authorization: Bearer ${OIDC_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"idColegio": "CS", "usuarioEjecutor": "test@trayectotec.com"}'
```

---

## Métricas de Éxito

| Métrica | Valor Esperado | Descripción |
|---------|----------------|-------------|
| Tiempo de ejecución | ≤15 min | Para 1,018 estudiantes |
| % Asignación | ≥90% | Estudiantes con ruta |
| Cumplimiento capacidad | 100% | 5-16 por ruta |
| Cumplimiento tiempo | 100% | ≤90 min por ruta |
| Rutas generadas | ~64 | Similar al proceso manual |

---

## Seguridad y Privacidad

### Datos Sensibles Manejados

- Nombres completos de estudiantes (PII)
- Números de cédula ecuatorianos
- Coordenadas GPS de domicilios

### Buenas Prácticas

1. **No logear PII** en stdout
2. Usar **HTTPS obligatorio**
3. Autenticación **IAM/OIDC** en endpoints
4. Credenciales en **Secret Manager**
5. Retención limitada de historiales (máx. 20)

### Anonimización para Publicaciones (TFM)

```python
import hashlib

def anonimizar_cedula(cedula: str, salt: str) -> str:
    return hashlib.sha256(f"{cedula}{salt}".encode()).hexdigest()[:10]
```

---

## Checklist de Pre-Despliegue

- [ ] Credenciales de Firebase en Secret Manager
- [ ] Service Account con permisos mínimos
- [ ] Variables de entorno documentadas
- [ ] Tests pasando en CI/CD
- [ ] Dockerfile probado localmente
- [ ] Cloud Run configurado (4 CPU, 8GB)
- [ ] Reglas de seguridad de Firebase actualizadas
- [ ] Endpoint protegido con IAM/OIDC
- [ ] Logging configurado (nivel INFO)
- [ ] Monitoring y alertas configuradas
- [ ] Documentación README actualizada
- [ ] Plan de rollback definido

---

## Referencias

- [Firebase Realtime Database](https://firebase.google.com/docs/database)
- [Google Cloud Run](https://cloud.google.com/run/docs)
- [OR-Tools VRP Guide](https://developers.google.com/optimization/routing)
- [OSRM API Documentation](http://project-osrm.org/docs/v5.24.0/api/)
- [scikit-learn Clustering](https://scikit-learn.org/stable/modules/clustering.html)

---

## Contacto

Para preguntas sobre esta especificación:  
📧 equipo-desarrollo@trayectotec.com
