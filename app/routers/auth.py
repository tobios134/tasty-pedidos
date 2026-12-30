"""Inicio de sesión de Tasty y de los admins de empresa."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app import intentos, seguridad
from app.deps import DB, Ahora, Conexion, UsuarioActual
from app.errores import ReglaNegocio
from app.models import Rol, UsuarioInterno
from app.schemas import CambioPassword, LoginIn, SesionOut, UsuarioOut
from app.seguridad import ServidorOcupado, crear_token, verificar_password

router = APIRouter(prefix="/api/auth", tags=["autenticación"])


def _sesion(usuario: UsuarioInterno) -> SesionOut:
    return SesionOut(
        access_token=crear_token(usuario),
        usuario=usuario.usuario,
        rol=usuario.rol,
        empresa_id=usuario.empresa_id,
    )


@router.post("/login", response_model=SesionOut)
def login(datos: LoginIn, db: DB, ahora: Ahora, conexion: Conexion):
    """Inicia sesión. Con demasiados errores seguidos responde 429 y hay que esperar."""
    intentos.empezar_login(datos.usuario, conexion, ahora)
    usuario = db.scalar(select(UsuarioInterno).where(UsuarioInterno.usuario == datos.usuario))
    try:
        valido = verificar_password(datos.password, usuario.password_hash if usuario else None)
    except ServidorOcupado:
        intentos.devolver_login(datos.usuario, conexion, ahora)
        raise
    habilitado = (
        usuario is not None
        and usuario.activo
        and (usuario.rol is Rol.TASTY or usuario.empresa.activa)
    )
    if not (valido and habilitado):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    intentos.login_correcto(datos.usuario, conexion, ahora)
    return _sesion(usuario)


@router.get("/yo", response_model=UsuarioOut)
def yo(usuario: UsuarioActual):
    return usuario


@router.post("/cambiar-password", response_model=SesionOut)
def cambiar_password(
    datos: CambioPassword, usuario: UsuarioActual, db: DB, ahora: Ahora, conexion: Conexion
):
    """Cambia la contraseña propia y cierra las demás sesiones. Devuelve un token nuevo."""
    intentos.empezar_cambio_password(usuario.id, conexion, ahora)
    try:
        valida = verificar_password(datos.actual, usuario.password_hash)
    except ServidorOcupado:
        intentos.devolver_cambio_password(usuario.id, conexion, ahora)
        raise
    if not valida:
        raise ReglaNegocio("La contraseña actual no es correcta")
    intentos.cambio_password_correcto(usuario.id, conexion)
    seguridad.cambiar_password(usuario, datos.nueva)
    db.commit()
    return _sesion(usuario)
