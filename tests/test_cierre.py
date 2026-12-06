from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.cierre import a_utc_naive, calcular_cierre, es_dia_habil, esta_abierto

# Semana de referencia: lunes 2026-12-14 a viernes 2026-12-18.
LUNES, MARTES, MIERCOLES, JUEVES, VIERNES = (date(2026, 12, d) for d in range(14, 19))


@pytest.mark.parametrize(
    ("entrega", "cierre_dia"),
    [
        (LUNES, date(2026, 12, 11)),  # sábado -> viernes anterior
        (MARTES, date(2026, 12, 11)),  # domingo -> viernes anterior
        (MIERCOLES, date(2026, 12, 14)),  # lunes
        (JUEVES, date(2026, 12, 15)),  # martes
        (VIERNES, date(2026, 12, 16)),  # miércoles
    ],
)
def test_cierre_dos_dias_antes_a_las_17(entrega, cierre_dia):
    cierre = calcular_cierre(entrega)
    assert cierre.date() == cierre_dia
    assert cierre.timetz().replace(tzinfo=None) == time(17, 0)
    assert cierre.tzinfo == ZoneInfo("America/Argentina/Buenos_Aires")


def test_feriado_corre_el_cierre_al_dia_habil_anterior():
    # Miércoles: le toca el lunes 14, que es feriado -> viernes 11.
    cierre = calcular_cierre(MIERCOLES, feriados={LUNES})
    assert cierre.date() == date(2026, 12, 11)


def test_feriado_y_fin_de_semana_encadenados():
    # Jueves: le toca el martes 15; martes y lunes feriados -> viernes 11.
    cierre = calcular_cierre(JUEVES, feriados={MARTES, LUNES})
    assert cierre.date() == date(2026, 12, 11)


def test_parametros_configurables():
    cierre = calcular_cierre(VIERNES, hora=time(12, 30), dias_antes=1)
    assert cierre.date() == JUEVES
    assert cierre.hour == 12 and cierre.minute == 30


def test_es_dia_habil():
    assert es_dia_habil(LUNES, set())
    assert not es_dia_habil(LUNES, {LUNES})
    assert not es_dia_habil(date(2026, 12, 12), set())  # sábado


def test_a_utc_naive_suma_tres_horas():
    cierre = calcular_cierre(MIERCOLES)  # lunes 17:00 ART
    assert a_utc_naive(cierre) == datetime(2026, 12, 14, 20, 0)


def test_esta_abierto_antes_y_despues_del_cierre():
    cierre = a_utc_naive(calcular_cierre(MIERCOLES))  # 2026-12-14 20:00 UTC
    assert esta_abierto(cierre, ahora=datetime(2026, 12, 14, 19, 59))
    assert not esta_abierto(cierre, ahora=datetime(2026, 12, 14, 20, 0))
    assert not esta_abierto(cierre, ahora=datetime(2026, 12, 15, 9, 0))
