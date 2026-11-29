from sqlalchemy import Boolean, Column, Integer, String
from database import Base


class Paciente(Base):
    __tablename__ = "pacientes"

    id = Column(Integer, primary_key=True, index=True)
    nombre_completo = Column(String(150), nullable=False)
    telefono = Column(String(25), nullable=False)
    correo = Column(String(120), unique=True, nullable=False, index=True)
    expediente_resumen = Column(String(300), nullable=True)
    activo = Column(Boolean, nullable=False, default=True)