from contextlib import asynccontextmanager
from datetime import datetime
import json
import threading
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, Query
import pika
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
import models
from consumer import DLQ_NAME, QUEUE_NAME, RABBITMQ_HOST, RABBITMQ_PASS, RABBITMQ_PORT, RABBITMQ_USER, iniciar_consumidor
from database import engine, get_db

stop_event = threading.Event()
consumer_thread: Optional[threading.Thread] = None


class OrdenLaboratorioResponse(BaseModel):
    id: int
    cita_id: int
    paciente_nombre: str
    estudio: str
    estado_orden: str
    resultado_resumen: Optional[str] = None
    intentos: int
    creado_en: datetime
    model_config = ConfigDict(from_attributes=True)


class SimularFalloLabRequest(BaseModel):
    cita_id: int = 998
    paciente_nombre: str = "Paciente Prueba Lab DLQ"
    orden_laboratorio: str = "Biometria hematica"


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    stop_event.clear()
    thread = threading.Thread(target=iniciar_consumidor, args=(stop_event,), daemon=True)
    thread.start()
    yield
    stop_event.set()
    thread.join(timeout=3.0)


app = FastAPI(
    title="Servicio 6 - Worker Resultados de Laboratorio",
    description="Consume laboratorio_queue en segundo plano, reintenta ante fallos, envia a laboratorio_dlq y expone ordenes/logs.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/laboratorio/ordenes", response_model=list[OrdenLaboratorioResponse], tags=["Laboratorio"])
def listar_ordenes(
    estado_orden: Optional[str] = Query(default=None, description="Filtra por ORDEN_GENERADA o FALLIDO_DLQ"),
    db: Session = Depends(get_db),
):
    query = db.query(models.OrdenLaboratorio)
    if estado_orden:
        query = query.filter(models.OrdenLaboratorio.estado_orden == estado_orden.upper())
    return query.order_by(models.OrdenLaboratorio.id.desc()).all()


@app.post("/laboratorio/probar-fallo", tags=["Pruebas DLQ"])
def encolar_mensaje_fallido_lab(payload: SimularFalloLabRequest):
    try:
        credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
        conn = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST, port=RABBITMQ_PORT, credentials=credentials)
        )
        ch = conn.channel()
        ch.queue_declare(queue=DLQ_NAME, durable=True)
        ch.queue_declare(
            queue=QUEUE_NAME,
            durable=True,
            arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": DLQ_NAME},
        )
        msg = {
            "evento": "ORDEN_LABORATORIO_CREADA",
            "cita_id": payload.cita_id,
            "paciente_nombre": payload.paciente_nombre,
            "orden_laboratorio": payload.orden_laboratorio,
            "forzar_fallo": True,
        }
        ch.basic_publish(
            exchange="",
            routing_key=QUEUE_NAME,
            body=json.dumps(msg).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        conn.close()
        return {"detalle": f"Mensaje con forzar_fallo=True enviado a {QUEUE_NAME}. Revisa {DLQ_NAME} y GET /laboratorio/ordenes."}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"No se pudo publicar mensaje de prueba: {exc}")