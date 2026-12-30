"""Alta y gestión de usuarios internos (solo Tasty)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import DB, SoloTasty, solo_tasty
from app.errores import ReglaNegocio
from app.models import Empresa, Rol, UsuarioInterno
from app.schemas import UsuarioActualizar, UsuarioCrear, UsuarioOut
from app.seguridad import cambiar_password, hashear_password
from app.servicios import confirmar, obtener

router = APIRouter(prefix="/api/usuarios", tags=["usuarios"], dependencies=[Depends(solo_tasty)])


@router.post("", status_code=201, response_model=UsuarioOut)
def crear_usuario(datos: UsuarioCrear, db: DB):
    if datos.rol is Rol.TASTY and datos.empresa_id is not None:
        raise ReglaNegocio("Un usuario de Tasty no pertenece a una empresa clienta")
    if datos.rol is Rol.ADMIN_EMPRESA:
        if datos.empresa_id is None:
            raise ReglaNegocio("Un admin de empresa necesita `empresa_id`")
        obtener(db, Empresa, datos.empresa_id, "La empresa")
    usuario = UsuarioInterno(
        usuario=datos.usuario,
        password_hash=hashear_password(datos.password),
        rol=datos.rol,
        empresa_id=datos.empresa_id,
    )
    db.add(usuario)
    confirmar(db, f"Ya existe el usuario '{datos.usuario}'")
    return usuario


@router.get("", response_model=list[UsuarioOut])
def listar_usuarios(db: DB, empresa_id: int | None = None):
    consulta = select(UsuarioInterno)
    if empresa_id is not None:
        consulta = consulta.where(UsuarioInterno.empresa_id == empresa_id)
    return db.scalars(consulta.order_by(UsuarioInterno.usuario)).all()


@router.patch("/{usuario_id}", response_model=UsuarioOut)
def actualizar_usuario(usuario_id: int, datos: UsuarioActualizar, db: DB, yo: SoloTasty):
    """Da de baja o restablece la contraseña de un usuario (RF-05).

    Restablecerla cierra las sesiones abiertas de ese usuario.
    """
    usuario = obtener(db, UsuarioInterno, usuario_id, "El usuario")
    if datos.activo is False and usuario.id == yo.id:
        raise ReglaNegocio("No podés darte de baja a vos misma/o")
    if datos.activo is not None:
        usuario.activo = datos.activo
    if datos.password is not None:
        cambiar_password(usuario, datos.password)
    db.commit()
    return usuario
