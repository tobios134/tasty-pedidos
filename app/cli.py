"""Comandos de administración.

Crear el primer usuario de Tasty (pide la contraseña por consola, o la toma de la
variable de entorno TASTY_PASSWORD_INICIAL si está definida):

    python -m app.cli crear-usuario-tasty rocio

Backups (usan R2 si están las variables TASTY_R2_*, si no la carpeta TASTY_BACKUP_DIR):

    python -m app.cli backup                 # hace y sube una copia ahora
    python -m app.cli listar-backups         # copias disponibles, de la más nueva a la más vieja
    python -m app.cli restaurar-backup tasty-20261206-030000.db.gz

Recalcular el cierre de las fechas futuras con la regla vigente (corre en cada arranque,
así un cambio de TASTY_CIERRE_HORA o TASTY_CIERRE_DIAS_ANTES alcanza a lo ya cargado):

    python -m app.cli recalcular-cierres
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import backups
from app.config import Settings, get_settings
from app.db import SessionLocal
from app.models import Rol, UsuarioInterno
from app.seguridad import LARGO_MINIMO_PASSWORD, hashear_password
from app.servicios import recalcular_cierres


def _pedir_password() -> str:
    password = os.environ.get("TASTY_PASSWORD_INICIAL")
    if password:
        return password
    password = getpass.getpass("Contraseña: ")
    if password != getpass.getpass("Repetila: "):
        raise SystemExit("Las contraseñas no coinciden")
    return password


def crear_usuario_tasty(db: Session, usuario: str, password: str) -> UsuarioInterno:
    if len(password) < LARGO_MINIMO_PASSWORD:
        raise SystemExit(f"La contraseña debe tener al menos {LARGO_MINIMO_PASSWORD} caracteres")
    if db.scalar(select(UsuarioInterno).where(UsuarioInterno.usuario == usuario)) is not None:
        raise SystemExit(f"El usuario '{usuario}' ya existe")
    nuevo = UsuarioInterno(usuario=usuario, password_hash=hashear_password(password), rol=Rol.TASTY)
    db.add(nuevo)
    db.commit()
    return nuevo


def _backups(args, settings: Settings, almacen: backups.Almacen) -> None:
    base = backups.ruta_de_la_base(settings.database_url)
    if args.comando == "backup":
        nombre = backups.hacer_backup(almacen, base, backups.ahora_utc(), settings.backup_conservar)
        print(f"Copia {nombre} subida a {almacen.descripcion}.")
    elif args.comando == "listar-backups":
        nombres = almacen.listar()
        if not nombres:
            print(f"No hay copias en {almacen.descripcion}.")
        for nombre in reversed(nombres):
            print(nombre)
    else:  # restaurar-backup
        if not args.si:
            respuesta = input(
                f"Se reemplazan TODOS los datos actuales por los de {args.nombre}. "
                "Escribí 'restaurar' para seguir: "
            )
            if respuesta.strip() != "restaurar":
                raise SystemExit("No se restauró nada.")
        try:
            resguardo = backups.restaurar(almacen, args.nombre, base, base.parent / "resguardos")
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        print(f"Base restaurada desde {args.nombre}.")
        print(f"La base anterior quedó guardada en {resguardo}.")
        print("Reiniciá la app para que aplique las migraciones pendientes, si las hay.")


def main(
    argv: list[str] | None = None,
    session_factory=SessionLocal,
    almacen: backups.Almacen | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    comandos = parser.add_subparsers(dest="comando", required=True)
    crear = comandos.add_parser("crear-usuario-tasty", help="Crea un usuario del equipo Tasty")
    crear.add_argument("usuario")
    comandos.add_parser("backup", help="Hace y sube una copia de la base ahora")
    comandos.add_parser("listar-backups", help="Lista las copias disponibles")
    restaurar = comandos.add_parser("restaurar-backup", help="Reemplaza la base por una copia")
    restaurar.add_argument("nombre", help="Nombre de la copia, como lo muestra listar-backups")
    restaurar.add_argument("--si", action="store_true", help="No pedir confirmación")
    comandos.add_parser(
        "recalcular-cierres", help="Recalcula el cierre de las fechas futuras con la regla vigente"
    )
    args = parser.parse_args(argv)

    if args.comando == "crear-usuario-tasty":
        password = _pedir_password()
        with session_factory() as db:
            crear_usuario_tasty(db, args.usuario, password)
        print(f"Usuario '{args.usuario}' creado.")
    elif args.comando == "recalcular-cierres":
        with session_factory() as db:
            cambiadas = recalcular_cierres(db, backups.ahora_utc())
            db.commit()
        print(f"Cierres recalculados: {cambiadas} fecha(s) cambiaron.")
    else:
        settings = get_settings()
        _backups(args, settings, almacen or backups.almacen_desde_settings(settings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
