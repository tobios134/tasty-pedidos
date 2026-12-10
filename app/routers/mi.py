"""Lo que ve y hace el empleado: su semana y sus pedidos (requiere `X-Empleado-Token`)."""

from datetime import date

from fastapi import APIRouter, Response

from app.deps import DB, Ahora, EmpleadoActual
from app.errores import NoEncontrado
from app.models import Empleado, FechaEntrega
from app.schemas import DiaOut, FechaOut, MenuDiaOut, PedidoIn, PedidoOut, SemanaOut
from app.servicios import (
    AUTOR_EMPLEADO,
    cancelar_pedido,
    guardar_pedido,
    hoy_local,
    pedido_activo,
    semana,
)

router = APIRouter(prefix="/api/mi", tags=["empleado"])


def _fecha_de_mi_empresa(db, empleado: Empleado, fecha_id: int) -> FechaEntrega:
    fe = db.get(FechaEntrega, fecha_id)
    # Una fecha de otra empresa se trata como inexistente.
    if fe is None or fe.empresa_id != empleado.empresa_id:
        raise NoEncontrado(f"La fecha de entrega {fecha_id} no existe")
    return fe


@router.get("/semana", response_model=SemanaOut)
def mi_semana(empleado: EmpleadoActual, db: DB, ahora: Ahora, dia: date | None = None):
    """Lunes a viernes de la semana de `dia` (por defecto, hoy)."""
    dias = semana(db, empleado, dia or hoy_local(ahora), ahora)
    return SemanaOut(
        empleado=empleado.nombre,
        empresa=empleado.empresa.nombre,
        dias=[
            DiaOut(
                fecha=d.fecha,
                abierto=d.abierto,
                fecha_entrega=FechaOut.model_validate(d.fecha_entrega) if d.fecha_entrega else None,
                pedido=PedidoOut.de(d.pedido) if d.pedido else None,
                menu=MenuDiaOut.model_validate(d.menu) if d.menu else None,
                feriado=d.feriado,
            )
            for d in dias
        ],
    )


@router.put("/pedidos/{fecha_id}", response_model=PedidoOut)
def pedir(
    fecha_id: int,
    datos: PedidoIn,
    empleado: EmpleadoActual,
    db: DB,
    ahora: Ahora,
    response: Response,
):
    """Crea o cambia la vianda del día. Solo hasta el cierre."""
    fe = _fecha_de_mi_empresa(db, empleado, fecha_id)
    pedido, creado = guardar_pedido(
        db,
        empleado,
        fe,
        plato_id=datos.plato_id,
        guarnicion_id=datos.guarnicion_id,
        guarnicion_indicada="guarnicion_id" in datos.model_fields_set,
        comentario=datos.comentario,
        comentario_indicado="comentario" in datos.model_fields_set,
        ahora=ahora,
        autor=AUTOR_EMPLEADO,
    )
    response.status_code = 201 if creado else 200
    return PedidoOut.de(pedido)


@router.delete("/pedidos/{fecha_id}", response_model=PedidoOut)
def cancelar(fecha_id: int, empleado: EmpleadoActual, db: DB, ahora: Ahora):
    """Cancela la vianda del día. Solo hasta el cierre."""
    fe = _fecha_de_mi_empresa(db, empleado, fecha_id)
    pedido = pedido_activo(db, empleado.id, fe.id)
    if pedido is None:
        raise NoEncontrado("No tenés un pedido para ese día")
    return PedidoOut.de(cancelar_pedido(db, pedido, ahora, AUTOR_EMPLEADO))
