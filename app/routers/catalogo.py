"""Catálogo de platos y guarniciones, y feriados (uso de Tasty)."""

from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.deps import DB, Ahora, solo_tasty
from app.models import Feriado, Guarnicion, Plato
from app.schemas import (
    FeriadoIn,
    FeriadoOut,
    GuarnicionActualizar,
    GuarnicionCrear,
    GuarnicionOut,
    PlatoActualizar,
    PlatoCrear,
    PlatoOut,
)
from app.servicios import agregar_feriado, confirmar, obtener, quitar_feriado

router = APIRouter(prefix="/api", tags=["catálogo"], dependencies=[Depends(solo_tasty)])


def _validar_guarnicion_default(db, guarnicion_id: int | None) -> None:
    if guarnicion_id is not None:
        obtener(db, Guarnicion, guarnicion_id, "La guarnición")


# ---------------------------------------------------------------- platos


@router.post("/platos", status_code=201, response_model=PlatoOut)
def crear_plato(datos: PlatoCrear, db: DB):
    _validar_guarnicion_default(db, datos.guarnicion_default_id)
    plato = Plato(**datos.model_dump())
    db.add(plato)
    confirmar(db, "Ya existe un plato con ese nombre")
    return plato


@router.get("/platos", response_model=list[PlatoOut])
def listar_platos(db: DB, solo_activos: bool = False):
    consulta = select(Plato)
    if solo_activos:
        consulta = consulta.where(Plato.activo.is_(True))
    return db.scalars(consulta.order_by(Plato.nombre)).all()


@router.patch("/platos/{plato_id}", response_model=PlatoOut)
def actualizar_plato(plato_id: int, datos: PlatoActualizar, db: DB):
    plato = obtener(db, Plato, plato_id, "El plato")
    cambios = datos.model_dump(exclude_unset=True)
    _validar_guarnicion_default(db, cambios.get("guarnicion_default_id"))
    for campo, valor in cambios.items():
        setattr(plato, campo, valor)
    confirmar(db, "Ya existe un plato con ese nombre")
    return plato


# ---------------------------------------------------------------- guarniciones


@router.post("/guarniciones", status_code=201, response_model=GuarnicionOut)
def crear_guarnicion(datos: GuarnicionCrear, db: DB):
    guarnicion = Guarnicion(**datos.model_dump())
    db.add(guarnicion)
    confirmar(db, "Ya existe una guarnición con ese nombre")
    return guarnicion


@router.get("/guarniciones", response_model=list[GuarnicionOut])
def listar_guarniciones(db: DB, solo_activas: bool = False):
    consulta = select(Guarnicion)
    if solo_activas:
        consulta = consulta.where(Guarnicion.activa.is_(True))
    return db.scalars(consulta.order_by(Guarnicion.nombre)).all()


@router.patch("/guarniciones/{guarnicion_id}", response_model=GuarnicionOut)
def actualizar_guarnicion(guarnicion_id: int, datos: GuarnicionActualizar, db: DB):
    guarnicion = obtener(db, Guarnicion, guarnicion_id, "La guarnición")
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(guarnicion, campo, valor)
    confirmar(db, "Ya existe una guarnición con ese nombre")
    return guarnicion


# ---------------------------------------------------------------- feriados


@router.post("/feriados", status_code=201, response_model=FeriadoOut)
def crear_feriado(datos: FeriadoIn, db: DB, ahora: Ahora):
    """Al cargar un feriado se recalculan los cierres de las fechas futuras (RN-09)."""
    return agregar_feriado(db, datos.fecha, datos.descripcion, ahora)


@router.get("/feriados", response_model=list[FeriadoOut])
def listar_feriados(db: DB, anio: int | None = None):
    consulta = select(Feriado)
    if anio is not None:
        consulta = consulta.where(Feriado.fecha.between(date(anio, 1, 1), date(anio, 12, 31)))
    return db.scalars(consulta.order_by(Feriado.fecha)).all()


@router.delete("/feriados/{fecha}", status_code=204)
def borrar_feriado(fecha: date, db: DB, ahora: Ahora):
    quitar_feriado(db, fecha, ahora)
    return Response(status_code=204)
