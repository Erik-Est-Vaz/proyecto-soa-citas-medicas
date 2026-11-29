from contextlib import asynccontextmanager
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy.orm import Session
import models
import schemas
from database import SessionLocal, engine, get_db


def seed_data() -> None:
    db = SessionLocal()
    try:
        if db.query(models.Medico).count() > 0:
            return

        m1 = models.Medico(
            nombre="Dra. Valeria Mendoza",
            especialidad="Medicina Interna",
            consultorio="Consultorio 102",
            tarifa_consulta=450,
        )
        m2 = models.Medico(
            nombre="Dr. Carlos Herrera",
            especialidad="Cardiologia",
            consultorio="Consultorio 205",
            tarifa_consulta=700,
        )
        m3 = models.Medico(
            nombre="Dra. Sofia Navarro",
            especialidad="Laboratorio Clinico",
            consultorio="Toma de Muestra 1",
            tarifa_consulta=250,
        )
        db.add_all([m1, m2, m3])
        db.flush()

        horarios = [
            models.HorarioAgenda(medico_id=m1.id, fecha_hora="2026-12-01T09:00:00", estado="DISPONIBLE"),
            models.HorarioAgenda(medico_id=m1.id, fecha_hora="2026-12-01T10:00:00", estado="DISPONIBLE"),
            models.HorarioAgenda(medico_id=m2.id, fecha_hora="2026-12-01T10:00:00", estado="DISPONIBLE"),
            models.HorarioAgenda(medico_id=m3.id, fecha_hora="2026-12-01T08:30:00", estado="DISPONIBLE"),
        ]
        db.add_all(horarios)
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    seed_data()
    yield


app = FastAPI(
    title="Servicio 1 - Medicos y Agendas",
    description="Gestiona medicos, especialidades, disponibilidad y bloqueo/liberacion de horarios.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/medicos", response_model=schemas.MedicoResponse, status_code=status.HTTP_201_CREATED, tags=["Medicos"])
def crear_medico(payload: schemas.MedicoCreate, db: Session = Depends(get_db)):
    medico = models.Medico(**payload.model_dump())
    db.add(medico)
    db.commit()
    db.refresh(medico)
    return medico


@app.get("/medicos", response_model=list[schemas.MedicoResponse], tags=["Medicos"])
def listar_medicos(
    especialidad: Optional[str] = Query(default=None, description="Filtra por especialidad"),
    db: Session = Depends(get_db),
):
    query = db.query(models.Medico)
    if especialidad:
        query = query.filter(models.Medico.especialidad.ilike(f"%{especialidad}%"))
    return query.all()


@app.get("/medicos/{medico_id}", response_model=schemas.MedicoResponse, tags=["Medicos"])
def obtener_medico(medico_id: int, db: Session = Depends(get_db)):
    medico = db.query(models.Medico).filter(models.Medico.id == medico_id).first()
    if not medico:
        raise HTTPException(status_code=404, detail="Medico no encontrado")
    return medico


@app.post("/horarios", response_model=schemas.HorarioResponse, status_code=status.HTTP_201_CREATED, tags=["Agenda"])
def crear_horario(payload: schemas.HorarioCreate, db: Session = Depends(get_db)):
    medico = db.query(models.Medico).filter(models.Medico.id == payload.medico_id).first()
    if not medico:
        raise HTTPException(status_code=404, detail="Medico no encontrado")

    duplicado = (
        db.query(models.HorarioAgenda)
        .filter(
            models.HorarioAgenda.medico_id == payload.medico_id,
            models.HorarioAgenda.fecha_hora == payload.fecha_hora,
        )
        .first()
    )
    if duplicado:
        raise HTTPException(status_code=409, detail="Ya existe un bloque en ese horario para el medico")

    horario = models.HorarioAgenda(
        medico_id=payload.medico_id,
        fecha_hora=payload.fecha_hora,
        estado="DISPONIBLE",
    )
    db.add(horario)
    db.commit()
    db.refresh(horario)
    return horario


@app.get("/horarios", response_model=list[schemas.HorarioResponse], tags=["Agenda"])
def listar_horarios(
    medico_id: Optional[int] = Query(default=None),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(models.HorarioAgenda)
    if medico_id is not None:
        query = query.filter(models.HorarioAgenda.medico_id == medico_id)
    if estado:
        query = query.filter(models.HorarioAgenda.estado == estado.upper())
    return query.all()


@app.patch("/horarios/{horario_id}/estado", response_model=schemas.HorarioResponse, tags=["Agenda"])
def cambiar_estado_horario(
    horario_id: int,
    payload: schemas.CambioEstadoHorario,
    db: Session = Depends(get_db),
):
    horario = db.query(models.HorarioAgenda).filter(models.HorarioAgenda.id == horario_id).first()
    if not horario:
        raise HTTPException(status_code=404, detail="Horario no encontrado")

    if payload.estado == "RESERVADO":
        if horario.estado != "DISPONIBLE":
            raise HTTPException(status_code=409, detail="El horario no esta DISPONIBLE (posible empalme)")
        horario.estado = "RESERVADO"
        horario.cita_id = payload.cita_id
    else:
        horario.estado = "DISPONIBLE"
        horario.cita_id = None

    db.commit()
    db.refresh(horario)
    return horario