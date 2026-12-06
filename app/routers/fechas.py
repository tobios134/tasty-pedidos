"""Días de entrega de cada empresa (uso de Tasty). El menú es común: ver routers/menu.py."""

from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.deps import DB, Ahora, solo_tasty
from app.models import Empresa, FechaEntrega
from app.schemas import EntregadosOut, FechaActualizar, FechaCrear, FechaOut
from app.servicios import (
    actualizar_fecha,
    crear_fecha,
    eliminar_fecha,
    entregar_fecha,
    obtener,
)

router = APIRouter(prefix="/api", tags=["fechas de entrega"], dependencies=[Depends(solo_tasty)])


@router.post("/empresas/{empresa_id}/fechas", status_code=201, response_model=FechaOut)
def abrir_fecha(empresa_id: int, datos: FechaCrear, db: DB, ahora: Ahora):
    """Marca que la empresa recibe entrega ese día. El cierre se calcula solo (RN-01)
    salvo que se indique `cierre_manual`."""
    empresa = obtener(db, Empresa, empresa_id, "La empresa")
    return crear_fecha(
        db,
        empresa,
        fecha=datos.fecha,
        hora_entrega=datos.hora_entrega,
        cierre_manual=datos.cierre_manual,
        ahora=ahora,
    )


@router.get("/empresas/{empresa_id}/fechas", response_model=list[FechaOut])
def listar_fechas(empresa_id: int, db: DB, desde: date | None = None, hasta: date | None = None):
    obtener(db, Empresa, empresa_id, "La empresa")
    consulta = select(FechaEntrega).where(FechaEntrega.empresa_id == empresa_id)
    if desde is not None:
        consulta = consulta.where(FechaEntrega.fecha >= desde)
    if hasta is not None:
        consulta = consulta.where(FechaEntrega.fecha <= hasta)
    return db.scalars(consulta.order_by(FechaEntrega.fecha)).all()


@router.get("/fechas/{fecha_id}", response_model=FechaOut)
def ver_fecha(fecha_id: int, db: DB):
    return obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")


@router.patch("/fechas/{fecha_id}", response_model=FechaOut)
def modificar_fecha(fecha_id: int, datos: FechaActualizar, db: DB):
    """Cambia el horario o el cierre (`cierre_manual: null` vuelve al automático)."""
    fe = obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")
    return actualizar_fecha(db, fe, datos.model_dump(exclude_unset=True))


@router.delete("/fechas/{fecha_id}", status_code=204)
def quitar_fecha(fecha_id: int, db: DB):
    """Quita la entrega de ese día. Solo si no tiene pedidos activos."""
    eliminar_fecha(db, obtener(db, FechaEntrega, fecha_id, "La fecha de entrega"))
    return Response(status_code=204)


@router.post("/fechas/{fecha_id}/entregar", response_model=EntregadosOut)
def entregar_todos(fecha_id: int, db: DB):
    """Marca como entregados todos los pedidos confirmados de la fecha (RF-15)."""
    fe = obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")
    return EntregadosOut(entregados=entregar_fecha(db, fe))
