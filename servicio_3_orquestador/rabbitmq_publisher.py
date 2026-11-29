import json
import os
from typing import Any, Dict
import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "127.0.0.1")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")

RECORDATORIOS_QUEUE = "recordatorios_queue"
RECORDATORIOS_DLQ = "recordatorios_dlq"

LABORATORIO_QUEUE = "laboratorio_queue"
LABORATORIO_DLQ = "laboratorio_dlq"


def _get_connection() -> pika.BlockingConnection:
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    params = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        connection_attempts=2,
        retry_delay=0.3,
        socket_timeout=3.0,
    )
    return pika.BlockingConnection(params)


def _asegurar_cola_con_dlq(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    queue_name: str,
    dlq_name: str,
) -> None:
    channel.queue_declare(queue=dlq_name, durable=True)
    channel.queue_declare(
        queue=queue_name,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": dlq_name,
        },
    )


def publicar_evento_cita_confirmada(payload: Dict[str, Any]) -> bool:
    try:
        connection = _get_connection()
        channel = connection.channel()

        _asegurar_cola_con_dlq(channel, RECORDATORIOS_QUEUE, RECORDATORIOS_DLQ)
        _asegurar_cola_con_dlq(channel, LABORATORIO_QUEUE, LABORATORIO_DLQ)

        recordatorio_msg = {
            "evento": "CITA_CONFIRMADA",
            "cita_id": payload["cita_id"],
            "paciente_id": payload["paciente_id"],
            "paciente_nombre": payload["paciente_nombre"],
            "paciente_correo": payload["paciente_correo"],
            "paciente_telefono": payload["paciente_telefono"],
            "medico_nombre": payload["medico_nombre"],
            "fecha_hora": payload["fecha_hora"],
            "tipo_servicio": payload["tipo_servicio"],
            "forzar_fallo": payload.get("forzar_fallo", False),
        }
        channel.basic_publish(
            exchange="",
            routing_key=RECORDATORIOS_QUEUE,
            body=json.dumps(recordatorio_msg).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),
        )

        if payload.get("tipo_servicio") == "LABORATORIO" or payload.get("orden_laboratorio"):
            lab_msg = {
                "evento": "ORDEN_LABORATORIO_CREADA",
                "cita_id": payload["cita_id"],
                "paciente_id": payload["paciente_id"],
                "paciente_nombre": payload["paciente_nombre"],
                "orden_laboratorio": payload.get("orden_laboratorio") or "Estudio clinico general",
                "fecha_hora": payload["fecha_hora"],
                "forzar_fallo": payload.get("forzar_fallo", False),
            }
            channel.basic_publish(
                exchange="",
                routing_key=LABORATORIO_QUEUE,
                body=json.dumps(lab_msg).encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2),
            )

        connection.close()
        return True
    except Exception as exc:
        print(f"[Orquestador] Error al publicar en RabbitMQ: {exc}")
        return False