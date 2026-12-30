"""Contraseñas (Argon2) y tokens de sesión (JWT) de los usuarios internos."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore

import jwt
from fastapi import HTTPException, status
from pwdlib import PasswordHash

from app.config import get_settings
from app.models import UsuarioInterno

ALGORITMO = "HS256"
LARGO_MINIMO_PASSWORD = 8

_hasher = PasswordHash.recommended()
# Se verifica contra este hash cuando el usuario no existe, para que la respuesta
# tarde lo mismo y no revele qué usuarios existen.
_HASH_FICTICIO = _hasher.hash("usuario-inexistente")


# Argon2 usa 64 MB por contraseña a propósito: se procesan de a una para cuidar la memoria. La cola
# es corta porque quien espera ocupa un hilo y una conexión a la base que necesitan los pedidos.
MAXIMO_EN_ESPERA = 6
ESPERA_MAXIMA_SEGUNDOS = 5

_turno = BoundedSemaphore(1)
_lugares = BoundedSemaphore(1 + MAXIMO_EN_ESPERA)


class ServidorOcupado(HTTPException):
    """503: hay demasiadas contraseñas en cola. No se llegó a verificar nada."""

    def __init__(self) -> None:
        super().__init__(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Hay muchos ingresos a la vez. Probá de nuevo en unos segundos.",
            headers={"Retry-After": str(ESPERA_MAXIMA_SEGUNDOS)},
        )


@contextmanager
def _de_a_una() -> Iterator[None]:
    """Espera el turno para usar Argon2, o corta con 503 si la cola está llena o tarda mucho."""
    if not _lugares.acquire(blocking=False):
        raise ServidorOcupado
    try:
        if not _turno.acquire(timeout=ESPERA_MAXIMA_SEGUNDOS):
            raise ServidorOcupado
        try:
            yield
        finally:
            _turno.release()
    finally:
        _lugares.release()


def hashear_password(password: str) -> str:
    with _de_a_una():
        return _hasher.hash(password)


def verificar_password(password: str, password_hash: str | None) -> bool:
    with _de_a_una():
        valido = _hasher.verify(password, password_hash or _HASH_FICTICIO)
    return valido and password_hash is not None


def crear_token(usuario: UsuarioInterno) -> str:
    s = get_settings()
    vence = datetime.now(UTC) + timedelta(hours=s.sesion_horas)
    datos = {
        "sub": str(usuario.id),
        "rol": usuario.rol.value,
        "ver": usuario.sesion_version,
        "exp": vence,
    }
    return jwt.encode(datos, s.secret_key, algorithm=ALGORITMO)


def cambiar_password(usuario: UsuarioInterno, nueva: str) -> None:
    """Pone la contraseña nueva y cierra las sesiones abiertas del usuario. No hace commit."""
    usuario.password_hash = hashear_password(nueva)
    # La suma la hace la base, para que dos cambios simultáneos no queden en la misma versión.
    usuario.sesion_version = UsuarioInterno.sesion_version + 1


def leer_token(token: str) -> tuple[int, int] | None:
    """Devuelve el id del usuario y su versión de sesión, o None si es inválido o venció.

    Los tokens emitidos antes de que existiera la versión valen como 0.
    """
    try:
        datos = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITMO])
        return int(datos["sub"]), int(datos.get("ver", 0))
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        return None
