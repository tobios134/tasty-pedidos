"""Menú común a todas las empresas: fijos de la semana y especiales de cada día (Tasty)."""

from datetime import date

from fastapi import APIRouter, Depends

from app.deps import DB, solo_tasty
from app.schemas import (
    DiaPanelOut,
    EntregaDiaOut,
    MenuDiaOut,
    PlatoIds,
    PlatoOut,
    SemanaMenuOut,
)
from app.servicios import (
    definir_especiales,
    definir_fijos,
    lunes_de,
    menu_del_dia,
    semana_panel,
)

router = APIRouter(prefix="/api/menu", tags=["menú"], dependencies=[Depends(solo_tasty)])


def _semana_out(db, lunes: date) -> SemanaMenuOut:
    semana, dias = semana_panel(db, lunes)
    return SemanaMenuOut(
        lunes=semana.lunes,
        fijos=[PlatoOut.model_validate(p) for p in semana.fijos],
        dias=[
            DiaPanelOut(
                fecha=d.fecha,
                feriado=d.feriado,
                cierre=d.cierre,
                especiales=[PlatoOut.model_validate(p) for p in d.especiales],
                entregas=[
                    EntregaDiaOut(
                        fecha_entrega_id=e.fecha_entrega.id,
                        empresa_id=e.fecha_entrega.empresa_id,
                        empresa=e.fecha_entrega.empresa.nombre,
                        hora_entrega=e.fecha_entrega.hora_entrega,
                        pedidos=e.pedidos,
                        cierre_at=e.fecha_entrega.cierre_at,
                        cierre_manual=e.fecha_entrega.cierre_manual,
                    )
                    for e in d.entregas
                ],
            )
            for d in dias
        ],
    )


@router.get("/semanas/{fecha}", response_model=SemanaMenuOut)
def ver_semana(fecha: date, db: DB):
    """Semana que contiene `fecha`. Si es nueva, arranca con los fijos de la anterior."""
    return _semana_out(db, lunes_de(fecha))


@router.put("/semanas/{fecha}/fijos", response_model=SemanaMenuOut)
def cambiar_fijos(fecha: date, datos: PlatoIds, db: DB):
    """Reemplaza los platos fijos (de lunes a viernes) de la semana que contiene `fecha`."""
    lunes = lunes_de(fecha)
    definir_fijos(db, lunes, datos.plato_ids)
    return _semana_out(db, lunes)


@router.put("/dias/{fecha}/especiales", response_model=list[PlatoOut])
def cambiar_especiales(fecha: date, datos: PlatoIds, db: DB):
    """Reemplaza los especiales de ese día (se suman a los fijos solo esa fecha)."""
    return definir_especiales(db, fecha, datos.plato_ids)


@router.get("/dias/{fecha}", response_model=MenuDiaOut)
def ver_dia(fecha: date, db: DB):
    """Lo que se puede pedir ese día (especiales, fijos y guarniciones activas)."""
    return MenuDiaOut.model_validate(menu_del_dia(db, fecha))
