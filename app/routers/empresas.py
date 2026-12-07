"""Empresas clientas y sus empleados.

Tasty gestiona todo. El admin de una empresa puede ver su empresa, regenerar el link de
invitación, ver sus empleados, darlos de baja y restablecerles el acceso (RF-02, RF-04, RF-06).
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import DB, UsuarioActual, solo_tasty, verificar_acceso_empresa
from app.models import Empleado, Empresa
from app.schemas import (
    EmpleadoActualizar,
    EmpleadoCrear,
    EmpleadoOut,
    EmpresaActualizar,
    EmpresaCrear,
    EmpresaOut,
)
from app.servicios import confirmar, nuevo_token, obtener

router = APIRouter(prefix="/api", tags=["empresas"])
SoloTasty = [Depends(solo_tasty)]

DUPLICADA = "Ya existe una empresa con ese nombre"


def _empresa(db, empresa_id: int, usuario) -> Empresa:
    verificar_acceso_empresa(usuario, empresa_id)
    return obtener(db, Empresa, empresa_id, "La empresa")


def _empleado(db, empleado_id: int, usuario) -> Empleado:
    empleado = obtener(db, Empleado, empleado_id, "El empleado")
    verificar_acceso_empresa(usuario, empleado.empresa_id)
    return empleado


# ---------------------------------------------------------------- empresas


@router.post("/empresas", status_code=201, response_model=EmpresaOut, dependencies=SoloTasty)
def crear_empresa(datos: EmpresaCrear, db: DB):
    empresa = Empresa(**datos.model_dump(), token_invitacion=nuevo_token())
    db.add(empresa)
    confirmar(db, DUPLICADA)
    return empresa


@router.get("/empresas", response_model=list[EmpresaOut], dependencies=SoloTasty)
def listar_empresas(db: DB):
    return db.scalars(select(Empresa).order_by(Empresa.nombre)).all()


@router.get("/empresas/{empresa_id}", response_model=EmpresaOut)
def ver_empresa(empresa_id: int, db: DB, usuario: UsuarioActual):
    return _empresa(db, empresa_id, usuario)


@router.patch("/empresas/{empresa_id}", response_model=EmpresaOut, dependencies=SoloTasty)
def actualizar_empresa(empresa_id: int, datos: EmpresaActualizar, db: DB):
    empresa = obtener(db, Empresa, empresa_id, "La empresa")
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(empresa, campo, valor)
    confirmar(db, DUPLICADA)
    return empresa


@router.post("/empresas/{empresa_id}/regenerar-token", response_model=EmpresaOut)
def regenerar_token_empresa(empresa_id: int, db: DB, usuario: UsuarioActual):
    """Invalida el link de invitación anterior (RF-02)."""
    empresa = _empresa(db, empresa_id, usuario)
    empresa.token_invitacion = nuevo_token()
    db.commit()
    return empresa


# ---------------------------------------------------------------- empleados


@router.post("/empresas/{empresa_id}/empleados", status_code=201, response_model=EmpleadoOut)
def crear_empleado(empresa_id: int, datos: EmpleadoCrear, db: DB, usuario: UsuarioActual):
    """Tasty o el admin de la empresa agregan un empleado y le pasan su link personal."""
    _empresa(db, empresa_id, usuario)
    empleado = Empleado(empresa_id=empresa_id, nombre=datos.nombre, token_acceso=nuevo_token())
    db.add(empleado)
    db.commit()
    return empleado


@router.get("/empresas/{empresa_id}/empleados", response_model=list[EmpleadoOut])
def listar_empleados(empresa_id: int, db: DB, usuario: UsuarioActual, solo_activos: bool = False):
    _empresa(db, empresa_id, usuario)
    consulta = select(Empleado).where(Empleado.empresa_id == empresa_id)
    if solo_activos:
        consulta = consulta.where(Empleado.activo.is_(True))
    return db.scalars(consulta.order_by(Empleado.nombre)).all()


@router.patch("/empleados/{empleado_id}", response_model=EmpleadoOut)
def actualizar_empleado(
    empleado_id: int, datos: EmpleadoActualizar, db: DB, usuario: UsuarioActual
):
    """Permite renombrar o dar de baja (`activo: false`) a un empleado (RF-06)."""
    empleado = _empleado(db, empleado_id, usuario)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(empleado, campo, valor)
    db.commit()
    return empleado


@router.post("/empleados/{empleado_id}/regenerar-token", response_model=EmpleadoOut)
def regenerar_token_empleado(empleado_id: int, db: DB, usuario: UsuarioActual):
    """Restablece el acceso del empleado (RF-04); el link anterior deja de funcionar."""
    empleado = _empleado(db, empleado_id, usuario)
    empleado.token_acceso = nuevo_token()
    db.commit()
    return empleado
