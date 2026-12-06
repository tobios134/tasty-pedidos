"""Errores de negocio. La API los traduce a respuestas HTTP con un mensaje en `detail`."""


class ErrorDominio(Exception):
    status_code = 400

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


class NoEncontrado(ErrorDominio):
    status_code = 404


class Conflicto(ErrorDominio):
    """La operación choca con el estado actual (duplicados, estados que no admiten el cambio)."""

    status_code = 409


class ReglaNegocio(ErrorDominio):
    """Los datos son válidos en forma, pero una regla de negocio no lo permite."""

    status_code = 422
