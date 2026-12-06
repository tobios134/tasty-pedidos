"""Empresas clientas y sus empleados (uso de Tasty)."""

from fastapi import APIRouter
from sqlalchemy import select

from app.deps import DB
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

DUPLICADA = "Ya existe una empresa con ese nombre"


@router.post("/empresas", status_code=201, response_model=EmpresaOut)
def crear_empresa(datos: EmpresaCrear, db: DB):
    empresa = Empresa(**datos.model_dump(), token_invitacion=nuevo_token())
    db.add(empresa)
    confirmar(db, DUPLICADA)
    return empresa


@router.get("/empresas", response_model=list[EmpresaOut])
def listar_empresas(db: DB):
    return db.scalars(select(Empresa).order_by(Empresa.nombre)).all()


@router.get("/empresas/{empresa_id}", response_model=EmpresaOut)
def ver_empresa(empresa_id: int, db: DB):
    return obtener(db, Empresa, empresa_id, "La empresa")


@router.patch("/empresas/{empresa_id}", response_model=EmpresaOut)
def actualizar_empresa(empresa_id: int, datos: EmpresaActualizar, db: DB):
    empresa = obtener(db, Empresa, empresa_id, "La empresa")
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(empresa, campo, valor)
    confirmar(db, DUPLICADA)
    return empresa


@router.post("/empresas/{empresa_id}/regenerar-token", response_model=EmpresaOut)
def regenerar_token_empresa(empresa_id: int, db: DB):
    """Invalida el link de invitación anterior (RF-02)."""
    empresa = obtener(db, Empresa, empresa_id, "La empresa")
    empresa.token_invitacion = nuevo_token()
    db.commit()
    return empresa


@router.post("/empresas/{empresa_id}/empleados", status_code=201, response_model=EmpleadoOut)
def crear_empleado(empresa_id: int, datos: EmpleadoCrear, db: DB):
    obtener(db, Empresa, empresa_id, "La empresa")
    empleado = Empleado(empresa_id=empresa_id, nombre=datos.nombre, token_acceso=nuevo_token())
    db.add(empleado)
    db.commit()
    return empleado


@router.get("/empresas/{empresa_id}/empleados", response_model=list[EmpleadoOut])
def listar_empleados(empresa_id: int, db: DB, solo_activos: bool = False):
    obtener(db, Empresa, empresa_id, "La empresa")
    consulta = select(Empleado).where(Empleado.empresa_id == empresa_id)
    if solo_activos:
        consulta = consulta.where(Empleado.activo.is_(True))
    return db.scalars(consulta.order_by(Empleado.nombre)).all()


@router.patch("/empleados/{empleado_id}", response_model=EmpleadoOut)
def actualizar_empleado(empleado_id: int, datos: EmpleadoActualizar, db: DB):
    """Permite renombrar o dar de baja (`activo: false`) a un empleado (RF-06)."""
    empleado = obtener(db, Empleado, empleado_id, "El empleado")
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(empleado, campo, valor)
    db.commit()
    return empleado


@router.post("/empleados/{empleado_id}/regenerar-token", response_model=EmpleadoOut)
def regenerar_token_empleado(empleado_id: int, db: DB):
    """Restablece el acceso del empleado (RF-04); el link anterior deja de funcionar."""
    empleado = obtener(db, Empleado, empleado_id, "El empleado")
    empleado.token_acceso = nuevo_token()
    db.commit()
    return empleado
