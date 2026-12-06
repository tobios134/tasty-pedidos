"""Contraseñas (Argon2) y tokens de sesión (JWT) de los usuarios internos."""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings
from app.models import UsuarioInterno

ALGORITMO = "HS256"
LARGO_MINIMO_PASSWORD = 8

_hasher = PasswordHash.recommended()
# Se verifica contra este hash cuando el usuario no existe, para que la respuesta
# tarde lo mismo y no revele qué usuarios existen.
_HASH_FICTICIO = _hasher.hash("usuario-inexistente")


def hashear_password(password: str) -> str:
    return _hasher.hash(password)


def verificar_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _hasher.verify(password, _HASH_FICTICIO)
        return False
    return _hasher.verify(password, password_hash)


def crear_token(usuario: UsuarioInterno) -> str:
    s = get_settings()
    vence = datetime.now(UTC) + timedelta(hours=s.sesion_horas)
    datos = {"sub": str(usuario.id), "rol": usuario.rol.value, "exp": vence}
    return jwt.encode(datos, s.secret_key, algorithm=ALGORITMO)


def leer_token(token: str) -> int | None:
    """Devuelve el id del usuario, o None si el token es inválido o venció."""
    try:
        datos = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITMO])
        return int(datos["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
