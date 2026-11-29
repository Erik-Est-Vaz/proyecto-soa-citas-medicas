from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class MedicoBase(BaseModel):
    nombre: str = Field(..., examples=["Dra. Valeria Mendoza"])
    especialidad: str = Field(..., examples=["Medicina Interna"])
    consultorio: str = Field(..., examples=["Consultorio 102"])
    tarifa_consulta: int = Field(..., gt=0, examples=[450])


class MedicoCreate(MedicoBase):
    pass


class MedicoResponse(MedicoBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class HorarioCreate(BaseModel):
    medico_id: int = Field(..., examples=[1])
    fecha_hora: str = Field(..., examples=["2026-12-01T11:00:00"])


class HorarioResponse(BaseModel):
    id: int
    medico_id: int
    fecha_hora: str
    estado: str
    cita_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


class CambioEstadoHorario(BaseModel):
    estado: Literal["DISPONIBLE", "RESERVADO"] = Field(..., examples=["RESERVADO"])
    cita_id: Optional[int] = Field(default=None, examples=[101])