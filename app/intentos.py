"""Límite de contraseñas mal puestas, para frenar a quien las prueba una por una.

Los contadores viven en la memoria del proceso.

Cada intento se cuenta ANTES de verificar la contraseña y se descuenta si estaba bien. Así, muchos
pedidos simultáneos no pasan todos el control mientras se calcula Argon2.
"""

import math
from datetime import datetime, timedelta
from threading import Lock

from fastapi import HTTPException, status

ESPERA = timedelta(minutes=15)
MAXIMO_POR_USUARIO = 5
MAXIMO_POR_CONEXION = 20
TOPE_DE_CLAVES = 10_000


class DemasiadosIntentos(HTTPException):
    """429 con los minutos que faltan en el mensaje y los segundos en `Retry-After`."""

    def __init__(self, falta: timedelta) -> None:
        segundos = max(1, math.ceil(falta.total_seconds()))
        minutos = math.ceil(segundos / 60)
        unidad = "minuto" if minutos == 1 else "minutos"
        super().__init__(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Demasiados intentos. Probá de nuevo en {minutos} {unidad}.",
            headers={"Retry-After": str(segundos)},
        )


class Contador:
    """Errores recientes por clave. Al llegar al máximo, la clave espera desde el último error.

    No es seguro entre hilos por sí solo: se usa siempre con `_candado` tomado.
    """

    def __init__(self, maximo: int, tope_de_claves: int = TOPE_DE_CLAVES) -> None:
        self.maximo = maximo
        self.tope_de_claves = tope_de_claves
        self._errores: dict[object, list[datetime]] = {}
        self._ultima_limpieza: datetime | None = None

    def __len__(self) -> int:
        return len(self._errores)

    def falta(self, clave: object, ahora: datetime) -> timedelta | None:
        """Cuánto le falta esperar a la clave, o None si puede intentar."""
        errores = self._vigentes(clave, ahora)
        if len(errores) < self.maximo:
            return None
        return max(errores) + ESPERA - ahora

    def sumar(self, clave: object, ahora: datetime) -> None:
        errores = self._vigentes(clave, ahora)
        if not errores:
            self._hacer_lugar(ahora)
        self._errores[clave] = [*errores, ahora]

    def restar(self, clave: object, momento: datetime) -> None:
        """Descuenta el intento sumado en `momento` (si la limpieza no se lo llevó antes)."""
        errores = self._errores.get(clave, [])
        if momento in errores:
            errores.remove(momento)
        if not errores:
            self.borrar(clave)

    def borrar(self, clave: object) -> None:
        self._errores.pop(clave, None)

    def vaciar(self) -> None:
        self._errores.clear()
        self._ultima_limpieza = None

    def _vigentes(self, clave: object, ahora: datetime) -> list[datetime]:
        errores = self._errores.get(clave, [])
        # Durante la espera no caduca ninguno: si no, se liberaría al vencer el primer error.
        if len(errores) >= self.maximo and max(errores) + ESPERA > ahora:
            return errores
        return [e for e in errores if e + ESPERA > ahora]

    def _hacer_lugar(self, ahora: datetime) -> None:
        """Saca lo vencido cada tanto. Si igual está lleno, saca primero a los que no esperan."""
        lleno = len(self._errores) >= self.tope_de_claves
        ultima = self._ultima_limpieza
        if not lleno and ultima is not None and abs(ahora - ultima) < ESPERA:
            return
        self._ultima_limpieza = ahora
        self._errores = {c: v for c in self._errores if (v := self._vigentes(c, ahora))}
        if len(self._errores) >= self.tope_de_claves:
            orden = sorted(
                self._errores,
                key=lambda c: (len(self._errores[c]) >= self.maximo, max(self._errores[c])),
            )
            # De a varias, para no reordenar todo en cada intento mientras siga lleno.
            for clave in orden[: max(1, self.tope_de_claves // 10)]:
                self.borrar(clave)


_candado = Lock()
_por_usuario = Contador(MAXIMO_POR_USUARIO)  # clave: (usuario, conexión)
_por_conexion = Contador(MAXIMO_POR_CONEXION)
_cambio_password = Contador(MAXIMO_POR_USUARIO)  # clave: (id del usuario, conexión)


def _clave(usuario: str, conexion: str) -> tuple[str, str]:
    """Mayúsculas y espacios no cuentan como otro usuario."""
    return " ".join(usuario.split()).casefold(), conexion


def empezar_login(usuario: str, conexion: str, ahora: datetime) -> None:
    """Cuenta el intento, o corta con 429 si hay que esperar (y entonces no lo cuenta)."""
    clave = _clave(usuario, conexion)
    with _candado:
        faltas = (_por_usuario.falta(clave, ahora), _por_conexion.falta(conexion, ahora))
        esperas = [f for f in faltas if f is not None]
        if esperas:
            raise DemasiadosIntentos(max(esperas))
        _por_usuario.sumar(clave, ahora)
        _por_conexion.sumar(conexion, ahora)


def login_correcto(usuario: str, conexion: str, ahora: datetime) -> None:
    """Borra los errores del usuario en esa conexión. A la conexión solo le saca este intento:
    si no, quien tenga una cuenta propia podría reiniciar el contador general."""
    with _candado:
        _por_usuario.borrar(_clave(usuario, conexion))
        _por_conexion.restar(conexion, ahora)


def devolver_login(usuario: str, conexion: str, ahora: datetime) -> None:
    """Descuenta un intento que no se llegó a verificar porque el servidor estaba ocupado."""
    with _candado:
        _por_usuario.restar(_clave(usuario, conexion), ahora)
        _por_conexion.restar(conexion, ahora)


def empezar_cambio_password(usuario_id: int, conexion: str, ahora: datetime) -> None:
    """Como `empezar_login`, para la contraseña actual de quien ya tiene sesión.

    También va por conexión: así, quien use una sesión ajena no le impide a su dueño cambiarla.
    """
    clave = (usuario_id, conexion)
    with _candado:
        falta = _cambio_password.falta(clave, ahora)
        if falta is not None:
            raise DemasiadosIntentos(falta)
        _cambio_password.sumar(clave, ahora)


def cambio_password_correcto(usuario_id: int, conexion: str) -> None:
    with _candado:
        _cambio_password.borrar((usuario_id, conexion))


def devolver_cambio_password(usuario_id: int, conexion: str, ahora: datetime) -> None:
    """Como `devolver_login`, para la contraseña actual."""
    with _candado:
        _cambio_password.restar((usuario_id, conexion), ahora)


def reiniciar() -> None:
    """Vacía todos los contadores (para los tests)."""
    with _candado:
        for contador in (_por_usuario, _por_conexion, _cambio_password):
            contador.vaciar()
