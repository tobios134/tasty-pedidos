"""Esquemas de entrada y salida de la API."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.config import get_settings
from app.models import LARGO_COMENTARIO, EstadoPedido, Pedido, Rol
from app.seguridad import LARGO_MINIMO_PASSWORD


class _Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Nombre = Field(min_length=1, max_length=200)

# ---------------------------------------------------------------- empresas y empleados


class EmpresaCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    direccion: str | None = None
    horario_entrega: time | None = None


class EmpresaActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    direccion: str | None = None
    horario_entrega: time | None = None
    activa: bool | None = None


class EmpresaOut(_Salida):
    id: int
    nombre: str
    direccion: str | None
    horario_entrega: time | None
    activa: bool
    token_invitacion: str


class EmpleadoCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)


class EmpleadoActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    activo: bool | None = None


class EmpleadoOut(_Salida):
    id: int
    empresa_id: int
    nombre: str
    activo: bool
    token_acceso: str


# ---------------------------------------------------------------- catálogo y feriados


Descripcion = Field(default=None, max_length=300)


class PlatoCrear(BaseModel):
    nombre: str = Nombre
    tipo: str | None = None
    proteina: str | None = None
    descripcion: str | None = Descripcion
    guarnicion_default_id: int | None = None
    lleva_guarnicion: bool = True
    activo: bool = True


class PlatoActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    tipo: str | None = None
    proteina: str | None = None
    descripcion: str | None = Descripcion
    guarnicion_default_id: int | None = None
    lleva_guarnicion: bool | None = None
    activo: bool | None = None


class PlatoOut(_Salida):
    id: int
    nombre: str
    tipo: str | None
    proteina: str | None
    descripcion: str | None
    guarnicion_default_id: int | None
    lleva_guarnicion: bool
    activo: bool


class GuarnicionCrear(BaseModel):
    nombre: str = Nombre
    tipo: str | None = None
    activa: bool = True


class GuarnicionActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=200)
    tipo: str | None = None
    activa: bool | None = None


class GuarnicionOut(_Salida):
    id: int
    nombre: str
    tipo: str | None
    activa: bool


class FeriadoIn(BaseModel):
    fecha: date
    descripcion: str | None = None


class FeriadoOut(_Salida):
    fecha: date
    descripcion: str | None


# ---------------------------------------------------------------- fechas de entrega


class FechaCrear(BaseModel):
    fecha: date
    hora_entrega: time | None = Field(
        default=None, description="Si se omite, se usa el horario de la empresa."
    )
    cierre_manual: datetime | None = Field(
        default=None, description="Cierre fijado a mano. Sin zona horaria = hora de Argentina."
    )


class FechaActualizar(BaseModel):
    hora_entrega: time | None = None
    cierre_manual: datetime | None = Field(
        default=None, description="Enviar null para volver al cierre automático."
    )


def _hora_local(valor: datetime) -> str:
    zona = ZoneInfo(get_settings().timezone)
    return valor.replace(tzinfo=UTC).astimezone(zona).isoformat()


class FechaOut(_Salida):
    id: int
    empresa_id: int
    fecha: date
    hora_entrega: time | None
    cierre_at: datetime
    cierre_manual: bool

    @field_serializer("cierre_at")
    def _cierre_en_hora_local(self, valor: datetime) -> str:
        return _hora_local(valor)


# ---------------------------------------------------------------- menú


class PlatoIds(BaseModel):
    plato_ids: list[int]


class MenuDiaOut(_Salida):
    especiales: list[PlatoOut]
    fijos: list[PlatoOut]
    guarniciones: list[GuarnicionOut]


class EntregaDiaOut(BaseModel):
    fecha_entrega_id: int
    empresa_id: int
    empresa: str
    hora_entrega: time | None
    pedidos: int
    cierre_at: datetime
    cierre_manual: bool

    @field_serializer("cierre_at")
    def _cierre_en_hora_local(self, valor: datetime) -> str:
        return _hora_local(valor)


class DiaPanelOut(BaseModel):
    fecha: date
    feriado: str | None
    cierre: datetime
    especiales: list[PlatoOut]
    entregas: list[EntregaDiaOut]

    @field_serializer("cierre")
    def _cierre_en_hora_local(self, valor: datetime) -> str:
        return _hora_local(valor)


class SemanaMenuOut(BaseModel):
    lunes: date
    fijos: list[PlatoOut]
    dias: list[DiaPanelOut]


# ---------------------------------------------------------------- pedidos


class PedidoIn(BaseModel):
    plato_id: int
    guarnicion_id: int | None = Field(
        default=None,
        description=(
            "Si se omite, se usa la guarnición por defecto del plato. "
            "Enviar null para pedir sin guarnición. "
            "Si el plato no lleva guarnición, omitirla o enviar null."
        ),
    )
    comentario: str | None = Field(
        default=None,
        max_length=LARGO_COMENTARIO,
        description="Aclaración para la cocina. Si se omite, queda la que ya tenía el pedido.",
    )

    @field_validator("comentario")
    @classmethod
    def _limpiar_comentario(cls, v: str | None) -> str | None:
        # Una sola línea (va en la etiqueta); vacío equivale a sin comentario.
        v = " ".join(v.split()) if v else ""
        return v or None


class PedidoOut(BaseModel):
    id: int
    empleado_id: int
    empleado: str
    empresa_id: int
    fecha_entrega_id: int
    fecha: date
    plato_id: int
    plato: str
    lleva_guarnicion: bool
    guarnicion_id: int | None
    guarnicion: str | None
    comentario: str | None
    estado: EstadoPedido
    creado_por: str

    @classmethod
    def de(cls, p: Pedido) -> "PedidoOut":
        return cls(
            id=p.id,
            empleado_id=p.empleado_id,
            empleado=p.empleado.nombre,
            empresa_id=p.empleado.empresa_id,
            fecha_entrega_id=p.fecha_entrega_id,
            fecha=p.fecha_entrega.fecha,
            plato_id=p.plato_id,
            plato=p.plato.nombre,
            lleva_guarnicion=p.plato.lleva_guarnicion,
            guarnicion_id=p.guarnicion_id,
            guarnicion=p.guarnicion.nombre if p.guarnicion else None,
            comentario=p.comentario,
            estado=p.estado,
            creado_por=p.creado_por,
        )


class DiaOut(BaseModel):
    fecha: date
    abierto: bool
    fecha_entrega: FechaOut | None
    pedido: PedidoOut | None
    menu: MenuDiaOut | None = None
    feriado: str | None = None  # descripción si ese día es feriado


class SemanaOut(BaseModel):
    empleado: str
    empresa: str
    dias: list[DiaOut]


class EntregadosOut(BaseModel):
    entregados: int


# ---------------------------------------------------------------- autenticación y usuarios

Password = Field(min_length=LARGO_MINIMO_PASSWORD, max_length=128)


# Máximos de lo que se escribe para entrar. Son amplios a propósito: solo evitan textos enormes, sin
# dejar afuera contraseñas largas creadas por consola, que no tiene tope.
LARGO_MAXIMO_USUARIO_LOGIN = 200
LARGO_MAXIMO_PASSWORD_LOGIN = 1024


class LoginIn(BaseModel):
    usuario: str = Field(max_length=LARGO_MAXIMO_USUARIO_LOGIN)
    password: str = Field(max_length=LARGO_MAXIMO_PASSWORD_LOGIN)


class SesionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: str
    rol: Rol
    empresa_id: int | None


class CambioPassword(BaseModel):
    actual: str = Field(max_length=LARGO_MAXIMO_PASSWORD_LOGIN)
    nueva: str = Password


class UsuarioCrear(BaseModel):
    usuario: str = Field(min_length=3, max_length=60)
    password: str = Password
    rol: Rol
    empresa_id: int | None = None


class UsuarioActualizar(BaseModel):
    activo: bool | None = None
    password: str | None = Field(
        default=None,
        min_length=LARGO_MINIMO_PASSWORD,
        max_length=128,
        description="Restablece la contraseña.",
    )


class UsuarioOut(_Salida):
    id: int
    usuario: str
    rol: Rol
    empresa_id: int | None
    activo: bool


# ---------------------------------------------------------------- acceso de empleados


class InvitacionOut(BaseModel):
    empresa: str


class RegistroIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)


class AccesoOut(BaseModel):
    empleado: str
    empresa: str
    token_acceso: str = Field(description="Sirve para armar el link personal del empleado.")
