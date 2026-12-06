"""Reglas de negocio de fechas de entrega, feriados y pedidos (ver docs/requerimientos.md)."""

import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TypeVar
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cierre import a_utc_naive, calcular_cierre, es_dia_habil, esta_abierto
from app.config import get_settings
from app.errores import Conflicto, NoEncontrado, ReglaNegocio
from app.models import (
    Empleado,
    Empresa,
    EstadoPedido,
    FechaEntrega,
    Feriado,
    Guarnicion,
    Pedido,
    Plato,
)

T = TypeVar("T")

AUTOR_EMPLEADO = "empleado"
AUTOR_TASTY = "tasty"
MENSAJE_CERRADO = (
    "Los pedidos para ese día ya cerraron. Para cambios, escribile a Tasty por WhatsApp."
)


# ---------------------------------------------------------------- utilidades


def nuevo_token() -> str:
    return secrets.token_urlsafe(24)


def obtener(db: Session, modelo: type[T], id_: object, nombre: str) -> T:
    obj = db.get(modelo, id_)
    if obj is None:
        raise NoEncontrado(f"{nombre} {id_} no existe")
    return obj


def confirmar(db: Session, mensaje_duplicado: str) -> None:
    """Hace commit y traduce una violación de unicidad en un Conflicto."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflicto(mensaje_duplicado) from exc


def hoy_local(ahora: datetime) -> date:
    """Fecha de hoy en la zona horaria del negocio. `ahora` es UTC sin zona."""
    return ahora.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).date()


# ---------------------------------------------------------------- cierre y feriados


def feriados(db: Session) -> set[date]:
    return set(db.scalars(select(Feriado.fecha)))


def cierre_por_regla(fecha: date, feriados_: Iterable[date]) -> datetime:
    s = get_settings()
    momento = calcular_cierre(
        fecha, set(feriados_), hora=s.cierre_hora, dias_antes=s.cierre_dias_antes, tz=s.timezone
    )
    return a_utc_naive(momento)


def cierre_manual_a_utc(momento: datetime) -> datetime:
    """Un cierre fijado a mano sin zona horaria se interpreta en hora de Argentina."""
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=ZoneInfo(get_settings().timezone))
    return a_utc_naive(momento)


def recalcular_cierres(db: Session, ahora: datetime) -> None:
    """Recalcula el cierre de las fechas futuras que siguen la regla (RN-01 / RN-09)."""
    fer = feriados(db)
    fechas = db.scalars(
        select(FechaEntrega).where(
            FechaEntrega.fecha >= hoy_local(ahora), FechaEntrega.cierre_manual.is_(False)
        )
    )
    for fe in fechas:
        fe.cierre_at = cierre_por_regla(fe.fecha, fer)


def agregar_feriado(db: Session, fecha: date, descripcion: str | None, ahora: datetime) -> Feriado:
    if db.get(Feriado, fecha) is not None:
        raise Conflicto(f"El {fecha} ya está cargado como feriado")
    if db.scalar(select(FechaEntrega.id).where(FechaEntrega.fecha == fecha)) is not None:
        raise Conflicto(
            f"Hay entregas abiertas el {fecha}. "
            "Eliminá o mové esas fechas antes de marcarlo feriado."
        )
    feriado = Feriado(fecha=fecha, descripcion=descripcion)
    db.add(feriado)
    db.flush()
    recalcular_cierres(db, ahora)
    db.commit()
    return feriado


def quitar_feriado(db: Session, fecha: date, ahora: datetime) -> None:
    feriado = obtener(db, Feriado, fecha, "El feriado")
    db.delete(feriado)
    db.flush()
    recalcular_cierres(db, ahora)
    db.commit()


# ---------------------------------------------------------------- fechas de entrega y menú


def _platos(db: Session, ids: Iterable[int]) -> list[Plato]:
    platos = []
    for id_ in dict.fromkeys(ids):
        plato = obtener(db, Plato, id_, "El plato")
        if not plato.activo:
            raise ReglaNegocio(f"El plato '{plato.nombre}' está inactivo")
        platos.append(plato)
    return platos


def _guarniciones(db: Session, ids: Iterable[int]) -> list[Guarnicion]:
    guarniciones = []
    for id_ in dict.fromkeys(ids):
        guarnicion = obtener(db, Guarnicion, id_, "La guarnición")
        if not guarnicion.activa:
            raise ReglaNegocio(f"La guarnición '{guarnicion.nombre}' está inactiva")
        guarniciones.append(guarnicion)
    return guarniciones


def _armar_menu(
    db: Session, fe: FechaEntrega, plato_ids: Iterable[int], guarnicion_ids: Iterable[int]
) -> None:
    platos = _platos(db, plato_ids)
    if not platos:
        raise ReglaNegocio("El menú necesita al menos un plato")
    guarniciones = _guarniciones(db, guarnicion_ids)
    # La guarnición por defecto de cada plato siempre se ofrece ese día.
    for plato in platos:
        default = plato.guarnicion_default
        if default is not None and default.activa and default not in guarniciones:
            guarniciones.append(default)
    fe.platos = platos
    fe.guarniciones = guarniciones


def crear_fecha(
    db: Session,
    empresa: Empresa,
    *,
    fecha: date,
    hora_entrega,
    plato_ids: list[int],
    guarnicion_ids: list[int],
    copiar_menu_de: int | None,
    cierre_manual: datetime | None,
    ahora: datetime,
) -> FechaEntrega:
    if not empresa.activa:
        raise ReglaNegocio(f"La empresa '{empresa.nombre}' está inactiva")
    fer = feriados(db)
    if not es_dia_habil(fecha, fer):
        raise ReglaNegocio(f"El {fecha} no es día hábil (fin de semana o feriado)")
    if fecha < hoy_local(ahora):
        raise ReglaNegocio(f"El {fecha} ya pasó")
    existente = select(FechaEntrega.id).where(
        FechaEntrega.empresa_id == empresa.id, FechaEntrega.fecha == fecha
    )
    if db.scalar(existente) is not None:
        raise Conflicto(f"Ya hay una fecha de entrega el {fecha} para '{empresa.nombre}'")

    if copiar_menu_de is not None:
        origen = obtener(db, FechaEntrega, copiar_menu_de, "La fecha de entrega")
        plato_ids = plato_ids or [p.id for p in origen.platos]
        guarnicion_ids = guarnicion_ids or [g.id for g in origen.guarniciones]

    fe = FechaEntrega(
        empresa_id=empresa.id,
        fecha=fecha,
        hora_entrega=hora_entrega or empresa.horario_entrega,
    )
    _armar_menu(db, fe, plato_ids, guarnicion_ids)
    if cierre_manual is not None:
        fe.cierre_at, fe.cierre_manual = cierre_manual_a_utc(cierre_manual), True
    else:
        fe.cierre_at, fe.cierre_manual = cierre_por_regla(fecha, fer), False
    db.add(fe)
    db.commit()
    return fe


def actualizar_fecha(db: Session, fe: FechaEntrega, cambios: dict) -> FechaEntrega:
    """Aplica solo los campos presentes en `cambios`. `cierre_manual=None` vuelve a la regla."""
    if "hora_entrega" in cambios:
        fe.hora_entrega = cambios["hora_entrega"]

    if "plato_ids" in cambios or "guarnicion_ids" in cambios:
        plato_ids = cambios.get("plato_ids")
        guarnicion_ids = cambios.get("guarnicion_ids")
        _armar_menu(
            db,
            fe,
            [p.id for p in fe.platos] if plato_ids is None else plato_ids,
            [g.id for g in fe.guarniciones] if guarnicion_ids is None else guarnicion_ids,
        )
        _verificar_pedidos_compatibles(db, fe)

    if "cierre_manual" in cambios:
        momento = cambios["cierre_manual"]
        if momento is None:
            fe.cierre_at, fe.cierre_manual = cierre_por_regla(fe.fecha, feriados(db)), False
        else:
            fe.cierre_at, fe.cierre_manual = cierre_manual_a_utc(momento), True

    db.commit()
    return fe


def _verificar_pedidos_compatibles(db: Session, fe: FechaEntrega) -> None:
    platos = {p.id for p in fe.platos}
    guarniciones = {g.id for g in fe.guarniciones}
    for pedido in _pedidos_activos_de_fecha(db, fe.id):
        if pedido.plato_id not in platos or (
            pedido.guarnicion_id is not None and pedido.guarnicion_id not in guarniciones
        ):
            db.rollback()
            raise Conflicto(
                "Hay pedidos que usan opciones que querés quitar del menú. "
                "Cancelalos o cambialos primero."
            )


# ---------------------------------------------------------------- pedidos


def _pedidos_activos_de_fecha(db: Session, fecha_entrega_id: int) -> list[Pedido]:
    return list(
        db.scalars(
            select(Pedido).where(
                Pedido.fecha_entrega_id == fecha_entrega_id,
                Pedido.estado != EstadoPedido.CANCELADO,
            )
        )
    )


def pedido_activo(db: Session, empleado_id: int, fecha_entrega_id: int) -> Pedido | None:
    return db.scalar(
        select(Pedido).where(
            Pedido.empleado_id == empleado_id,
            Pedido.fecha_entrega_id == fecha_entrega_id,
            Pedido.estado != EstadoPedido.CANCELADO,
        )
    )


def _eleccion(
    fe: FechaEntrega, plato_id: int, guarnicion_id: int | None, guarnicion_indicada: bool
) -> tuple[int, int | None]:
    """Valida la elección contra el menú del día y resuelve la guarnición por defecto."""
    plato = next((p for p in fe.platos if p.id == plato_id), None)
    if plato is None:
        raise ReglaNegocio("Ese plato no está en el menú de ese día")
    ofrecidas = {g.id for g in fe.guarniciones}

    if not guarnicion_indicada:
        default = plato.guarnicion_default_id
        return plato.id, default if default in ofrecidas else None
    if guarnicion_id is not None and guarnicion_id not in ofrecidas:
        raise ReglaNegocio("Esa guarnición no está en el menú de ese día")
    return plato.id, guarnicion_id


def guardar_pedido(
    db: Session,
    empleado: Empleado,
    fe: FechaEntrega,
    *,
    plato_id: int,
    guarnicion_id: int | None,
    guarnicion_indicada: bool,
    ahora: datetime,
    autor: str,
) -> tuple[Pedido, bool]:
    """Crea o modifica el pedido activo del empleado para esa fecha.

    Devuelve el pedido y si fue creado. Tasty puede hacerlo después del cierre (RF-14).
    """
    if fe.empresa_id != empleado.empresa_id:
        raise ReglaNegocio("El empleado no pertenece a la empresa de esa fecha de entrega")
    if not empleado.activo:
        raise ReglaNegocio(f"{empleado.nombre} está dado de baja")
    if autor == AUTOR_EMPLEADO and not esta_abierto(fe.cierre_at, ahora):
        raise ReglaNegocio(MENSAJE_CERRADO)

    plato_id, guarnicion_id = _eleccion(fe, plato_id, guarnicion_id, guarnicion_indicada)

    pedido = pedido_activo(db, empleado.id, fe.id)
    if pedido is not None and pedido.estado is EstadoPedido.ENTREGADO:
        raise Conflicto("Ese pedido ya fue entregado y no se puede modificar")
    creado = pedido is None
    if creado:
        pedido = Pedido(empleado_id=empleado.id, fecha_entrega_id=fe.id, creado_por=autor)
        db.add(pedido)
    pedido.plato_id = plato_id
    pedido.guarnicion_id = guarnicion_id
    db.commit()
    db.refresh(pedido)
    return pedido, creado


def cancelar_pedido(db: Session, pedido: Pedido, ahora: datetime, autor: str) -> Pedido:
    if pedido.estado is not EstadoPedido.CONFIRMADO:
        raise Conflicto(f"No se puede cancelar un pedido {pedido.estado.value}")
    if autor == AUTOR_EMPLEADO and not esta_abierto(pedido.fecha_entrega.cierre_at, ahora):
        raise ReglaNegocio(MENSAJE_CERRADO)
    pedido.estado = EstadoPedido.CANCELADO
    db.commit()
    return pedido


def entregar_pedido(db: Session, pedido: Pedido) -> Pedido:
    if pedido.estado is not EstadoPedido.CONFIRMADO:
        raise Conflicto(f"No se puede entregar un pedido {pedido.estado.value}")
    pedido.estado = EstadoPedido.ENTREGADO
    db.commit()
    return pedido


def entregar_fecha(db: Session, fe: FechaEntrega) -> int:
    """Marca como entregados todos los pedidos confirmados de la fecha. Devuelve cuántos."""
    resultado = db.execute(
        update(Pedido)
        .where(Pedido.fecha_entrega_id == fe.id, Pedido.estado == EstadoPedido.CONFIRMADO)
        .values(estado=EstadoPedido.ENTREGADO)
    )
    db.commit()
    return resultado.rowcount


# ---------------------------------------------------------------- vista semanal


@dataclass
class DiaSemana:
    fecha: date
    fecha_entrega: FechaEntrega | None
    abierto: bool
    pedido: Pedido | None


def semana(db: Session, empleado: Empleado, dia: date, ahora: datetime) -> list[DiaSemana]:
    """Lunes a viernes de la semana de `dia`, con lo que el empleado pidió cada día."""
    lunes = dia - timedelta(days=dia.weekday())
    dias = [lunes + timedelta(days=i) for i in range(5)]
    fechas = {
        fe.fecha: fe
        for fe in db.scalars(
            select(FechaEntrega).where(
                FechaEntrega.empresa_id == empleado.empresa_id,
                FechaEntrega.fecha.between(dias[0], dias[-1]),
            )
        )
    }
    ids = [fe.id for fe in fechas.values()]
    pedidos = {
        p.fecha_entrega_id: p
        for p in db.scalars(
            select(Pedido).where(
                Pedido.empleado_id == empleado.id,
                Pedido.fecha_entrega_id.in_(ids),
                Pedido.estado != EstadoPedido.CANCELADO,
            )
        )
    }
    resultado = []
    for d in dias:
        fe = fechas.get(d)
        resultado.append(
            DiaSemana(
                fecha=d,
                fecha_entrega=fe,
                abierto=fe is not None and esta_abierto(fe.cierre_at, ahora),
                pedido=pedidos.get(fe.id) if fe else None,
            )
        )
    return resultado
