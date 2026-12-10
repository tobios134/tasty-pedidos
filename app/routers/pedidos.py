"""Consulta y gestión de pedidos. Tasty puede actuar después del cierre.

El listado también lo usan los admins de empresa, limitado a su propia empresa (RF-16).
"""

from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.deps import DB, Ahora, UsuarioActual, solo_tasty, verificar_acceso_empresa
from app.models import Empleado, EstadoPedido, FechaEntrega, Pedido, Rol
from app.schemas import PedidoIn, PedidoOut
from app.servicios import (
    AUTOR_TASTY,
    cancelar_pedido,
    entregar_pedido,
    guardar_pedido,
    obtener,
)

router = APIRouter(prefix="/api", tags=["pedidos"])
SoloTasty = [Depends(solo_tasty)]


@router.get("/pedidos", response_model=list[PedidoOut])
def listar_pedidos(
    db: DB,
    usuario: UsuarioActual,
    fecha: date | None = None,
    empresa_id: int | None = None,
    estado: EstadoPedido | None = None,
):
    """Tasty ve todos; un admin de empresa ve solo los de su empresa."""
    if usuario.rol is Rol.ADMIN_EMPRESA:
        if empresa_id is not None:
            verificar_acceso_empresa(usuario, empresa_id)
        empresa_id = usuario.empresa_id

    consulta = select(Pedido).join(Pedido.fecha_entrega).join(Pedido.empleado)
    if fecha is not None:
        consulta = consulta.where(FechaEntrega.fecha == fecha)
    if empresa_id is not None:
        consulta = consulta.where(FechaEntrega.empresa_id == empresa_id)
    if estado is not None:
        consulta = consulta.where(Pedido.estado == estado)
    consulta = consulta.order_by(FechaEntrega.fecha, Empleado.nombre)
    return [PedidoOut.de(p) for p in db.scalars(consulta)]


@router.put(
    "/fechas/{fecha_id}/pedidos/{empleado_id}", response_model=PedidoOut, dependencies=SoloTasty
)
def cargar_pedido(
    fecha_id: int, empleado_id: int, datos: PedidoIn, db: DB, ahora: Ahora, response: Response
):
    """Crea o modifica el pedido de un empleado, aunque el día ya haya cerrado (RF-14)."""
    fe = obtener(db, FechaEntrega, fecha_id, "La fecha de entrega")
    empleado = obtener(db, Empleado, empleado_id, "El empleado")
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
        autor=AUTOR_TASTY,
    )
    response.status_code = 201 if creado else 200
    return PedidoOut.de(pedido)


@router.post("/pedidos/{pedido_id}/cancelar", response_model=PedidoOut, dependencies=SoloTasty)
def cancelar(pedido_id: int, db: DB, ahora: Ahora):
    pedido = obtener(db, Pedido, pedido_id, "El pedido")
    return PedidoOut.de(cancelar_pedido(db, pedido, ahora, AUTOR_TASTY))


@router.post("/pedidos/{pedido_id}/entregar", response_model=PedidoOut, dependencies=SoloTasty)
def entregar(pedido_id: int, db: DB):
    pedido = obtener(db, Pedido, pedido_id, "El pedido")
    return PedidoOut.de(entregar_pedido(db, pedido))
