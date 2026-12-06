from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Empleado, Rol, UsuarioInterno
from app.seguridad import leer_token

DB = Annotated[Session, Depends(get_db)]


def get_ahora() -> datetime:
    """Momento actual en UTC sin zona. Los tests lo reemplazan para fijar el reloj."""
    return datetime.now(UTC).replace(tzinfo=None)


Ahora = Annotated[datetime, Depends(get_ahora)]


# ---------------------------------------------------------------- usuarios internos

_bearer = HTTPBearer(auto_error=False, description="Token obtenido en /api/auth/login")


def usuario_actual(
    db: DB, credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> UsuarioInterno:
    no_autenticado = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Iniciá sesión para continuar",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credenciales is None:
        raise no_autenticado
    usuario_id = leer_token(credenciales.credentials)
    usuario = db.get(UsuarioInterno, usuario_id) if usuario_id is not None else None
    if usuario is None or not usuario.activo:
        raise no_autenticado
    if usuario.rol is Rol.ADMIN_EMPRESA and not usuario.empresa.activa:
        raise no_autenticado
    return usuario


UsuarioActual = Annotated[UsuarioInterno, Depends(usuario_actual)]


def solo_tasty(usuario: UsuarioActual) -> UsuarioInterno:
    if usuario.rol is not Rol.TASTY:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo el equipo de Tasty puede hacer esto")
    return usuario


SoloTasty = Annotated[UsuarioInterno, Depends(solo_tasty)]


def verificar_acceso_empresa(usuario: UsuarioInterno, empresa_id: int) -> None:
    """Tasty accede a todo; un admin de empresa, solo a la suya (RN-07)."""
    if usuario.rol is not Rol.TASTY and usuario.empresa_id != empresa_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No tenés acceso a esa empresa")


# ---------------------------------------------------------------- empleados


def empleado_actual(
    db: DB,
    x_empleado_token: Annotated[str | None, Header()] = None,
    tasty_empleado: Annotated[str | None, Cookie()] = None,  # ver COOKIE_EMPLEADO
) -> Empleado:
    """Identifica al empleado por su token personal: cookie del navegador o header."""
    token = x_empleado_token or tasty_empleado
    no_autorizado = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "No te reconocemos. Entrá con el link de tu empresa o pedile tu link a tu administrador.",
    )
    if not token:
        raise no_autorizado
    empleado = db.scalar(select(Empleado).where(Empleado.token_acceso == token))
    if empleado is None or not empleado.activo or not empleado.empresa.activa:
        raise no_autorizado
    return empleado


EmpleadoActual = Annotated[Empleado, Depends(empleado_actual)]
