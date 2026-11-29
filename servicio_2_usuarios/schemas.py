from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class PacienteBase(BaseModel):
    nombre_completo: str = Field(..., examples=["Luis Alberto Rios"])
    telefono: str = Field(..., examples=["4421234567"])
    correo: str = Field(..., examples=["luis.rios@correo.com"])
    expediente_resumen: Optional[str] = Field(
        default="Sin alergias reportadas",
        examples=["Tipo de sangre O+, alergia leve a penicilina"],
    )
    activo: bool = Field(default=True, examples=[True])


class PacienteCreate(PacienteBase):
    pass


class PacienteResponse(PacienteBase):
    id: int
    model_config = ConfigDict(from_attributes=True)