from contextlib import asynccontextmanager
from datetime import datetime
import json
import os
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


class RecordatorioLogResponse(BaseModel):
    id: int
    cita_id: int
    paciente_nombre: str
    destino: str
    canal: str
    mensaje: str
    estado: str
    intentos: int
    creado_en: datetime
    model_config = ConfigDict(from_attributes=True)


class SimularFalloRequest(BaseModel):
    cita_id: int = 999
    paciente_nombre: str = "Paciente Prueba DLQ"
    paciente_correo: str = "prueba@ejemplo.com"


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
    title="Servicio 5 - Worker Recordatorios (SMS/Email)",
    description="Consume recordatorios_queue en segundo plano, reintenta ante fallos, envia a recordatorios_dlq y expone logs.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/recordatorios", response_model=list[RecordatorioLogResponse], tags=["Logs"])
def listar_recordatorios(
    estado: Optional[str] = Query(default=None, description="Filtra por ENVIADO o FALLIDO_DLQ"),
    db: Session = Depends(get_db),
):
    query = db.query(models.RecordatorioLog)
    if estado:
        query = query.filter(models.RecordatorioLog.estado == estado.upper())
    return query.order_by(models.RecordatorioLog.id.desc()).all()


@app.post("/recordatorios/probar-fallo", tags=["Pruebas DLQ"])
def encolar_mensaje_fallido(payload: SimularFalloRequest):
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
            "evento": "CITA_CONFIRMADA",
            "cita_id": payload.cita_id,
            "paciente_nombre": payload.paciente_nombre,
            "paciente_correo": payload.paciente_correo,
            "forzar_fallo": True,
        }
        ch.basic_publish(
            exchange="",
            routing_key=QUEUE_NAME,
            body=json.dumps(msg).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        conn.close()
        return {"detalle": f"Mensaje con forzar_fallo=True enviado a {QUEUE_NAME}. Revisa {DLQ_NAME} y GET /recordatorios."}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"No se pudo publicar mensaje de prueba: {exc}")