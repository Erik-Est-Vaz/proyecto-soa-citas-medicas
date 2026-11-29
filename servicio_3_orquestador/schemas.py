from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class CitaCreate(BaseModel):
    paciente_id: int = Field(..., gt=0, examples=[1])
    medico_id: int = Field(..., gt=0, examples=[1])
    horario_id: int = Field(..., gt=0, examples=[1])
    tipo_servicio: Literal["CONSULTA", "LABORATORIO"] = Field(
        default="CONSULTA",
        examples=["CONSULTA"],
    )
    orden_laboratorio: Optional[str] = Field(
        default=None,
        description="Descripcion del estudio si el tipo_servicio es LABORATORIO.",
        examples=["Quimica sanguinea de 24 elementos"],
    )
    metodo_pago: str = Field(default="TARJETA", examples=["TARJETA"])
    simular_rechazo_pago: bool = Field(
        default=False,
        description="Simula rechazo del cobro en :8004 para probar el rollback distribuido.",
        examples=[False],
    )


class CitaResponse(BaseModel):
    id: int
    paciente_id: int
    medico_id: int
    horario_id: int
    tipo_servicio: str
    orden_laboratorio: Optional[str] = None
    monto_cobrado: int
    cobro_id: Optional[int] = None
    estado: str
    evento_publicado: bool = False
    creado_en: datetime
    model_config = ConfigDict(from_attributes=True)