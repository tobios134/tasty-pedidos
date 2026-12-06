"""Inicio de sesión de Tasty y de los admins de empresa."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.deps import DB, UsuarioActual
from app.errores import ReglaNegocio
from app.models import Rol, UsuarioInterno
from app.schemas import CambioPassword, LoginIn, SesionOut, UsuarioOut
from app.seguridad import crear_token, hashear_password, verificar_password

router = APIRouter(prefix="/api/auth", tags=["autenticación"])


@router.post("/login", response_model=SesionOut)
def login(datos: LoginIn, db: DB):
    usuario = db.scalar(select(UsuarioInterno).where(UsuarioInterno.usuario == datos.usuario))
    valido = verificar_password(datos.password, usuario.password_hash if usuario else None)
    habilitado = (
        usuario is not None
        and usuario.activo
        and (usuario.rol is Rol.TASTY or usuario.empresa.activa)
    )
    if not (valido and habilitado):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    return SesionOut(
        access_token=crear_token(usuario),
        usuario=usuario.usuario,
        rol=usuario.rol,
        empresa_id=usuario.empresa_id,
    )


@router.get("/yo", response_model=UsuarioOut)
def yo(usuario: UsuarioActual):
    return usuario


@router.post("/cambiar-password", status_code=204)
def cambiar_password(datos: CambioPassword, usuario: UsuarioActual, db: DB):
    if not verificar_password(datos.actual, usuario.password_hash):
        raise ReglaNegocio("La contraseña actual no es correcta")
    usuario.password_hash = hashear_password(datos.nueva)
    db.commit()
