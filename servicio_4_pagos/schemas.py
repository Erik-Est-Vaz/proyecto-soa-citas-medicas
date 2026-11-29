from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class CobroRequest(BaseModel):
    cita_id: int = Field(..., examples=[101])
    paciente_id: int = Field(..., examples=[1])
    monto: int = Field(..., gt=0, examples=[450])
    metodo_pago: str = Field(default="TARJETA", examples=["TARJETA"])
    simular_rechazo: bool = Field(
        default=False,
        description="Si es True, fuerza el rechazo del cobro para probar rollback distribuido.",
        examples=[False],
    )


class CobroResponse(BaseModel):
    id: int
    cita_id: int
    paciente_id: int
    monto: int
    metodo_pago: str
    estado: str
    motivo: Optional[str] = None
    creado_en: datetime
    model_config = ConfigDict(from_attributes=True)


class EstadoCobroUpdate(BaseModel):
    estado: Literal["REEMBOLSADO"] = Field(..., examples=["REEMBOLSADO"])
    motivo: Optional[str] = Field(default="Reembolso por cancelacion o rollback", examples=["Rollback de cita"])