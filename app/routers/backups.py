"""Backups desde el panel de Tasty: estado, copia en el momento y descarga (RNF-04)."""

import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import backups
from app.config import Settings, get_settings
from app.deps import solo_tasty

router = APIRouter(prefix="/api/backups", tags=["backups"], dependencies=[Depends(solo_tasty)])


@dataclass
class Respaldo:
    almacen: backups.Almacen
    base: Path
    settings: Settings


@lru_cache
def _almacen() -> backups.Almacen:
    return backups.almacen_desde_settings(get_settings())


def get_respaldo() -> Respaldo:
    settings = get_settings()
    return Respaldo(_almacen(), backups.ruta_de_la_base(settings.database_url), settings)


RespaldoDep = Annotated[Respaldo, Depends(get_respaldo)]


class EstadoOut(BaseModel):
    destino: str
    automatico: bool
    copias: int
    ultimo: datetime | None
    horas_desde_ultimo: float | None
    atrasado: bool


def _con_zona(momento: datetime | None) -> datetime | None:
    return None if momento is None else momento.replace(tzinfo=UTC)


def _estado(r: Respaldo) -> EstadoOut:
    e = backups.estado(r.almacen, r.settings, backups.ahora_utc())
    return EstadoOut(**(vars(e) | {"ultimo": _con_zona(e.ultimo)}))


@router.get("", response_model=EstadoOut)
def ver_estado(r: RespaldoDep):
    """Cuántas copias hay, de cuándo es la última y si está atrasada."""
    return _estado(r)


@router.post("", response_model=EstadoOut)
def hacer_backup_ahora(r: RespaldoDep):
    """Hace y sube una copia en el momento (por ejemplo, antes de un cambio grande)."""
    backups.hacer_backup(r.almacen, r.base, backups.ahora_utc(), r.settings.backup_conservar)
    return _estado(r)


@router.get("/descargar")
def descargar_copia(r: RespaldoDep, tareas: BackgroundTasks):
    """Descarga una copia de la base en este momento, comprimida (.db.gz)."""
    carpeta = tempfile.mkdtemp(prefix="tasty-descarga-")
    nombre = backups.nombre_de_backup(backups.ahora_utc())
    destino = Path(carpeta) / nombre
    backups.copia_comprimida(r.base, destino)
    tareas.add_task(_borrar_carpeta, Path(carpeta))
    return FileResponse(destino, media_type="application/gzip", filename=nombre)


def _borrar_carpeta(carpeta: Path) -> None:
    shutil.rmtree(carpeta, ignore_errors=True)
