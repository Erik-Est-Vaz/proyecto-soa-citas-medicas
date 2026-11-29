from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from database import Base


class RecordatorioLog(Base):
    __tablename__ = "recordatorios_logs"

    id = Column(Integer, primary_key=True, index=True)
    cita_id = Column(Integer, nullable=False, index=True)
    paciente_nombre = Column(String(150), nullable=False)
    destino = Column(String(150), nullable=False)  # correo o telefono
    canal = Column(String(30), nullable=False, default="WHATSAPP_EMAIL")
    mensaje = Column(String(300), nullable=False)
    estado = Column(String(20), nullable=False)  # ENVIADO | FALLIDO_DLQ
    intentos = Column(Integer, nullable=False, default=1)
    creado_en = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)