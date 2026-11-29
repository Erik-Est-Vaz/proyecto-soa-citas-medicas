from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session
import models
import schemas
from database import SessionLocal, engine, get_db


def seed_data() -> None:
    db = SessionLocal()
    try:
        if db.query(models.Paciente).count() > 0:
            return

        pacientes = [
            models.Paciente(
                nombre_completo="Ana Maria Lopez",
                telefono="4425550101",
                correo="ana.lopez@ejemplo.com",
                expediente_resumen="Control general anual",
                activo=True,
            ),
            models.Paciente(
                nombre_completo="Jorge Eduardo Cruz",
                telefono="4425550102",
                correo="jorge.cruz@ejemplo.com",
                expediente_resumen="Perfil lipidico y glucosa en ayuno",
                activo=True,
            ),
            models.Paciente(
                nombre_completo="Elena Patricia Ruiz",
                telefono="4425550103",
                correo="elena.ruiz@ejemplo.com",
                expediente_resumen="Expediente suspendido por actualizacion",
                activo=False,
            ),
        ]
        db.add_all(pacientes)
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    seed_data()
    yield


app = FastAPI(
    title="Servicio 2 - Pacientes",
    description="Gestiona pacientes, datos de contacto y validacion de expediente basico.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/pacientes", response_model=schemas.PacienteResponse, status_code=status.HTTP_201_CREATED, tags=["Pacientes"])
def crear_paciente(payload: schemas.PacienteCreate, db: Session = Depends(get_db)):
    existente = db.query(models.Paciente).filter(models.Paciente.correo == payload.correo).first()
    if existente:
        raise HTTPException(status_code=409, detail="Ya existe un paciente registrado con ese correo")

    paciente = models.Paciente(**payload.model_dump())
    db.add(paciente)
    db.commit()
    db.refresh(paciente)
    return paciente


@app.get("/pacientes", response_model=list[schemas.PacienteResponse], tags=["Pacientes"])
def listar_pacientes(db: Session = Depends(get_db)):
    return db.query(models.Paciente).all()


@app.get("/pacientes/{paciente_id}", response_model=schemas.PacienteResponse, tags=["Pacientes"])
def obtener_paciente(paciente_id: int, db: Session = Depends(get_db)):
    paciente = db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    return paciente