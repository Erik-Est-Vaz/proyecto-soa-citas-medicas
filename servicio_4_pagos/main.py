from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session
import models
import schemas
from database import engine, get_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Servicio 4 - Facturacion y Cobro",
    description="Procesa cobros de consultas y estudios, simula rechazos y registra reembolsos.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/cobros", response_model=schemas.CobroResponse, status_code=status.HTTP_201_CREATED, tags=["Cobros"])
def procesar_cobro(payload: schemas.CobroRequest, db: Session = Depends(get_db)):
    # Regla simple de simulacion: si simular_rechazo=True o el monto supera 5000 en tarjeta, se rechaza.
    rechazado = payload.simular_rechazo or (
        payload.metodo_pago.upper() == "TARJETA" and payload.monto > 5000
    )

    estado_final = "RECHAZADO" if rechazado else "APROBADO"
    motivo_final = (
        "Cobro rechazado por emisor o simulacion de fallo"
        if rechazado
        else "Pago autorizado correctamente"
    )

    cobro = models.Cobro(
        cita_id=payload.cita_id,
        paciente_id=payload.paciente_id,
        monto=payload.monto,
        metodo_pago=payload.metodo_pago.upper(),
        estado=estado_final,
        motivo=motivo_final,
    )
    db.add(cobro)
    db.commit()
    db.refresh(cobro)

    if rechazado:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "mensaje": motivo_final,
                "cobro_id": cobro.id,
                "estado": cobro.estado,
            },
        )

    return cobro


@app.get("/cobros", response_model=list[schemas.CobroResponse], tags=["Cobros"])
def listar_cobros(db: Session = Depends(get_db)):
    return db.query(models.Cobro).all()


@app.get("/cobros/{cobro_id}", response_model=schemas.CobroResponse, tags=["Cobros"])
def obtener_cobro(cobro_id: int, db: Session = Depends(get_db)):
    cobro = db.query(models.Cobro).filter(models.Cobro.id == cobro_id).first()
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado")
    return cobro


@app.patch("/cobros/{cobro_id}/estado", response_model=schemas.CobroResponse, tags=["Cobros"])
def actualizar_estado_cobro(
    cobro_id: int,
    payload: schemas.EstadoCobroUpdate,
    db: Session = Depends(get_db),
):
    cobro = db.query(models.Cobro).filter(models.Cobro.id == cobro_id).first()
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado")

    cobro.estado = payload.estado
    if payload.motivo:
        cobro.motivo = payload.motivo
    db.commit()
    db.refresh(cobro)
    return cobro