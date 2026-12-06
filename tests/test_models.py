from datetime import date, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import (
    Empleado,
    Empresa,
    EstadoPedido,
    FechaEntrega,
    Guarnicion,
    Pedido,
    Plato,
    Rol,
    UsuarioInterno,
)


@pytest.fixture
def escenario(db):
    empresa = Empresa(nombre="ACME", token_invitacion="tok-empresa")
    db.add(empresa)
    db.flush()
    empleado = Empleado(empresa_id=empresa.id, nombre="Ana", token_acceso="tok-ana")
    plato = Plato(nombre="Milanesa napolitana")
    guarnicion = Guarnicion(nombre="Puré de calabaza")
    fecha = FechaEntrega(
        empresa_id=empresa.id, fecha=date(2026, 12, 16), cierre_at=datetime(2026, 12, 14, 20, 0)
    )
    fecha.platos.append(plato)
    fecha.guarniciones.append(guarnicion)
    db.add_all([empleado, plato, guarnicion, fecha])
    db.commit()
    return empleado, plato, guarnicion, fecha


def _pedido(escenario, estado=EstadoPedido.CONFIRMADO):
    empleado, plato, guarnicion, fecha = escenario
    return Pedido(
        empleado_id=empleado.id,
        fecha_entrega_id=fecha.id,
        plato_id=plato.id,
        guarnicion_id=guarnicion.id,
        estado=estado,
    )


def test_pedido_se_guarda_con_estado_por_defecto(db, escenario):
    db.add(_pedido(escenario))
    db.commit()
    pedido = db.query(Pedido).one()
    assert pedido.estado is EstadoPedido.CONFIRMADO
    assert pedido.creado_por == "empleado"
    assert pedido.plato.nombre == "Milanesa napolitana"


def test_no_se_permiten_dos_pedidos_activos_para_la_misma_fecha(db, escenario):
    db.add(_pedido(escenario))
    db.commit()
    db.add(_pedido(escenario))
    with pytest.raises(IntegrityError):
        db.commit()


def test_un_pedido_cancelado_no_bloquea_uno_nuevo(db, escenario):
    db.add(_pedido(escenario, EstadoPedido.CANCELADO))
    db.commit()
    db.add(_pedido(escenario))
    db.commit()
    assert db.query(Pedido).count() == 2


def test_un_empleado_no_puede_repetir_nombre_de_token(db, escenario):
    empleado = escenario[0]
    db.add(Empleado(empresa_id=empleado.empresa_id, nombre="Otra", token_acceso="tok-ana"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_fecha_unica_por_empresa(db, escenario):
    fecha = escenario[3]
    db.add(FechaEntrega(empresa_id=fecha.empresa_id, fecha=fecha.fecha, cierre_at=fecha.cierre_at))
    with pytest.raises(IntegrityError):
        db.commit()


def test_clave_foranea_inexistente_falla(db):
    db.add(Empleado(empresa_id=999, nombre="Fantasma", token_acceso="x"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_usuario_tasty_no_lleva_empresa(db, escenario):
    empresa_id = escenario[0].empresa_id
    db.add(UsuarioInterno(usuario="rocio", password_hash="h", rol=Rol.TASTY, empresa_id=empresa_id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_admin_de_empresa_requiere_empresa(db):
    db.add(UsuarioInterno(usuario="admin", password_hash="h", rol=Rol.ADMIN_EMPRESA))
    with pytest.raises(IntegrityError):
        db.commit()


def test_usuarios_validos(db, escenario):
    empresa_id = escenario[0].empresa_id
    db.add_all(
        [
            UsuarioInterno(usuario="rocio", password_hash="h", rol=Rol.TASTY),
            UsuarioInterno(
                usuario="admin", password_hash="h", rol=Rol.ADMIN_EMPRESA, empresa_id=empresa_id
            ),
        ]
    )
    db.commit()
    assert db.query(UsuarioInterno).count() == 2
