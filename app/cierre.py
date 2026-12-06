"""Regla de cierre de pedidos (RN-01 y RN-09)."""

from collections.abc import Collection
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def es_dia_habil(dia: date, feriados: Collection[date]) -> bool:
    return dia.weekday() < 5 and dia not in feriados


def calcular_cierre(
    fecha_entrega: date,
    feriados: Collection[date] = (),
    hora: time = time(17, 0),
    dias_antes: int = 2,
    tz: str = "America/Argentina/Buenos_Aires",
) -> datetime:
    """Momento en que se cierran los pedidos de una fecha de entrega (con zona horaria).

    Es `hora` del día que queda `dias_antes` días antes de la entrega. Si ese día es fin de
    semana o feriado, se retrocede al día hábil anterior.
    """
    dia = fecha_entrega - timedelta(days=dias_antes)
    while not es_dia_habil(dia, feriados):
        dia -= timedelta(days=1)
    return datetime.combine(dia, hora, tzinfo=ZoneInfo(tz))


def a_utc_naive(momento: datetime) -> datetime:
    """Convierte a UTC sin zona, que es como se guarda en la base."""
    return momento.astimezone(UTC).replace(tzinfo=None)


def esta_abierto(cierre_utc_naive: datetime, ahora: datetime | None = None) -> bool:
    """True si todavía se puede pedir o modificar. `ahora` es UTC sin zona."""
    ahora = ahora or datetime.now(UTC).replace(tzinfo=None)
    return ahora < cierre_utc_naive
