"""Entrada de empleados sin contraseña: link de la empresa y link personal (RF-02 a RF-04).

- El link de la empresa (`/pedido/<empresa>/<token_invitacion>`) sirve para registrarse.
- El link personal (`/acceso/<token_acceso>`) sirve para volver a entrar desde otro dispositivo.
En ambos casos el navegador queda recordado con una cookie.
"""

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from app.config import COOKIE_EMPLEADO, get_settings
from app.deps import DB
from app.errores import Conflicto, NoEncontrado
from app.models import Empleado, Empresa
from app.schemas import AccesoOut, InvitacionOut, RegistroIn
from app.servicios import nuevo_token

router = APIRouter(prefix="/api", tags=["acceso de empleados"])

LINK_INVALIDO = "El link no es válido o venció. Pedile uno nuevo a tu empresa o a Tasty."


def _empresa_por_invitacion(db, token: str) -> Empresa:
    empresa = db.scalar(select(Empresa).where(Empresa.token_invitacion == token))
    if empresa is None or not empresa.activa:
        raise NoEncontrado(LINK_INVALIDO)
    return empresa


def _recordar(response: Response, empleado: Empleado) -> AccesoOut:
    s = get_settings()
    response.set_cookie(
        COOKIE_EMPLEADO,
        empleado.token_acceso,
        max_age=s.cookie_empleado_dias * 24 * 3600,
        httponly=True,
        secure=s.es_produccion,
        samesite="lax",
    )
    return AccesoOut(
        empleado=empleado.nombre,
        empresa=empleado.empresa.nombre,
        token_acceso=empleado.token_acceso,
    )


@router.get("/invitacion/{token}", response_model=InvitacionOut)
def ver_invitacion(token: str, db: DB):
    return InvitacionOut(empresa=_empresa_por_invitacion(db, token).nombre)


@router.post("/invitacion/{token}", status_code=201, response_model=AccesoOut)
def registrarse(token: str, datos: RegistroIn, db: DB, response: Response):
    """El empleado escribe su nombre la primera vez y queda recordado en ese navegador."""
    empresa = _empresa_por_invitacion(db, token)
    nombre = " ".join(datos.nombre.split())
    repetido = db.scalar(
        select(Empleado.id).where(
            Empleado.empresa_id == empresa.id,
            Empleado.activo.is_(True),
            func.lower(Empleado.nombre) == nombre.lower(),
        )
    )
    if repetido is not None:
        raise Conflicto(
            f"Ya hay alguien registrado como '{nombre}' en {empresa.nombre}. "
            "Si sos vos, pedile tu link personal a tu administrador o a Tasty."
        )
    empleado = Empleado(empresa_id=empresa.id, nombre=nombre, token_acceso=nuevo_token())
    db.add(empleado)
    db.commit()
    return _recordar(response, empleado)


@router.post("/acceso/{token}", response_model=AccesoOut)
def entrar_con_link_personal(token: str, db: DB, response: Response):
    empleado = db.scalar(select(Empleado).where(Empleado.token_acceso == token))
    if empleado is None or not empleado.activo or not empleado.empresa.activa:
        raise NoEncontrado(LINK_INVALIDO)
    return _recordar(response, empleado)


@router.post("/mi/salir", status_code=204)
def salir(response: Response):
    """Olvida al empleado en este navegador."""
    response.delete_cookie(
        COOKIE_EMPLEADO, httponly=True, secure=get_settings().es_produccion, samesite="lax"
    )
