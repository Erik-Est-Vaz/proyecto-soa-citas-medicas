from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from database import Base


class Cobro(Base):
    __tablename__ = "cobros"

    id = Column(Integer, primary_key=True, index=True)
    cita_id = Column(Integer, nullable=False, index=True)
    paciente_id = Column(Integer, nullable=False, index=True)
    monto = Column(Integer, nullable=False)
    metodo_pago = Column(String(30), nullable=False, default="TARJETA")
    estado = Column(String(20), nullable=False)  # APROBADO | RECHAZADO | REEMBOLSADO
    motivo = Column(String(200), nullable=True)
    creado_en = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)