"""Modelo de datos (ver docs/requerimientos.md, sección 8)."""

import enum
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Time,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Rol(enum.StrEnum):
    TASTY = "tasty"
    ADMIN_EMPRESA = "admin_empresa"


class EstadoPedido(enum.StrEnum):
    CONFIRMADO = "confirmado"
    ENTREGADO = "entregado"
    CANCELADO = "cancelado"


def _enum(tipo: type[enum.StrEnum]) -> SAEnum:
    """Enum guardado como texto (con sus valores), portable entre SQLite y Postgres."""
    return SAEnum(
        tipo,
        native_enum=False,
        length=20,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


# Platos fijos de cada semana (disponibles de lunes a viernes).
menu_fijos = Table(
    "menu_fijos",
    Base.metadata,
    Column("lunes", ForeignKey("menu_semana.lunes", ondelete="CASCADE"), primary_key=True),
    Column("plato_id", ForeignKey("plato.id"), primary_key=True),
)


class Empresa(Base):
    __tablename__ = "empresa"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    direccion: Mapped[str | None] = mapped_column(String(200))
    horario_entrega: Mapped[time | None] = mapped_column(Time)
    token_invitacion: Mapped[str] = mapped_column(String(64), unique=True)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)

    empleados: Mapped[list["Empleado"]] = relationship(back_populates="empresa")
    fechas: Mapped[list["FechaEntrega"]] = relationship(back_populates="empresa")


class UsuarioInterno(Base):
    """Usuarios con contraseña: equipo Tasty y admins de empresa."""

    __tablename__ = "usuario_interno"
    __table_args__ = (
        CheckConstraint(
            "(rol = 'tasty' AND empresa_id IS NULL) "
            "OR (rol = 'admin_empresa' AND empresa_id IS NOT NULL)",
            name="ck_usuario_rol_empresa",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[Rol] = mapped_column(_enum(Rol))
    empresa_id: Mapped[int | None] = mapped_column(ForeignKey("empresa.id"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    # Va en el token de sesión. Sumarle 1 cierra todas las sesiones abiertas del usuario.
    sesion_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    empresa: Mapped[Empresa | None] = relationship()


class Empleado(Base):
    __tablename__ = "empleado"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id"))
    nombre: Mapped[str] = mapped_column(String(120))
    token_acceso: Mapped[str] = mapped_column(String(64), unique=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    empresa: Mapped[Empresa] = relationship(back_populates="empleados")


class Plato(Base):
    __tablename__ = "plato"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200), unique=True)
    tipo: Mapped[str | None] = mapped_column(String(60))
    proteina: Mapped[str | None] = mapped_column(String(60))
    # Aclaración corta que ve el empleado debajo del nombre.
    descripcion: Mapped[str | None] = mapped_column(String(300))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    # False en platos completos, como el pastel de papa: se piden sin guarnición (RF-11d).
    lleva_guarnicion: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Guarnición que se propone al pedir este plato; el empleado puede cambiarla.
    guarnicion_default_id: Mapped[int | None] = mapped_column(
        ForeignKey("guarnicion.id", name="fk_plato_guarnicion_default")
    )

    guarnicion_default: Mapped["Guarnicion | None"] = relationship()


class Guarnicion(Base):
    __tablename__ = "guarnicion"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200), unique=True)
    tipo: Mapped[str | None] = mapped_column(String(60))
    activa: Mapped[bool] = mapped_column(Boolean, default=True)


class Feriado(Base):
    __tablename__ = "feriado"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    descripcion: Mapped[str | None] = mapped_column(String(120))


class FechaEntrega(Base):
    __tablename__ = "fecha_entrega"
    __table_args__ = (UniqueConstraint("empresa_id", "fecha", name="uq_fecha_empresa"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresa.id"))
    fecha: Mapped[date] = mapped_column(Date)
    hora_entrega: Mapped[time | None] = mapped_column(Time)
    # Guardado en UTC sin zona (SQLite no maneja zonas horarias).
    cierre_at: Mapped[datetime] = mapped_column(DateTime)
    # True si Tasty fijó el cierre a mano: no se recalcula al cambiar los feriados.
    cierre_manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    empresa: Mapped[Empresa] = relationship(back_populates="fechas")


class MenuSemana(Base):
    """Menú común a todas las empresas para la semana que empieza en `lunes`."""

    __tablename__ = "menu_semana"

    lunes: Mapped[date] = mapped_column(Date, primary_key=True)
    creado_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    fijos: Mapped[list[Plato]] = relationship(secondary=menu_fijos, order_by=Plato.nombre)


class Especial(Base):
    """Plato que se suma al menú solo en una fecha."""

    __tablename__ = "especial"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    plato_id: Mapped[int] = mapped_column(ForeignKey("plato.id"), primary_key=True)

    plato: Mapped[Plato] = relationship()


LARGO_COMENTARIO = 200


class Pedido(Base):
    __tablename__ = "pedido"
    __table_args__ = (
        # RN-02: un solo pedido activo por empleado y fecha (los cancelados no cuentan).
        Index(
            "uq_pedido_activo",
            "empleado_id",
            "fecha_entrega_id",
            unique=True,
            sqlite_where=(Column("estado") != "cancelado"),
            postgresql_where=(Column("estado") != "cancelado"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    empleado_id: Mapped[int] = mapped_column(ForeignKey("empleado.id"))
    fecha_entrega_id: Mapped[int] = mapped_column(ForeignKey("fecha_entrega.id"))
    plato_id: Mapped[int] = mapped_column(ForeignKey("plato.id"))
    guarnicion_id: Mapped[int | None] = mapped_column(ForeignKey("guarnicion.id"))
    # Aclaración para la cocina, por ejemplo "sin aceto". Va en la etiqueta.
    comentario: Mapped[str | None] = mapped_column(String(LARGO_COMENTARIO))
    estado: Mapped[EstadoPedido] = mapped_column(
        _enum(EstadoPedido), default=EstadoPedido.CONFIRMADO
    )
    creado_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    actualizado_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
    creado_por: Mapped[str] = mapped_column(String(60), default="empleado")

    empleado: Mapped[Empleado] = relationship()
    fecha_entrega: Mapped[FechaEntrega] = relationship()
    plato: Mapped[Plato] = relationship()
    guarnicion: Mapped[Guarnicion | None] = relationship()
