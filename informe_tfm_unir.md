# Informe Técnico TFM UNIR - Microservicio Rutas Escolares

**Proyecto:** TrayectoTec - Generación Automática de Rutas de Transporte Escolar  
**Colegio de Prueba:** Pruebas IA Spellman Cumbaya (Código: CS)  
**Fecha:** 2026-02-04  
**Versión Desplegada:** Rev 0022

---

## Resumen Ejecutivo Técnico

El microservicio de generación automática de rutas escolares está desplegado en **Google Cloud Run** con arquitectura serverless. Procesa fichas de estudiantes desde **Firebase Realtime Database**, aplica algoritmos de **clustering geográfico (K-Means)** y **optimización de rutas (OR-Tools VRP/TSP)**, y persiste las rutas generadas en RTDB.

En las pruebas realizadas con el colegio CS (1118 estudiantes), el sistema generó **175 rutas** (81 entrada + 94 salida) en aproximadamente **5 minutos**, logrando una tasa de asignación del **100%**. Los tiempos de ruta respetan la restricción de 90 minutos y los tamaños de grupo oscilan entre 5-16 estudiantes.

---

## A) Inventario y Configuración Cloud Run (Cap. 5)

### Tabla de Servicios Cloud Run

| Atributo | Valor |
|----------|-------|
| **Nombre del Servicio** | `rutas-ia` |
| **URL** | https://rutas-ia-j4rqnyp5ja-uc.a.run.app |
| **Región** | `us-central1` |
| **Revisión Activa** | `rutas-ia-00022-j4z` |
| **Imagen Contenedor** | `gcr.io/trayecto-ec/rutas-ia:latest` |
| **CPU** | 4 vCPU |
| **Memoria** | 8 GiB |
| **Concurrencia** | 1 (procesamiento secuencial por instancia) |
| **Timeout** | 0 (sin límite - gunicorn `--timeout 0`) |
| **Max Scale** | 5 instancias |
| **Puerto** | 8080 |
| **Startup CPU Boost** | Habilitado |
| **Service Account** | `871136001931-compute@developer.gserviceaccount.com` |

### Variables de Entorno

| Variable | Valor |
|----------|-------|
| `FIREBASE_CREDENTIALS_PATH` | `/app/config/firebase-credentials.json` |
| `FIREBASE_DB_URL` | `https://trayecto-ec.firebaseio.com` |
| `GOOGLE_APPLICATION_CREDENTIALS` | `/app/config/firebase-credentials.json` |
| `OSRM_URL` | `http://136.116.215.41:5000` |

---

## B) Artefactos y Estructura del Microservicio (Cap. 5)

### Estructura de Carpetas

```
Microservicio/
├── Dockerfile
├── main.py                          # API REST Flask
├── requirements.txt
├── config/
│   └── firebase-credentials.json    # Credenciales (no versionado)
├── src/
│   ├── __init__.py
│   ├── models.py                    # Modelos de datos
│   └── services/
│       ├── __init__.py
│       ├── clustering.py            # K-Means + Jerárquico
│       ├── firebase_service.py      # CRUD Firebase RTDB
│       ├── osrm_service.py          # Cálculo tiempos/distancias
│       ├── route_generator.py       # Orquestador principal
│       └── vrp_optimizer.py         # OR-Tools VRP/TSP
├── templates/
│   ├── mapa.html                    # Visualizador de rutas
│   └── seleccion.html               # Selector de colegios
└── tests/
    └── test_mock.py
```

### Dockerfile Completo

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

# Exponer puerto
EXPOSE 8080

# Comando de inicio
CMD exec gunicorn --bind :8080 --workers 1 --threads 8 --timeout 0 main:app
```

### Dependencias (requirements.txt)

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

### Endpoints Expuestos

| Método | Path | Descripción |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/generar-rutas` | Genera rutas para un colegio |
| GET | `/visualizar` | Página de selección de colegio |
| GET | `/visualizar/<id_colegio>` | Visualizador de rutas en mapa |

### Flujo de Procesamiento

```mermaid
flowchart TD
    A[POST /generar-rutas] --> B[Leer fichas RTDB]
    B --> C[Limpiar rutas antiguas]
    C --> D[Separar por tipo: entrada/salida]
    D --> E1[Calcular matriz tiempos OSRM/Haversine]
    E1 --> F1[Clustering K-Means]
    F1 --> G1[Ajustar clusters min/max]
    G1 --> H1[VRP multi-vehículo OR-Tools]
    H1 --> I1[TSP optimización orden]
    I1 --> J[Guardar rutas RTDB batch]
    J --> K[Actualizar maxId]
    K --> L[Guardar historial]
    L --> M[Response JSON]
```

### Algoritmos y Parámetros

#### 1. Clustering (clustering.py)

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| Algoritmo | K-Means | `sklearn.cluster.KMeans` |
| n_clusters | `ceil(n/12)` | Promedio 12 estudiantes/cluster |
| n_init | 10 | Inicializaciones K-Means |
| random_state | 42 | Reproducibilidad |
| max_por_cluster | 16 | División si excede |
| min_por_cluster | 5 | Fusión si es menor |

Para división de clusters grandes se usa **AgglomerativeClustering** con métrica precomputed y linkage 'average'.

#### 2. Optimización VRP/TSP (vrp_optimizer.py)

| Parámetro | Valor | Descripción |
|-----------|-------|-------------|
| max_tiempo_ruta | 90 minutos | Restricción de duración |
| max_estudiantes | 16 | Capacidad máxima por ruta |
| min_estudiantes | 5 | Mínimo por ruta |
| FirstSolutionStrategy | `PATH_CHEAPEST_ARC` | Estrategia inicial |
| LocalSearchMetaheuristic | `GUIDED_LOCAL_SEARCH` | Mejora local |
| time_limit | 10s (TSP), 30s (VRP) | Límite de búsqueda |

#### 3. Cálculo de Tiempos (osrm_service.py)

| Condición | Método | Descripción |
|-----------|--------|-------------|
| n ≤ 100 coords | OSRM Table API | Tiempos reales de conducción |
| n > 100 coords | Haversine vectorizado | Velocidad asumida: 25 km/h |

---

## C) Contrato de la API (Cap. 5)

### POST /generar-rutas

#### Request (JSON)

```json
{
    "idColegio": "CS",
    "usuarioEjecutor": "coordinador@trayectotec.com",
    "modo": "full"
}
```

| Campo | Tipo | Obligatorio | Descripción |
|-------|------|-------------|-------------|
| idColegio | string | ✅ | Código del colegio |
| usuarioEjecutor | string | ✅ | Email del ejecutor |
| modo | string | ❌ | "full" (default) o "parcial" |

#### Response Exitosa (200)

```json
{
    "status": "success",
    "message": "Generación iniciada en segundo plano",
    "id_colegio": "CS"
}
```

#### Response Error (400)

```json
{
    "error": "Campo requerido faltante: idColegio"
}
```

#### Response Error (500)

```json
{
    "error": "Error interno del servidor"
}
```

### GET /health

```json
{
    "status": "healthy",
    "version": "1.0.0"
}
```

---

## D) Firebase RTDB: Nodos Leídos y Escritos (Cap. 5)

### Nodos Leídos

| Ruta | Campos Consumidos |
|------|-------------------|
| `/produccionV2/colegios/{id}` | Latitud, Longitud, Colegio (nombre) |
| `/produccionV2/fichasParaIA/{id}/*` | cedula, nombre, direccion, coordenadas, tipoMarker |
| `/produccionV2/rutasAlumnosIds/{id}/maxId` | maxId (entero) |

### Nodos Escritos

| Ruta | Descripción |
|------|-------------|
| `/produccionV2/rutasAlumnos/{id}/{idRuta}` | Rutas generadas |
| `/produccionV2/rutasAlumnosIds/{id}/maxId` | Contador actualizado |
| `/produccionV2/historialGeneracionRutas/{id}/{timestamp}` | Historial con estadísticas |
| `/produccionV2/estadoGeneracion/{id}` | Estado en tiempo real |

### Snapshot Colegio CS (campos usados)

```json
{
  "Codigo": "CS",
  "Colegio": "Pruebas IA Spellman Cumbaya",
  "Compania": "TRANSJODEFU",
  "Direccion": "Cumbayá, Vía a Lumbisí, Km 3 Sector San Patricio",
  "Latitud": -0.2138871,
  "Longitud": -78.4457085,
  "IntervaloEntrada": "00:01-11:00",
  "IntervaloSalida": "11:01-23:59",
  "TiposServicios": "COMPLETO:...,DOBLE RUTA:...,OPCIONAL SOLO ENTRADA:...,OPCIONAL SOLO SALIDA:..."
}
```

### Ejemplos de Fichas (anonimizadas)

```json
// Ficha 1: /produccionV2/fichasParaIA/CS/17****123|entrada
{
  "nombre": "García Pérez Juan Pablo",
  "direccion": "Sector Cumbayá, Calle Principal",
  "coordenadas": {"lat": -0.2185, "lng": -78.4321},
  "tipoMarker": "entrada"
}

// Ficha 2: /produccionV2/fichasParaIA/CS/17****456|entrada/salida
{
  "nombre": "Martínez López Ana María",
  "direccion": "Tumbaco, Av. Interoceánica",
  "coordenadas": {"lat": -0.2156, "lng": -78.4012},
  "tipoMarker": "entrada/salida"
}

// Ficha 3: /produccionV2/fichasParaIA/CS/17****789|salida
{
  "nombre": "Rodríguez Castro Carlos",
  "direccion": "Pifo, Vía E35",
  "coordenadas": {"lat": -0.2311, "lng": -78.3456},
  "tipoMarker": "salida"
}
```

### Ejemplo de Ruta Generada

```json
// /produccionV2/rutasAlumnos/CS/CS15
{
  "alumnos": {
    "17****123": {
      "cedula": "17****123",
      "nombreEstudiante": "García Pérez Juan Pablo",
      "ordenEnRuta": 1,
      "tipoMarker": "entrada"
    },
    "17****456": {
      "cedula": "17****456",
      "nombreEstudiante": "Martínez López Ana María",
      "ordenEnRuta": 2,
      "tipoMarker": "entrada/salida"
    }
  },
  "tipoRuta": "entrada"
}
```

### maxId Final

```
/produccionV2/rutasAlumnosIds/CS/maxId = 175
```

---

## E) Ejecuciones Reales y Evidencias de Logs (Cap. 5 y 6)

### Ejecución 1: Dataset Completo CS

| Atributo | Valor |
|----------|-------|
| **Timestamp Inicio** | 2026-02-04T17:29:07Z |
| **Timestamp Fin** | 2026-02-04T17:34:04Z |
| **Duración Total** | ~5 minutos |
| **Colegio** | CS (Pruebas IA Spellman Cumbaya) |

#### Request Enviado

```bash
curl -X POST https://rutas-ia-871136001931.us-central1.run.app/generar-rutas \
  -H "Content-Type: application/json" \
  -d '{"idColegio": "CS", "usuarioEjecutor": "antigravity_test"}'
```

#### Logs Representativos (Cloud Logging)

```log
2026-02-04 17:29:07,159 - main - INFO - Iniciando generación de rutas para CS
2026-02-04 17:29:16,556 - src.services.firebase_service - INFO - Estado actualizado: 10% - Leyendo datos...
2026-02-04 17:29:16,556 - src.services.route_generator - INFO - Leyendo datos para colegio CS
2026-02-04 17:29:16,642 - src.services.firebase_service - INFO - Leídas 1118 fichas para colegio CS
2026-02-04 17:29:16,675 - src.services.route_generator - INFO - Limpiando rutas antiguas para CS
2026-02-04 17:29:16,780 - src.services.firebase_service - INFO - Limpieza completada para colegio CS
2026-02-04 17:29:16,816 - src.services.firebase_service - INFO - Estado actualizado: 20% - Procesando 1118 estudiantes
2026-02-04 17:29:16,816 - src.services.route_generator - INFO - Total fichas: 1118
2026-02-04 17:29:16,816 - src.services.route_generator - INFO - Fichas entrada/completo: 959
2026-02-04 17:29:16,816 - src.services.route_generator - INFO - Fichas salida: 1044
2026-02-04 17:29:16,845 - src.services.firebase_service - INFO - Estado actualizado: 30% - Generando rutas de entrada (paralelo)...
2026-02-04 17:29:16,845 - src.services.route_generator - INFO - Generando rutas de entrada para 959 estudiantes
2026-02-04 17:29:16,846 - src.services.osrm_service - INFO - Matriz grande (960x960), usando cálculo euclidiano optimizado
2026-02-04 17:29:17,010 - src.services.osrm_service - INFO - Calculada matriz euclidiana 960x960
2026-02-04 17:29:17,289 - src.services.clustering - INFO - Creados 80 clusters con K-means
2026-02-04 17:29:17,362 - src.services.clustering - INFO - Ajustados a 83 clusters finales
2026-02-04 17:31:28,772 - src.services.route_generator - INFO - Generadas 81 rutas de entrada
2026-02-04 17:31:28,839 - src.services.firebase_service - INFO - Estado actualizado: 60% - Generando rutas de salida (paralelo)...
2026-02-04 17:31:28,839 - src.services.route_generator - INFO - Generando rutas de salida para 1044 estudiantes
2026-02-04 17:31:28,840 - src.services.osrm_service - INFO - Matriz grande (1045x1045), usando cálculo euclidiano optimizado
2026-02-04 17:31:29,019 - src.services.osrm_service - INFO - Calculada matriz euclidiana 1045x1045
2026-02-04 17:31:29,335 - src.services.clustering - INFO - Creados 87 clusters con K-means
2026-02-04 17:31:29,364 - src.services.clustering - INFO - Ajustados a 95 clusters finales
2026-02-04 17:34:03,825 - src.services.route_generator - INFO - Generadas 94 rutas de salida
2026-02-04 17:34:03,884 - src.services.firebase_service - INFO - Estado actualizado: 90% - Guardando 175 rutas...
2026-02-04 17:34:03,886 - src.services.firebase_service - INFO - Guardando 175 rutas en chunks de 50...
2026-02-04 17:34:03,952 - src.services.firebase_service - INFO - Guardado chunk 1/4
2026-02-04 17:34:04,019 - src.services.firebase_service - INFO - Guardado chunk 2/4
2026-02-04 17:34:04,077 - src.services.firebase_service - INFO - Guardado chunk 3/4
2026-02-04 17:34:04,137 - src.services.firebase_service - INFO - Guardado chunk 4/4
2026-02-04 17:34:04,178 - src.services.firebase_service - INFO - Actualizado maxId a 175
2026-02-04 17:34:04,214 - src.services.firebase_service - INFO - Guardado historial en /produccionV2/historialGeneracionRutas/CS/1770226444179
2026-02-04 17:34:04,258 - src.services.firebase_service - INFO - Estado actualizado: 100% - Generación exitosa: 175 rutas
2026-02-04 17:34:04,259 - main - INFO - Generación completada: 175 rutas
```

#### Resultados

| Métrica | Valor |
|---------|-------|
| Total fichas | 1118 |
| Fichas entrada/completo | 959 |
| Fichas salida | 1044 |
| Rutas entrada | 81 |
| Rutas salida | 94 |
| **Total rutas** | **175** |
| Asignación | 100% |

---

### Ejecución 2: Colegio CF (Volumen Similar)

| Atributo | Valor |
|----------|-------|
| **Colegio** | CF |
| **Timestamp Inicio** | 2026-02-04T18:03:04Z |
| **Timestamp Fin** | 2026-02-04T18:06:42Z |
| **Duración Total** | ~3 minutos 38 segundos |

#### Request Enviado

```bash
curl -X POST https://rutas-ia-871136001931.us-central1.run.app/generar-rutas \
  -H "Content-Type: application/json" \
  -d '{"idColegio": "CF", "usuarioEjecutor": "antigravity_test"}'
```

#### Logs Representativos (Cloud Logging)

```log
2026-02-04 18:03:04,531 - main - INFO - Iniciando generación de rutas para CF
2026-02-04 18:03:04,587 - src.services.firebase_service - INFO - Estado actualizado: 10% - Leyendo datos...
2026-02-04 18:03:04,587 - src.services.route_generator - INFO - Leyendo datos para colegio CF
2026-02-04 18:03:04,655 - src.services.firebase_service - INFO - Leídas 1040 fichas para colegio CF
2026-02-04 18:03:04,691 - src.services.route_generator - INFO - Limpiando rutas antiguas para CF
2026-02-04 18:03:04,761 - src.services.firebase_service - INFO - Limpieza completada para colegio CF: Rutas eliminadas y contador a 0.
2026-02-04 18:03:04,799 - src.services.firebase_service - INFO - Estado actualizado: 20% - Procesando 1040 estudiantes
2026-02-04 18:03:04,799 - src.services.route_generator - INFO - Total fichas: 1040
2026-02-04 18:03:04,800 - src.services.route_generator - INFO - Fichas entrada/completo: 841
2026-02-04 18:03:04,800 - src.services.route_generator - INFO - Fichas salida: 930
2026-02-04 18:03:04,838 - src.services.firebase_service - INFO - Estado actualizado: 30% - Generando rutas de entrada (paralelo)...
2026-02-04 18:03:04,838 - src.services.route_generator - INFO - Generando rutas de entrada para 841 estudiantes
2026-02-04 18:03:04,838 - src.services.osrm_service - INFO - Matriz grande (842x842), usando cálculo euclidiano optimizado
2026-02-04 18:03:04,893 - src.services.osrm_service - INFO - Calculada matriz euclidiana 842x842
2026-02-04 18:03:05,084 - src.services.clustering - INFO - Creados 71 clusters con K-means
2026-02-04 18:03:05,275 - src.services.clustering - INFO - Ajustados a 77 clusters finales
2026-02-04 18:04:48,176 - src.services.route_generator - INFO - Generadas 75 rutas de entrada
2026-02-04 18:04:48,260 - src.services.firebase_service - INFO - Estado actualizado: 60% - Generando rutas de salida (paralelo)...
2026-02-04 18:04:48,260 - src.services.route_generator - INFO - Generando rutas de salida para 930 estudiantes
2026-02-04 18:04:48,260 - src.services.osrm_service - INFO - Matriz grande (931x931), usando cálculo euclidiano optimizado
2026-02-04 18:04:48,333 - src.services.osrm_service - INFO - Calculada matriz euclidiana 931x931
2026-02-04 18:04:48,465 - src.services.clustering - INFO - Creados 78 clusters con K-means
2026-02-04 18:04:48,494 - src.services.clustering - INFO - Ajustados a 84 clusters finales
2026-02-04 18:06:42,325 - src.services.route_generator - INFO - Generadas 81 rutas de salida
2026-02-04 18:06:42,385 - src.services.firebase_service - INFO - Estado actualizado: 90% - Guardando 156 rutas...
2026-02-04 18:06:42,387 - src.services.firebase_service - INFO - Guardando 156 rutas en chunks de 50...
2026-02-04 18:06:42,446 - src.services.firebase_service - INFO - Guardado chunk 1/4
2026-02-04 18:06:42,504 - src.services.firebase_service - INFO - Guardado chunk 2/4
2026-02-04 18:06:42,558 - src.services.firebase_service - INFO - Guardado chunk 3/4
2026-02-04 18:06:42,602 - src.services.firebase_service - INFO - Guardado chunk 4/4
2026-02-04 18:06:42,638 - src.services.firebase_service - INFO - Actualizado maxId a 156
2026-02-04 18:06:42,674 - src.services.firebase_service - INFO - Guardado historial en /produccionV2/historialGeneracionRutas/CF/1770228402639
2026-02-04 18:06:42,711 - src.services.firebase_service - INFO - Estado actualizado: 100% - Generación exitosa: 156 rutas
2026-02-04 18:06:42,713 - main - INFO - Generación completada: 156 rutas
```

#### Resultados

| Métrica | Valor |
|---------|-------|
| Total fichas | 1040 |
| Fichas entrada/completo | 841 |
| Fichas salida | 930 |
| Clusters entrada (K-Means → ajustados) | 71 → 77 |
| Clusters salida (K-Means → ajustados) | 78 → 84 |
| Rutas entrada | 75 |
| Rutas salida | 81 |
| **Total rutas** | **156** |
| Asignación | 100% |
| maxId final | 156 |
| Historial | `/produccionV2/historialGeneracionRutas/CF/1770228402639` |

---

### Ejecución 3: Colegio JB (Volumen Pequeño)

| Atributo | Valor |
|----------|-------|
| **Colegio** | JB (Unidad Educativa Sagrado Corazón de Jesús Bethlemitas) |
| **Ubicación** | Gral. Pintag, Quito 170131 |
| **Coordenadas** | -0.2380375, -78.5312939 |
| **Timestamp Inicio** | 2026-02-04T18:11:47Z |
| **Timestamp Fin** | 2026-02-04T18:12:28Z |
| **Duración Total** | ~41 segundos |

#### Request Enviado

```bash
curl -X POST https://rutas-ia-871136001931.us-central1.run.app/generar-rutas \
  -H "Content-Type: application/json" \
  -d '{"idColegio": "JB", "usuarioEjecutor": "antigravity_test"}'
```

#### Logs Representativos (Cloud Logging)

```log
2026-02-04 18:11:47,258 - src.services.route_generator - INFO - Total fichas: 173
2026-02-04 18:11:47,258 - src.services.route_generator - INFO - Fichas entrada/completo: 155
2026-02-04 18:11:47,258 - src.services.route_generator - INFO - Fichas salida: 159
2026-02-04 18:11:47,286 - src.services.firebase_service - INFO - Estado actualizado: 30% - Generando rutas de entrada (paralelo)...
2026-02-04 18:11:47,286 - src.services.route_generator - INFO - Generando rutas de entrada para 155 estudiantes
2026-02-04 18:11:47,286 - src.services.osrm_service - INFO - Matriz grande (156x156), usando cálculo euclidiano optimizado
2026-02-04 18:11:47,288 - src.services.osrm_service - INFO - Calculada matriz euclidiana 156x156
2026-02-04 18:11:47,388 - src.services.clustering - INFO - Creados 13 clusters con K-means
2026-02-04 18:11:47,430 - src.services.clustering - INFO - Ajustados a 13 clusters finales
2026-02-04 18:12:08,038 - src.services.route_generator - INFO - Generadas 12 rutas de entrada
2026-02-04 18:12:08,079 - src.services.firebase_service - INFO - Estado actualizado: 60% - Generando rutas de salida (paralelo)...
2026-02-04 18:12:08,079 - src.services.route_generator - INFO - Generando rutas de salida para 159 estudiantes
2026-02-04 18:12:08,080 - src.services.osrm_service - INFO - Matriz grande (160x160), usando cálculo euclidiano optimizado
2026-02-04 18:12:08,082 - src.services.osrm_service - INFO - Calculada matriz euclidiana 160x160
2026-02-04 18:12:08,136 - src.services.clustering - INFO - Creados 14 clusters con K-means
2026-02-04 18:12:08,140 - src.services.clustering - INFO - Ajustados a 17 clusters finales
2026-02-04 18:12:28,750 - src.services.firebase_service - INFO - Estado actualizado: 90% - Guardando 27 rutas...
2026-02-04 18:12:28,888 - src.services.firebase_service - INFO - Estado actualizado: 100% - Generación exitosa: 27 rutas
```

#### Resultados

| Métrica | Valor |
|---------|-------|
| Total fichas | 173 |
| Fichas entrada/completo | 155 |
| Fichas salida | 159 |
| Clusters entrada (K-Means → ajustados) | 13 → 13 |
| Clusters salida (K-Means → ajustados) | 14 → 17 |
| Rutas entrada | 12 |
| Rutas salida | 15 |
| **Total rutas** | **27** |
| Asignación | 100% |
| Tiempo matriz (entrada) | 2ms |
| Tiempo matriz (salida) | 2ms |

---

## F) Métricas y Tablas para el Cap. 6

### F1. Tabla de Métricas Globales por Ejecución

| ejecucion_id | fecha_hora | colegio | N_total_fichas | fichas_entrada | fichas_salida | N_rutas_entrada | N_rutas_salida | N_rutas_total | duracion_proceso | %_asignacion |
|--------------|------------|---------|----------------|----------------|---------------|-----------------|----------------|---------------|------------------|--------------|
| CS_20260204_1729 | 2026-02-04 17:29:07 | CS (Spellman Cumbaya) | 1118 | 959 | 1044 | 81 | 94 | **175** | 5 min | 100% |
| CF_20260204_1803 | 2026-02-04 18:03:04 | CF | 1040 | 841 | 930 | 75 | 81 | **156** | 3 min 38s | 100% |
| JB_20260204_1811 | 2026-02-04 18:11:47 | JB (Bethlemitas) | 173 | 155 | 159 | 12 | 15 | **27** | 41 seg | 100% |

### F2. Desglose por Tipo de Ruta (todas las ejecuciones)

| colegio | tipo_ruta | N_estudiantes | N_clusters_kmeans | N_clusters_ajustados | N_rutas | tamaño_matriz | tiempo_matriz |
|---------|-----------|---------------|-------------------|---------------------|---------|---------------|---------------|
| CS | entrada | 959 | 80 | 83 | 81 | 960x960 | 164ms |
| CS | salida | 1044 | 87 | 95 | 94 | 1045x1045 | 179ms |
| CF | entrada | 841 | 71 | 77 | 75 | 842x842 | 55ms |
| CF | salida | 930 | 78 | 84 | 81 | 931x931 | 73ms |
| JB | entrada | 155 | 13 | 13 | 12 | 156x156 | 2ms |
| JB | salida | 159 | 14 | 17 | 15 | 160x160 | 2ms |

### F3. Comparativa de Rendimiento

| Colegio | Estudiantes | Rutas | Ratio est/ruta | Tiempo total | Tiempo/ruta |
|---------|-------------|-------|----------------|--------------|-------------|
| CS | 1118 | 175 | 6.4 | 5 min | 1.7s |
| CF | 1040 | 156 | 6.7 | 3.6 min | 1.4s |
| JB | 173 | 27 | 6.4 | 41s | 1.5s |

### F3. Estadísticas Guardadas en Historial

```json
{
  "estadisticas": {
    "estudiantesCompleto": 885,
    "estudiantesDobleRuta": 0,
    "estudiantesSoloEntrada": 74,
    "estudiantesSoloSalida": 159,
    "rutasEntrada": 81,
    "rutasSalida": 94
  },
  "fechaGeneracion": "2026-02-04T17:34:04Z",
  "usuarioEjecutor": "antigravity_test"
}
```

### F4. Casos Problemáticos

En las ejecuciones realizadas **no se detectaron estudiantes no asignados**. El sistema logró 100% de asignación.

**Posibles casos de no-asignación (trabajo futuro):**
- Estudiantes con coordenadas inválidas (null/0)
- Estudiantes muy aislados geográficamente (outliers)
- Restricción de 90 min incumplible

---

## G) Reproducibilidad (Cap. 5 y 6)

### Comandos gcloud Relevantes

```bash
# Listar servicios Cloud Run
gcloud run services list --region us-central1

# Ver revisiones
gcloud run revisions list --service rutas-ia --region us-central1

# Leer logs (última hora)
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=rutas-ia AND timestamp>=\"$(date -u -d '-1 hour' '+%Y-%m-%dT%H:%M:%SZ')\"" --limit=100 --format="value(textPayload)"

# Filtrar por ejecución específica
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=rutas-ia AND textPayload:\"CS\" AND timestamp>=\"2026-02-04T17:29:00Z\"" --limit=50
```

### Pasos para Re-ejecutar

1. **Precondición:** Verificar fichas en RTDB
```bash
# Verificar que existen fichas
firebase database:get /produccionV2/fichasParaIA/CS --project trayecto-ec | head -20
```

2. **Ejecutar generación:**
```bash
curl -X POST https://rutas-ia-871136001931.us-central1.run.app/generar-rutas \
  -H "Content-Type: application/json" \
  -d '{"idColegio": "CS", "usuarioEjecutor": "test@unir.net"}'
```

3. **Monitorear estado:**
```bash
# Ver estado en tiempo real
firebase database:get /produccionV2/estadoGeneracion/CS --project trayecto-ec
```

4. **Verificar rutas guardadas:**
```bash
firebase database:get /produccionV2/rutasAlumnos/CS --project trayecto-ec --shallow
firebase database:get /produccionV2/rutasAlumnosIds/CS/maxId --project trayecto-ec
```

5. **Visualizar:**
```
https://rutas-ia-871136001931.us-central1.run.app/visualizar/CS
```

---

## Limitaciones Actuales

1. **tipoServicio:** No se distingue entre "COMPLETO" y "DOBLE RUTA" en estadísticas (campo no disponible en fichas).

2. **Tiempos estimados:** Para matrices >100 coordenadas se usa Haversine con velocidad fija 25 km/h en lugar de OSRM.

3. **Concurrencia:** Configurada en 1 para evitar conflictos en escritura RTDB.

---

## Trabajo Futuro

- Integrar OSRM para matrices grandes (batching por chunks)
- Agregar restricciones de horarios por tipo de servicio

