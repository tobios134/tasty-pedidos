"""Comandos de administración.

Crear el primer usuario de Tasty (pide la contraseña por consola, o la toma de la
variable de entorno TASTY_PASSWORD_INICIAL si está definida):

    python -m app.cli crear-usuario-tasty rocio
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Rol, UsuarioInterno
from app.seguridad import LARGO_MINIMO_PASSWORD, hashear_password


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


def main(argv: list[str] | None = None, session_factory=SessionLocal) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    comandos = parser.add_subparsers(dest="comando", required=True)
    crear = comandos.add_parser("crear-usuario-tasty", help="Crea un usuario del equipo Tasty")
    crear.add_argument("usuario")
    args = parser.parse_args(argv)

    if args.comando == "crear-usuario-tasty":
        password = _pedir_password()
        with session_factory() as db:
            crear_usuario_tasty(db, args.usuario, password)
        print(f"Usuario '{args.usuario}' creado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
