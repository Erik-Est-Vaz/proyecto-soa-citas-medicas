from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from database import Base


class Medico(Base):
    __tablename__ = "medicos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(120), nullable=False)
    especialidad = Column(String(100), nullable=False)
    consultorio = Column(String(50), nullable=False)
    tarifa_consulta = Column(Integer, nullable=False)

    horarios = relationship("HorarioAgenda", back_populates="medico", cascade="all, delete-orphan")


class HorarioAgenda(Base):
    __tablename__ = "horarios_agenda"

    id = Column(Integer, primary_key=True, index=True)
    medico_id = Column(Integer, ForeignKey("medicos.id"), nullable=False, index=True)
    fecha_hora = Column(String(40), nullable=False)  # Ej: "2026-12-01T10:00:00"
    estado = Column(String(20), nullable=False, default="DISPONIBLE")  # DISPONIBLE | RESERVADO
    cita_id = Column(Integer, nullable=True)

    medico = relationship("Medico", back_populates="horarios")