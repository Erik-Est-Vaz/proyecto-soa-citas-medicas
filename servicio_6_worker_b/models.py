from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from database import Base


class OrdenLaboratorio(Base):
    __tablename__ = "ordenes_laboratorio"

    id = Column(Integer, primary_key=True, index=True)
    cita_id = Column(Integer, nullable=False, index=True)
    paciente_nombre = Column(String(150), nullable=False)
    estudio = Column(String(180), nullable=False)
    estado_orden = Column(String(30), nullable=False)  # ORDEN_GENERADA | FALLIDO_DLQ
    resultado_resumen = Column(String(300), nullable=True)
    intentos = Column(Integer, nullable=False, default=1)
    creado_en = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)