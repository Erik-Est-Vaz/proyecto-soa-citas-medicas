from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, status
import httpx
from sqlalchemy import Column, DateTime, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker
import schemas
from rabbitmq_publisher import publicar_evento_cita_confirmada

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = f"sqlite:///{BASE_DIR / 'citas.db'}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Cita(Base):
    __tablename__ = "citas"

    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, nullable=False, index=True)
    medico_id = Column(Integer, nullable=False, index=True)
    horario_id = Column(Integer, nullable=False, index=True)
    tipo_servicio = Column(String(40), nullable=False, default="CONSULTA")
    orden_laboratorio = Column(String(120), nullable=True)
    monto_cobrado = Column(Integer, nullable=False)
    cobro_id = Column(Integer, nullable=True)
    estado = Column(String(30), nullable=False, default="PENDIENTE_COBRO")
    creado_en = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


URL_AGENDA = "http://127.0.0.1:8001"
URL_PACIENTES = "http://127.0.0.1:8002"
URL_PAGOS = "http://127.0.0.1:8004"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Servicio 3 - Orquestador de Citas",
    description="Coordina validacion de paciente y agenda, cobro, rollback distribuido y publicacion a RabbitMQ.",
    version="1.0.0",
    lifespan=lifespan,
)


def _liberar_horario(client: httpx.Client, horario_id: int) -> None:
    try:
        client.patch(
            f"{URL_AGENDA}/horarios/{horario_id}/estado",
            json={"estado": "DISPONIBLE", "cita_id": None},
        )
    except Exception as exc:
        print(f"[Rollback] No se pudo liberar horario {horario_id}: {exc}")


@app.post(
    "/citas",
    response_model=schemas.CitaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear cita y orquestar cobro/mensajeria",
    description="Valida paciente y disponibilidad, reserva horario, cobra en :8004 (con rollback si falla) y publica en RabbitMQ.",
    tags=["Citas"],
)
def crear_cita(payload: schemas.CitaCreate, db: Session = Depends(get_db)):
    with httpx.Client(timeout=3.0) as client:
        try:
            resp_pac = client.get(f"{URL_PACIENTES}/pacientes/{payload.paciente_id}")
        except httpx.RequestError as exc:
            raise HTTPException(status_code=503, detail=f"Servicio de Pacientes no disponible: {exc}")

        if resp_pac.status_code == 404:
            raise HTTPException(status_code=404, detail="Paciente no encontrado en :8002")
        if resp_pac.status_code != 200:
            raise HTTPException(status_code=502, detail="Error al consultar Servicio de Pacientes")

        paciente = resp_pac.json()
        if not paciente.get("activo", False):
            raise HTTPException(status_code=400, detail="El paciente no se encuentra activo")

        try:
            resp_med = client.get(f"{URL_AGENDA}/medicos/{payload.medico_id}")
            resp_hor = client.get(f"{URL_AGENDA}/horarios", params={"medico_id": payload.medico_id})
        except httpx.RequestError as exc:
            raise HTTPException(status_code=503, detail=f"Servicio de Medicos/Agendas no disponible: {exc}")

        if resp_med.status_code != 200:
            raise HTTPException(status_code=404, detail="Medico no encontrado en :8001")
        if resp_hor.status_code != 200:
            raise HTTPException(status_code=502, detail="Error al consultar horarios en :8001")

        medico = resp_med.json()
        horarios = resp_hor.json()
        horario = next((h for h in horarios if h["id"] == payload.horario_id), None)

        if not horario:
            raise HTTPException(status_code=404, detail="El horario indicado no pertenece al medico")
        if horario["estado"] != "DISPONIBLE":
            raise HTTPException(status_code=409, detail="Horario no disponible (cita empalmada o ya reservada)")

        orden_lab = payload.orden_laboratorio
        if payload.tipo_servicio == "LABORATORIO" and not orden_lab:
            orden_lab = f"Orden de laboratorio - {medico['especialidad']}"

        monto = int(medico["tarifa_consulta"])
        if payload.tipo_servicio == "LABORATORIO" and payload.orden_laboratorio:
            monto += 150

        cita = Cita(
            paciente_id=payload.paciente_id,
            medico_id=payload.medico_id,
            horario_id=payload.horario_id,
            tipo_servicio=payload.tipo_servicio,
            orden_laboratorio=orden_lab,
            monto_cobrado=monto,
            estado="PENDIENTE_COBRO",
        )
        db.add(cita)
        db.commit()
        db.refresh(cita)

        try:
            resp_res = client.patch(
                f"{URL_AGENDA}/horarios/{payload.horario_id}/estado",
                json={"estado": "RESERVADO", "cita_id": cita.id},
            )
        except httpx.RequestError as exc:
            cita.estado = "FALLIDA"
            db.commit()
            raise HTTPException(status_code=503, detail=f"Error al reservar horario: {exc}")

        if resp_res.status_code != 200:
            cita.estado = "FALLIDA"
            db.commit()
            raise HTTPException(status_code=409, detail="No se pudo reservar el horario en :8001")

        try:
            resp_cobro = client.post(
                f"{URL_PAGOS}/cobros",
                json={
                    "cita_id": cita.id,
                    "paciente_id": payload.paciente_id,
                    "monto": monto,
                    "metodo_pago": payload.metodo_pago,
                    "simular_rechazo": payload.simular_rechazo_pago,
                },
            )
        except httpx.RequestError as exc:
            _liberar_horario(client, payload.horario_id)
            cita.estado = "CANCELADA_POR_PAGO"
            db.commit()
            raise HTTPException(status_code=503, detail=f"Servicio de Pagos no disponible; rollback ejecutado: {exc}")

        if resp_cobro.status_code != 201:
            _liberar_horario(client, payload.horario_id)
            cita.estado = "CANCELADA_POR_PAGO"
            db.commit()
            detalle_pago = resp_cobro.json() if resp_cobro.content else {"mensaje": "Pago rechazado"}
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "mensaje": "Cobro rechazado. Se ejecuto rollback y el horario quedo DISPONIBLE nuevamente.",
                    "cita_id": cita.id,
                    "estado_cita": cita.estado,
                    "detalle_pago": detalle_pago,
                },
            )

        cobro_data = resp_cobro.json()
        cita.cobro_id = cobro_data["id"]
        cita.estado = "CONFIRMADA"
        db.commit()
        db.refresh(cita)

        publicado = publicar_evento_cita_confirmada(
            {
                "cita_id": cita.id,
                "paciente_id": paciente["id"],
                "paciente_nombre": paciente["nombre_completo"],
                "paciente_correo": paciente["correo"],
                "paciente_telefono": paciente["telefono"],
                "medico_nombre": medico["nombre"],
                "fecha_hora": horario["fecha_hora"],
                "tipo_servicio": cita.tipo_servicio,
                "orden_laboratorio": cita.orden_laboratorio,
            }
        )

        return schemas.CitaResponse(
            id=cita.id,
            paciente_id=cita.paciente_id,
            medico_id=cita.medico_id,
            horario_id=cita.horario_id,
            tipo_servicio=cita.tipo_servicio,
            orden_laboratorio=cita.orden_laboratorio,
            monto_cobrado=cita.monto_cobrado,
            cobro_id=cita.cobro_id,
            estado=cita.estado,
            evento_publicado=publicado,
            creado_en=cita.creado_en,
        )


@app.get("/citas", response_model=list[schemas.CitaResponse], tags=["Citas"])
def listar_citas(db: Session = Depends(get_db)):
    citas = db.query(Cita).all()
    return [
        schemas.CitaResponse(
            id=c.id,
            paciente_id=c.paciente_id,
            medico_id=c.medico_id,
            horario_id=c.horario_id,
            tipo_servicio=c.tipo_servicio,
            orden_laboratorio=c.orden_laboratorio,
            monto_cobrado=c.monto_cobrado,
            cobro_id=c.cobro_id,
            estado=c.estado,
            evento_publicado=c.estado == "CONFIRMADA",
            creado_en=c.creado_en,
        )
        for c in citas
    ]