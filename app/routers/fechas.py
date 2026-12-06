"""Fechas de entrega por empresa y su menú (uso de Tasty)."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import DB, Ahora, solo_tasty
from app.models import Empresa, FechaEntrega
from app.schemas import EntregadosOut, FechaActualizar, FechaCrear, FechaOut
from app.servicios import actualizar_fecha, crear_fecha, entregar_fecha, obtener

router = APIRouter(prefix="/api", tags=["fechas de entrega"], dependencies=[Depends(solo_tasty)])


@router.post("/empresas/{empresa_id}/fechas", status_code=201, response_model=FechaOut)
def abrir_fecha(empresa_id: int, datos: FechaCrear, db: DB, ahora: Ahora):
    """Abre una fecha de entrega con su menú. El cierre se calcula solo (RN-01)
    salvo que se indique `cierre_manual`. Las guarniciones por defecto de los platos
    elegidos se suman al menú automáticamente."""
    empresa = obtener(db, Empresa, empresa_id, "La empresa")
    return crear_fecha(
        db,
        empresa,
        fecha=datos.fecha,
        hora_entrega=datos.hora_entrega,
        plato_ids=datos.plato_ids,
        guarnicion_ids=datos.guarnicion_ids,
        copiar_menu_de=datos.copiar_menu_de,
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
    """Cambia horario, menú o cierre. No permite quitar del menú opciones ya pedidas."""
    fe = obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")
    return actualizar_fecha(db, fe, datos.model_dump(exclude_unset=True))


@router.post("/fechas/{fecha_id}/entregar", response_model=EntregadosOut)
def entregar_todos(fecha_id: int, db: DB):
    """Marca como entregados todos los pedidos confirmados de la fecha (RF-15)."""
    fe = obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")
    return EntregadosOut(entregados=entregar_fecha(db, fe))
