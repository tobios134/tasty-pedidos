"""Reglas de negocio: menú semanal, entregas, feriados y pedidos (ver docs/requerimientos.md)."""

import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import TypeVar
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cierre import a_utc_naive, calcular_cierre, es_dia_habil, esta_abierto
from app.config import get_settings
from app.errores import Conflicto, NoEncontrado, ReglaNegocio
from app.models import (
    Empleado,
    Empresa,
    Especial,
    EstadoPedido,
    FechaEntrega,
    Feriado,
    Guarnicion,
    MenuSemana,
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


def dia_txt(dia: date) -> str:
    """Fecha para mensajes al usuario: "7/12"."""
    return f"{dia.day}/{dia.month}"


def lunes_de(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def dias_de_semana(lunes: date) -> list[date]:
    return [lunes + timedelta(days=i) for i in range(5)]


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


def recalcular_cierres(db: Session, ahora: datetime) -> int:
    """Recalcula el cierre de las fechas futuras que siguen la regla (RN-01 / RN-09).

    Devuelve cuántas fechas cambiaron de cierre."""
    fer = feriados(db)
    fechas = db.scalars(
        select(FechaEntrega).where(
            FechaEntrega.fecha >= hoy_local(ahora), FechaEntrega.cierre_manual.is_(False)
        )
    )
    cambiadas = 0
    for fe in fechas:
        nuevo = cierre_por_regla(fe.fecha, fer)
        if fe.cierre_at != nuevo:
            fe.cierre_at = nuevo
            cambiadas += 1
    return cambiadas


def agregar_feriado(db: Session, fecha: date, descripcion: str | None, ahora: datetime) -> Feriado:
    if db.get(Feriado, fecha) is not None:
        raise Conflicto(f"El {dia_txt(fecha)} ya está cargado como feriado")
    if db.scalar(select(FechaEntrega.id).where(FechaEntrega.fecha == fecha)) is not None:
        raise Conflicto(
            f"Hay entregas abiertas el {dia_txt(fecha)}. "
            "Quitá esas entregas antes de marcarlo feriado."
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


# ---------------------------------------------------------------- catálogo


def aplicar_datos_plato(db: Session, plato: Plato, datos: dict) -> None:
    """Copia `datos` en un plato nuevo o existente, sin confirmar en la base.

    Un plato que no lleva guarnición nunca tiene una por defecto (RF-11d)."""
    lleva_guarnicion = datos.get("lleva_guarnicion", plato.lleva_guarnicion)
    if lleva_guarnicion is None:
        raise ReglaNegocio("Indicá si el plato lleva guarnición o no")
    if not lleva_guarnicion:
        datos = datos | {"guarnicion_default_id": None}
    elif datos.get("guarnicion_default_id") is not None:
        obtener(db, Guarnicion, datos["guarnicion_default_id"], "La guarnición")
    for campo, valor in datos.items():
        setattr(plato, campo, valor)


# ---------------------------------------------------------------- menú semanal


def _platos_para_menu(db: Session, ids: Iterable[int], ya_estaban: Iterable[Plato]) -> list[Plato]:
    """Los platos pedidos, sin repetir. Uno pausado solo se acepta si ya estaba: no se ofrece, pero
    no traba los demás cambios y vuelve al reactivarlo."""
    conservables = {p.id for p in ya_estaban}
    platos = []
    for id_ in dict.fromkeys(ids):
        plato = obtener(db, Plato, id_, "El plato")
        if not plato.activo and plato.id not in conservables:
            raise ReglaNegocio(f"El plato '{plato.nombre}' está pausado")
        platos.append(plato)
    return platos


def _semana_anterior(db: Session, lunes: date) -> MenuSemana | None:
    return db.scalar(
        select(MenuSemana).where(MenuSemana.lunes < lunes).order_by(MenuSemana.lunes.desc())
    )


def fijos_vigentes(db: Session, lunes: date) -> list[Plato]:
    """Fijos de la semana; si todavía no se armó, los de la última semana armada."""
    semana = db.get(MenuSemana, lunes) or _semana_anterior(db, lunes)
    return list(semana.fijos) if semana else []


def obtener_o_crear_semana(db: Session, lunes: date) -> MenuSemana:
    """Una semana nueva arranca con los fijos de la última semana armada."""
    semana = db.get(MenuSemana, lunes)
    if semana is None:
        anterior = _semana_anterior(db, lunes)
        semana = MenuSemana(lunes=lunes, fijos=list(anterior.fijos) if anterior else [])
        db.add(semana)
        db.commit()
    return semana


def especiales_de(db: Session, fecha: date) -> list[Plato]:
    return list(
        db.scalars(
            select(Plato).join(Especial).where(Especial.fecha == fecha).order_by(Plato.nombre)
        )
    )


def guarniciones_activas(db: Session) -> list[Guarnicion]:
    return list(
        db.scalars(
            select(Guarnicion).where(Guarnicion.activa.is_(True)).order_by(Guarnicion.nombre)
        )
    )


@dataclass
class MenuDia:
    especiales: list[Plato] = field(default_factory=list)
    fijos: list[Plato] = field(default_factory=list)
    guarniciones: list[Guarnicion] = field(default_factory=list)

    @property
    def plato_ids(self) -> set[int]:
        return {p.id for p in self.especiales} | {p.id for p in self.fijos}


def menu_del_dia(db: Session, fecha: date) -> MenuDia:
    """Lo que se puede pedir ese día: especiales del día + fijos de la semana (activos)."""
    especiales = [p for p in especiales_de(db, fecha) if p.activo]
    ids_especiales = {p.id for p in especiales}
    fijos = [
        p for p in fijos_vigentes(db, lunes_de(fecha)) if p.activo and p.id not in ids_especiales
    ]
    return MenuDia(especiales=especiales, fijos=fijos, guarniciones=guarniciones_activas(db))


def _platos_por_dia(db: Session, fechas: Iterable[date]) -> dict[date, set[int]]:
    return {fecha: menu_del_dia(db, fecha).plato_ids for fecha in fechas}


def _verificar_sin_pedidos_afectados(db: Session, antes: dict[date, set[int]]) -> None:
    """Un cambio de menú no puede sacar un plato que tiene pedidos activos ese día.

    `antes` es lo que se ofrecía antes del cambio. Los platos que ya no se ofrecían (pausados, o
    reactivados después de salir del menú) no cuentan: este cambio no los saca."""
    for fecha, ofrecidos in antes.items():
        quitados = ofrecidos - menu_del_dia(db, fecha).plato_ids
        afectado = db.scalar(
            select(Pedido)
            .join(Pedido.fecha_entrega)
            .where(
                FechaEntrega.fecha == fecha,
                Pedido.estado != EstadoPedido.CANCELADO,
                Pedido.plato_id.in_(quitados),
            )
        )
        if afectado is not None:
            nombre = afectado.plato.nombre
            db.rollback()
            raise Conflicto(
                f"Hay pedidos del {dia_txt(fecha)} con '{nombre}'. "
                "Cancelalos o cambialos antes de sacarlo del menú."
            )


def definir_fijos(db: Session, lunes: date, plato_ids: list[int]) -> MenuSemana:
    semana = obtener_o_crear_semana(db, lunes)
    antes = _platos_por_dia(db, dias_de_semana(lunes))
    semana.fijos = _platos_para_menu(db, plato_ids, semana.fijos)
    db.flush()
    _verificar_sin_pedidos_afectados(db, antes)
    db.commit()
    return semana


def definir_especiales(db: Session, fecha: date, plato_ids: list[int]) -> list[Plato]:
    if not es_dia_habil(fecha, feriados(db)):
        raise ReglaNegocio(f"El {dia_txt(fecha)} no es día hábil (fin de semana o feriado)")
    platos = _platos_para_menu(db, plato_ids, especiales_de(db, fecha))
    antes = _platos_por_dia(db, [fecha])
    db.execute(delete(Especial).where(Especial.fecha == fecha))
    db.add_all(Especial(fecha=fecha, plato_id=p.id) for p in platos)
    db.flush()
    _verificar_sin_pedidos_afectados(db, antes)
    db.commit()
    return especiales_de(db, fecha)


@dataclass
class EntregaDia:
    fecha_entrega: FechaEntrega
    pedidos: int


@dataclass
class DiaPanel:
    fecha: date
    feriado: str | None
    cierre: datetime
    especiales: list[Plato]
    entregas: list[EntregaDia]


def semana_panel(db: Session, lunes: date) -> tuple[MenuSemana, list[DiaPanel]]:
    """Todo lo que necesita la pantalla 'Menú de la semana' de Tasty."""
    semana = obtener_o_crear_semana(db, lunes)
    dias = dias_de_semana(lunes)
    fer = {f.fecha: f.descripcion or "Feriado" for f in db.scalars(select(Feriado))}
    conteo = dict(
        db.execute(
            select(Pedido.fecha_entrega_id, func.count())
            .where(Pedido.estado != EstadoPedido.CANCELADO)
            .group_by(Pedido.fecha_entrega_id)
        ).all()
    )
    entregas = db.scalars(
        select(FechaEntrega)
        .join(FechaEntrega.empresa)
        .where(FechaEntrega.fecha.between(dias[0], dias[-1]))
        .order_by(Empresa.nombre)
    ).all()
    resultado = [
        DiaPanel(
            fecha=d,
            feriado=fer.get(d),
            cierre=cierre_por_regla(d, fer.keys()),
            especiales=especiales_de(db, d),
            entregas=[EntregaDia(fe, conteo.get(fe.id, 0)) for fe in entregas if fe.fecha == d],
        )
        for d in dias
    ]
    return semana, resultado


# ---------------------------------------------------------------- entregas por empresa


def crear_fecha(
    db: Session,
    empresa: Empresa,
    *,
    fecha: date,
    hora_entrega,
    cierre_manual: datetime | None,
    ahora: datetime,
) -> FechaEntrega:
    """Marca que la empresa recibe entrega ese día. El menú es el común de la semana.

    Puede ser un día que ya pasó: Tasty completa así lo que se entregó (con el cierre vencido,
    solo Tasty carga pedidos)."""
    if not empresa.activa:
        raise ReglaNegocio(f"La empresa '{empresa.nombre}' está inactiva")
    fer = feriados(db)
    if not es_dia_habil(fecha, fer):
        raise ReglaNegocio(f"El {dia_txt(fecha)} no es día hábil (fin de semana o feriado)")
    existente = select(FechaEntrega.id).where(
        FechaEntrega.empresa_id == empresa.id, FechaEntrega.fecha == fecha
    )
    if db.scalar(existente) is not None:
        raise Conflicto(f"'{empresa.nombre}' ya tiene entrega el {dia_txt(fecha)}")

    fe = FechaEntrega(
        empresa_id=empresa.id,
        fecha=fecha,
        hora_entrega=hora_entrega or empresa.horario_entrega,
    )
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
    if "cierre_manual" in cambios:
        momento = cambios["cierre_manual"]
        if momento is None:
            fe.cierre_at, fe.cierre_manual = cierre_por_regla(fe.fecha, feriados(db)), False
        else:
            fe.cierre_at, fe.cierre_manual = cierre_manual_a_utc(momento), True
    db.commit()
    return fe


def eliminar_fecha(db: Session, fe: FechaEntrega) -> None:
    """Quita la entrega. Solo si no tiene pedidos activos (los cancelados se borran con ella)."""
    activos = db.scalar(
        select(func.count())
        .select_from(Pedido)
        .where(Pedido.fecha_entrega_id == fe.id, Pedido.estado != EstadoPedido.CANCELADO)
    )
    if activos:
        raise Conflicto(
            f"La entrega del {dia_txt(fe.fecha)} tiene {activos} pedido(s). "
            "Cancelalos antes de quitarla."
        )
    db.execute(delete(Pedido).where(Pedido.fecha_entrega_id == fe.id))
    db.delete(fe)
    db.commit()


# ---------------------------------------------------------------- pedidos


def pedido_activo(db: Session, empleado_id: int, fecha_entrega_id: int) -> Pedido | None:
    return db.scalar(
        select(Pedido).where(
            Pedido.empleado_id == empleado_id,
            Pedido.fecha_entrega_id == fecha_entrega_id,
            Pedido.estado != EstadoPedido.CANCELADO,
        )
    )


def _eleccion(
    db: Session,
    fe: FechaEntrega,
    actual: Pedido | None,
    plato_id: int,
    guarnicion_id: int | None,
    guarnicion_indicada: bool,
) -> tuple[int, int | None]:
    """Valida la elección contra el menú del día y resuelve la guarnición por defecto.

    El plato y la guarnición del pedido `actual` se pueden conservar aunque ya no se ofrezcan.
    Si el plato no lleva guarnición, la del pedido solo se conserva junto con ese mismo plato."""
    menu = menu_del_dia(db, fe.fecha)
    conserva_plato = actual is not None and plato_id == actual.plato_id
    if plato_id not in menu.plato_ids and not conserva_plato:
        raise ReglaNegocio("Ese plato no está en el menú de ese día")
    plato = db.get(Plato, plato_id)
    activas = {g.id for g in menu.guarniciones}

    if not guarnicion_indicada:
        default = plato.guarnicion_default_id
        return plato.id, default if default in activas else None
    conserva_guarnicion = actual is not None and guarnicion_id == actual.guarnicion_id
    if guarnicion_id is None:
        return plato.id, None
    if not plato.lleva_guarnicion and not (conserva_plato and conserva_guarnicion):
        raise ReglaNegocio("Ese plato no lleva guarnición")
    if guarnicion_id not in activas and not conserva_guarnicion:
        raise ReglaNegocio("Esa guarnición no está disponible")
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
    comentario: str | None = None,
    comentario_indicado: bool = False,
) -> tuple[Pedido, bool]:
    """Crea o modifica el pedido activo del empleado para esa fecha.

    Devuelve el pedido y si fue creado. Tasty puede hacerlo después del cierre (RF-14).
    """
    if fe.empresa_id != empleado.empresa_id:
        raise ReglaNegocio("El empleado no pertenece a la empresa de esa entrega")
    if not empleado.activo:
        raise ReglaNegocio(f"{empleado.nombre} está dado de baja")
    if autor == AUTOR_EMPLEADO and not esta_abierto(fe.cierre_at, ahora):
        raise ReglaNegocio(MENSAJE_CERRADO)

    pedido = pedido_activo(db, empleado.id, fe.id)
    plato_id, guarnicion_id = _eleccion(
        db, fe, pedido, plato_id, guarnicion_id, guarnicion_indicada
    )
    if pedido is not None and pedido.estado is EstadoPedido.ENTREGADO:
        raise Conflicto("Ese pedido ya fue entregado y no se puede modificar")
    creado = pedido is None
    if creado:
        pedido = Pedido(empleado_id=empleado.id, fecha_entrega_id=fe.id, creado_por=autor)
        db.add(pedido)
    pedido.plato_id = plato_id
    pedido.guarnicion_id = guarnicion_id
    if comentario_indicado:
        pedido.comentario = comentario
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


# ---------------------------------------------------------------- vista semanal del empleado


@dataclass
class DiaSemana:
    fecha: date
    fecha_entrega: FechaEntrega | None
    abierto: bool
    pedido: Pedido | None
    menu: MenuDia | None
    feriado: str | None = None  # descripción del feriado ("Feriado" si no tiene)


def semana(db: Session, empleado: Empleado, dia: date, ahora: datetime) -> list[DiaSemana]:
    """Lunes a viernes de la semana de `dia`, con el menú y lo que pidió el empleado."""
    dias = dias_de_semana(lunes_de(dia))
    fechas = {
        fe.fecha: fe
        for fe in db.scalars(
            select(FechaEntrega).where(
                FechaEntrega.empresa_id == empleado.empresa_id,
                FechaEntrega.fecha.between(dias[0], dias[-1]),
            )
        )
    }
    pedidos = {
        p.fecha_entrega_id: p
        for p in db.scalars(
            select(Pedido).where(
                Pedido.empleado_id == empleado.id,
                Pedido.fecha_entrega_id.in_([fe.id for fe in fechas.values()]),
                Pedido.estado != EstadoPedido.CANCELADO,
            )
        )
    }
    feriados = {
        f.fecha: f.descripcion or "Feriado"
        for f in db.scalars(select(Feriado).where(Feriado.fecha.between(dias[0], dias[-1])))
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
                menu=menu_del_dia(db, d) if fe else None,
                feriado=feriados.get(d),
            )
        )
    return resultado
