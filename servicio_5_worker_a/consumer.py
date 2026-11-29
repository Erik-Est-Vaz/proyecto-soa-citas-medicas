import json
import os
import threading
import time
import pika
from database import SessionLocal
from models import RecordatorioLog

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")

QUEUE_NAME = "recordatorios_queue"
DLQ_NAME = "recordatorios_dlq"
MAX_INTENTOS = 3


def _preparar_colas(channel: pika.adapters.blocking_connection.BlockingChannel) -> None:
    channel.queue_declare(queue=DLQ_NAME, durable=True)
    channel.queue_declare(
        queue=QUEUE_NAME,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": DLQ_NAME,
        },
    )


def _procesar_mensaje(data: dict) -> str:
    if data.get("forzar_fallo") is True:
        raise RuntimeError("Fallo simulado en canal externo de WhatsApp/Email")

    paciente = data.get("paciente_nombre", "Paciente")
    medico = data.get("medico_nombre", "Especialista")
    fecha_hora = data.get("fecha_hora", "Fecha por confirmar")
    return f"Recordatorio enviado a {paciente}: cita con {medico} el {fecha_hora}"


def _registrar_log(
    data: dict,
    estado: str,
    intentos: int,
    mensaje: str,
) -> None:
    db = SessionLocal()
    try:
        destino = data.get("paciente_correo") or data.get("paciente_telefono") or "sin_contacto"
        log = RecordatorioLog(
            cita_id=int(data.get("cita_id", 0)),
            paciente_nombre=str(data.get("paciente_nombre", "Desconocido")),
            destino=str(destino),
            canal="WHATSAPP_EMAIL",
            mensaje=mensaje[:300],
            estado=estado,
            intentos=intentos,
        )
        db.add(log)
        db.commit()
    finally:
        db.close()


def _callback(
    ch: pika.adapters.blocking_connection.BlockingChannel,
    method: pika.spec.Basic.Deliver,
    properties: pika.spec.BasicProperties,
    body: bytes,
) -> None:
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        data = {"cita_id": 0, "paciente_nombre": "JSON_INVALIDO", "forzar_fallo": True}

    ultimo_error = ""
    for intento in range(1, MAX_INTENTOS + 1):
        try:
            resumen = _procesar_mensaje(data)
            _registrar_log(data, estado="ENVIADO", intentos=intento, mensaje=resumen)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            print(f"[Recordatorios :8005] {resumen} (intento {intento})")
            return
        except Exception as exc:
            ultimo_error = str(exc)
            print(f"[Recordatorios :8005] Intento {intento}/{MAX_INTENTOS} fallo: {ultimo_error}")
            if intento < MAX_INTENTOS:
                time.sleep(0.5)

    # Se agotaron los reintentos -> guardar log y enviar a DLQ via basic_nack(requeue=False)
    _registrar_log(
        data,
        estado="FALLIDO_DLQ",
        intentos=MAX_INTENTOS,
        mensaje=f"Enviado a {DLQ_NAME}: {ultimo_error}",
    )
    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    print(f"[Recordatorios :8005] Mensaje enviado a {DLQ_NAME} tras {MAX_INTENTOS} intentos.")


def iniciar_consumidor(stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            params = pika.ConnectionParameters(
                host=RABBITMQ_HOST,
                port=RABBITMQ_PORT,
                credentials=credentials,
                heartbeat=30,
                connection_attempts=3,
                retry_delay=1.0,
            )
            connection = pika.BlockingConnection(params)
            channel = connection.channel()
            _preparar_colas(channel)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=_callback, auto_ack=False)

            while not stop_event.is_set() and connection.is_open:
                connection.process_data_events(time_limit=0.5)

            if connection.is_open:
                connection.close()
        except Exception as exc:
            if not stop_event.is_set():
                print(f"[Recordatorios :8005] Reintentando conexion a RabbitMQ ({exc})...")
                time.sleep(2.0)