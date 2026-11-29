# Sistema de Citas Médicas y Órdenes de Laboratorio (Opción 4: Citas Médicas y Laboratorio)

## 1. Datos del alumno
- Erik Estrada Vázquez - 22140765

## 2. Descripción y Arquitectura del Sistema

El sistema implementa una plataforma de **Agendamiento de Citas Médicas y Órdenes de Laboratorio** bajo una arquitectura SOA basada en 6 microservicios desarrollados con **FastAPI**, persistencia aislada en **SQLite** por servicio, comunicación síncrona **REST/HTTP** y mensajería asíncrona con **RabbitMQ**.

Cuando se solicita una cita (`POST /citas`), el Orquestador valida al paciente y la disponibilidad del horario, registra la cita en estado `PENDIENTE_COBRO`, reserva el horario y solicita el cobro al servicio de pagos. Si el cobro es rechazado, ejecuta un *rollback* distribuido liberando el horario (`DISPONIBLE`) y marcando la cita como `CANCELADA_POR_PAGO`. Si el cobro es aprobado, confirma la cita y publica eventos asíncronos para recordatorios y laboratorio (cuando corresponde), con reintentos y envío a *Dead Letter Queue* (`*_dlq`) ante errores de procesamiento.

```mermaid
flowchart LR
    Cliente["Cliente / Swagger / Pruebas"]

    subgraph Sync["Servicios Síncronos (HTTP)"]
        S1[":8001 Catálogo y Agendas\n(SQLite)\nGET /medicos, /horarios\nPATCH /horarios/{id}/estado"]
        S2[":8002 Pacientes\n(SQLite)\nGET /pacientes/{id}"]
        S3[":8003 Orquestador de Citas\n(SQLite)\nPOST /citas, GET /citas"]
        S4[":8004 Facturación y Cobros\n(SQLite)\nPOST /cobros, GET /cobros"]
    end

    subgraph MQ["RabbitMQ (AMQP :5672 / UI :15672)"]
        EX["Exchange por defecto ('')"]
        Q1[("recordatorios_queue\nRK: recordatorios_queue\nDLX -> recordatorios_dlq")]
        D1[("recordatorios_dlq")]
        Q2[("laboratorio_queue\nRK: laboratorio_queue\nDLX -> laboratorio_dlq")]
        D2[("laboratorio_dlq")]
    end

    subgraph Async["Workers Asíncronos"]
        S5[":8005 Worker Recordatorios\n(SQLite)\nGET /recordatorios\nPOST /recordatorios/probar-fallo"]
        S6[":8006 Worker Laboratorio\n(SQLite)\nGET /laboratorio/ordenes"]
    end

    Cliente -->|"POST /citas"| S3
    S3 -->|"GET /pacientes/{id}"| S2
    S3 -->|"GET /medicos/{id}, GET /horarios"| S1
    S3 -->|"PATCH /horarios/{id}/estado"| S1
    S3 -->|"POST /cobros"| S4
    S3 -.->|"Rollback PATCH /horarios/{id}/estado"| S1

    S3 -->|"Publica evento"| EX
    EX -->|"RK: recordatorios_queue"| Q1
    EX -->|"RK: laboratorio_queue"| Q2

    Q1 -->|"Consume"| S5
    Q2 -->|"Consume"| S6

    S5 -.->|"Rechazo / DLX"| D1
    S6 -.->|"Rechazo / DLX"| D2
```

## 3. Catálogo de Microservicios y Puertos

| Puerto | Nombre del Servicio | Base de Datos SQLite | Endpoints principales (`GET`, `POST`, `PATCH/DELETE`) | Rol en RabbitMQ |
| :--- | :--- | :--- | :--- | :--- |
| `8001` | Catálogo, Médicos y Agendas (`servicio_1_catalogo`) | `agenda.db` (o SQLite del servicio 1) | `GET /medicos`, `GET /horarios`, `POST /horarios`, `PATCH /horarios/{id}/estado` | N/A |
| `8002` | Pacientes (`servicio_2_usuarios`) | `pacientes.db` (o SQLite del servicio 2) | `GET /pacientes`, `GET /pacientes/{id}`, `POST /pacientes` | N/A |
| `8003` | Orquestador de Citas (`servicio_3_orquestador`) | `citas.db` | `GET /citas`, `POST /citas` | Productor |
| `8004` | Facturación y Cobros (`servicio_4_pagos`) | `pagos.db` (o SQLite del servicio 4) | `GET /cobros`, `POST /cobros` | N/A |
| `8005` | Worker de Recordatorios (`servicio_5_worker_a`) | `recordatorios.db` (o SQLite del servicio 5) | `GET /recordatorios`, `POST /recordatorios/probar-fallo` | Consumidor |
| `8006` | Worker de Laboratorio (`servicio_6_worker_b`) | `laboratorio.db` (o SQLite del servicio 6) | `GET /laboratorio/ordenes` | Consumidor |

## 4. Requisitos Previos e Instalación

1. **Versión de Python y entorno virtual (`venv`)**
   - Se utiliza **Python 3.14.4** y **Docker Desktop** para el broker de mensajería.
   - Se recomienda mantener el proyecto en una ruta local rápida (como `C:\Users\Rende\Documents\...`) y evitar carpetas sincronizadas con Google Drive para prevenir bloqueos de E/S en las bases de datos SQLite.

   Crear y activar el entorno virtual en Windows (PowerShell):
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
    ```

2. **Instalación de dependencias**
    Con el entorno virtual activado, instala los paquetes del proyecto:
    ```powershell
    pip install -r requirements.txt
    ```

3. **Levantar RabbitMQ con Docker**
    Descarga y ejecuta el contenedor de RabbitMQ con panel de administración web (`management`):
    ```powershell
    docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management
    ```

    Una vez iniciado, el broker AMQP queda disponible en `127.0.0.1:5672` y la consola web en `http://localhost:15672` (credenciales por defecto: `guest` / `guest`).

## 5. Instrucciones de Ejecución

Asegúrate de tener el contenedor de **RabbitMQ** activo (`docker ps`) y el entorno virtual (`venv`) activado desde la raíz del proyecto antes de iniciar los servicios.

### 1. Iniciar los 6 microservicios (`uvicorn`)

Puedes ejecutar cada microservicio en una terminal independiente (o usar la configuración multi-servicio en `.vscode/launch.json` desde VS Code):

```powershell
# Servicio 1 - Catálogo, Médicos y Agendas (Puerto 8001)
cd servicio_1_catalogo
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8001 --reload

# Servicio 2 - Pacientes (Puerto 8002)
cd servicio_2_usuarios
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8002 --reload

# Servicio 3 - Orquestador de Citas (Puerto 8003)
cd servicio_3_orquestador
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8003 --reload

# Servicio 4 - Facturación y Cobros (Puerto 8004)
cd servicio_4_pagos
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8004 --reload

# Servicio 5 - Worker de Recordatorios (Puerto 8005)
cd servicio_5_worker_a
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8005 --reload

# Servicio 6 - Worker de Laboratorio (Puerto 8006)
cd servicio_6_worker_b
..\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8006 --reload
```

## 6. Guía de Pruebas y Escenarios de Validación

Antes de ejecutar las pruebas, verifica un horario disponible en el Servicio 1 (`GET http://127.0.0.1:8001/horarios`) y reemplaza `horario_id` si el id de ejemplo ya está reservado. También puedes ejecutar la batería completa desde la raíz del proyecto con `pruebas/coleccion_prueba.json`.

### 1. Flujo Feliz (Happy Path)
Valida la creación de una cita (`POST /citas` -> `201 Created`), reserva del horario en `:8001`, aprobación de cobro en `:8004`, confirmación de la cita y publicación de eventos en RabbitMQ (`recordatorios_queue` y, si aplica, `laboratorio_queue`).

- **Petición:** `POST http://127.0.0.1:8003/citas`
- **Payload JSON:**
  ```json
  {
    "paciente_id": 1,
    "medico_id": 1,
    "horario_id": 1,
    "tipo_servicio": "CONSULTA",
    "metodo_pago": "TARJETA",
    "simular_rechazo_pago": false
  }
  ```

* **Verificación:**
* Respuesta HTTP `201` con `"estado": "CONFIRMADA"` y `"evento_publicado": true`.
* En `:8001`, el horario consultado en `GET /horarios` cambia a `"estado": "RESERVADO"`.
* En `:8005`, `GET http://127.0.0.1:8005/recordatorios` muestra el recordatorio procesado.

### 2. Transacción Compensatoria (Rollback ante fallo de pago)

Valida que si el cobro es rechazado en `:8004`, el Orquestador responde `402 Payment Required`, marca la cita como `CANCELADA_POR_PAGO` y ejecuta el *rollback* devolviendo el horario a `DISPONIBLE` en `:8001`.

* **Petición:** `POST http://127.0.0.1:8003/citas`
* **Payload JSON:**
```json
{
  "paciente_id": 1,
  "medico_id": 1,
  "horario_id": 2,
  "tipo_servicio": "CONSULTA",
  "metodo_pago": "TARJETA",
  "simular_rechazo_pago": true
}

```


* **Verificación:**
* Respuesta HTTP `402` indicando el rechazo del cobro y la ejecución del *rollback*.
* En `:8001`, `GET /horarios` confirma que el `horario_id` utilizado vuelve a estar en `"estado": "DISPONIBLE"`.



### 3. Desacoplamiento Asíncrono (consumidor apagado/encendido)

Demuestra que el Orquestador (`:8003`) confirma citas y publica en RabbitMQ aunque el consumidor (`:8005` o `:8006`) esté detenido, y que los mensajes quedan retenidos de forma durable hasta que el consumidor vuelve a encenderse.

1. Detén temporalmente el proceso del Worker de Recordatorios (`:8005`) o del Worker de Laboratorio (`:8006`).
2. Envía una cita válida (por ejemplo con `"tipo_servicio": "LABORATORIO"` y `"orden_laboratorio": "Quimica sanguinea"`):
```json
{
  "paciente_id": 1,
  "medico_id": 1,
  "horario_id": 3,
  "tipo_servicio": "LABORATORIO",
  "orden_laboratorio": "Quimica sanguinea",
  "metodo_pago": "TARJETA",
  "simular_rechazo_pago": false
}

```


3. Revisa `http://localhost:15672` (*Queues*): verás el mensaje en `Ready` esperando consumo mientras el Orquestador ya respondió `201`.
4. Vuelve a iniciar el worker (`:8005` o `:8006`) y consulta `GET http://127.0.0.1:8005/recordatorios` o `GET http://127.0.0.1:8006/laboratorio/ordenes` para verificar que el mensaje pendiente se procesó al reconectarse.

### 4. Manejo de Fallos y Dead Letter Queue (DLQ)

Valida que ante un error de procesamiento en un consumidor, el mensaje es rechazado/reenrutado mediante `x-dead-letter-exchange` hacia la cola muerta correspondiente (`recordatorios_dlq` o `laboratorio_dlq`) sin perderse.

* **Petición de prueba directa:** `POST http://127.0.0.1:8005/recordatorios/probar-fallo` (o publica un evento con `"forzar_fallo": true` en el flujo de cita).
* **Verificación:**
* En el panel de RabbitMQ (`http://localhost:15672` -> *Queues*), comprueba que el contador de mensajes en `recordatorios_dlq` (o `laboratorio_dlq`) incrementa y que puedes inspeccionar el mensaje encolado.



### Ejecución de la colección automatizada (`coleccion_prueba.json`)

Desde la raíz del proyecto con el entorno virtual activo:

```powershell
.\venv\Scripts\python.exe -c "import json, httpx; data = json.load(open('pruebas/coleccion_prueba.json', encoding='utf-8')); [print(r['name'], '->', httpx.request(r['method'], r['url'], json=r.get('body'), timeout=10.0).status_code) for r in data['requests']]"

```

## 7. Evidencias de Funcionamiento

Las siguientes capturas de pantalla se encuentran alojadas en la carpeta `docs/` del repositorio:

- **Swagger UI del Orquestador (`http://127.0.0.1:8003/docs`):**
  ![Swagger UI del Orquestador](docs/01_swagger_orquestador.png)

- **Panel de RabbitMQ (`http://localhost:15672`) con colas, DLX y mensaje en la `DLQ`:**
  ![Panel de RabbitMQ y mensaje en DLQ](docs/02_rabbitmq_dlq.png)

- **Ejecución de *rollback* exitoso ante cobro rechazado (`402`):**
  ![Rollback exitoso por cobro rechazado](docs/03_rollback_pago_rechazado.png)