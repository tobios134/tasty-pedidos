"""Backups de la base SQLite (RNF-04).

Cada copia se hace con la API de backup de SQLite (no copiando el archivo en uso), se
comprime con gzip y se sube a un almacén: Cloudflare R2 en producción o una carpeta local
en desarrollo y tests. Se conservan las últimas N copias.
"""

import asyncio
import gzip
import logging
import shutil
import sqlite3
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy.engine import make_url

from app.config import Settings

logger = logging.getLogger("tasty.backups")

PREFIJO = "tasty-"
SUFIJO = ".db.gz"
FORMATO_FECHA = "%Y%m%d-%H%M%S"

# Un backup por vez, sea el automático o el del botón del panel.
_candado = threading.Lock()


class Almacen(Protocol):
    descripcion: str

    def subir(self, origen: Path, nombre: str) -> None: ...
    def listar(self) -> list[str]: ...
    def bajar(self, nombre: str, destino: Path) -> None: ...
    def borrar(self, nombre: str) -> None: ...


class AlmacenLocal:
    """Carpeta del disco. Sirve para desarrollo; en producción no protege si se pierde el disco."""

    def __init__(self, carpeta: Path) -> None:
        self.carpeta = Path(carpeta)
        self.descripcion = f"carpeta {self.carpeta}"

    def subir(self, origen: Path, nombre: str) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen, self.carpeta / nombre)

    def listar(self) -> list[str]:
        if not self.carpeta.is_dir():
            return []
        return sorted(p.name for p in self.carpeta.iterdir() if es_nombre_de_backup(p.name))

    def bajar(self, nombre: str, destino: Path) -> None:
        shutil.copyfile(self.carpeta / nombre, destino)

    def borrar(self, nombre: str) -> None:
        (self.carpeta / nombre).unlink(missing_ok=True)


class AlmacenR2:
    """Bucket de Cloudflare R2 (API compatible con S3). Las copias van bajo backups/."""

    CARPETA = "backups/"

    def __init__(self, cliente, bucket: str) -> None:
        self.cliente = cliente
        self.bucket = bucket
        self.descripcion = f"Cloudflare R2 ({bucket})"

    @classmethod
    def desde_settings(cls, settings: Settings) -> "AlmacenR2":
        import boto3  # se importa acá: solo hace falta con R2 configurado
        from botocore.config import Config

        cliente = boto3.client(
            "s3",
            endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",
            # R2 no acepta todos los checksums que boto3 agrega por defecto.
            config=Config(
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                retries={"max_attempts": 5, "mode": "standard"},
            ),
        )
        return cls(cliente, settings.r2_bucket)

    def subir(self, origen: Path, nombre: str) -> None:
        self.cliente.upload_file(str(origen), self.bucket, self.CARPETA + nombre)

    def listar(self) -> list[str]:
        nombres: list[str] = []
        extra: dict = {}
        while True:
            r = self.cliente.list_objects_v2(Bucket=self.bucket, Prefix=self.CARPETA, **extra)
            for obj in r.get("Contents", []):
                nombre = obj["Key"].removeprefix(self.CARPETA)
                if es_nombre_de_backup(nombre):
                    nombres.append(nombre)
            if not r.get("IsTruncated"):
                return sorted(nombres)
            extra = {"ContinuationToken": r["NextContinuationToken"]}

    def bajar(self, nombre: str, destino: Path) -> None:
        self.cliente.download_file(self.bucket, self.CARPETA + nombre, str(destino))

    def borrar(self, nombre: str) -> None:
        self.cliente.delete_object(Bucket=self.bucket, Key=self.CARPETA + nombre)


def almacen_desde_settings(settings: Settings) -> Almacen:
    if settings.usa_r2:
        return AlmacenR2.desde_settings(settings)
    return AlmacenLocal(Path(settings.backup_dir))


def ruta_de_la_base(database_url: str) -> Path:
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite") or url.database in (None, "", ":memory:"):
        raise ValueError("Los backups solo funcionan con una base SQLite en archivo")
    return Path(url.database)


# --- Nombres -------------------------------------------------------------------------------


def nombre_de_backup(momento: datetime) -> str:
    """Nombre con la fecha en UTC: ordenar alfabéticamente es ordenar por fecha."""
    return f"{PREFIJO}{momento.strftime(FORMATO_FECHA)}{SUFIJO}"


def fecha_de_backup(nombre: str) -> datetime:
    """Momento (UTC, sin zona) de una copia a partir de su nombre."""
    return datetime.strptime(nombre.removeprefix(PREFIJO).removesuffix(SUFIJO), FORMATO_FECHA)


def es_nombre_de_backup(nombre: str) -> bool:
    if not (nombre.startswith(PREFIJO) and nombre.endswith(SUFIJO)):
        return False
    try:
        fecha_de_backup(nombre)
    except ValueError:
        return False
    return True


# --- Copia y restauración ------------------------------------------------------------------


def copiar_base(origen: Path, destino: Path) -> None:
    """Copia consistente con la API de backup de SQLite, aunque la app esté escribiendo."""
    if not Path(origen).is_file():  # sqlite3.connect crearía una base vacía
        raise FileNotFoundError(f"No existe la base {origen}")
    fuente = sqlite3.connect(origen)
    copia = sqlite3.connect(destino)
    try:
        fuente.backup(copia)
    finally:
        copia.close()
        fuente.close()


def verificar_base(ruta: Path) -> None:
    conexion = sqlite3.connect(ruta)
    try:
        resultado = conexion.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"El archivo no es una base SQLite válida: {exc}") from exc
    finally:
        conexion.close()
    if resultado != "ok":
        raise ValueError(f"La base no pasó el chequeo de integridad: {resultado}")


def copia_comprimida(base: Path, destino: Path) -> None:
    """Deja en `destino` una copia de la base, verificada y comprimida con gzip."""
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "copia.db"
        copiar_base(base, copia)
        verificar_base(copia)
        with open(copia, "rb") as entrada, gzip.open(destino, "wb") as salida:
            shutil.copyfileobj(entrada, salida)


def hacer_backup(almacen: Almacen, base: Path, ahora: datetime, conservar: int) -> str:
    """Sube una copia nueva y borra las que sobran. Devuelve el nombre de la copia."""
    nombre = nombre_de_backup(ahora)
    with _candado, tempfile.TemporaryDirectory() as tmp:
        comprimida = Path(tmp) / nombre
        copia_comprimida(base, comprimida)
        almacen.subir(comprimida, nombre)
        aplicar_retencion(almacen, conservar)
    logger.info("Backup %s subido a %s", nombre, almacen.descripcion)
    return nombre


def aplicar_retencion(almacen: Almacen, conservar: int) -> list[str]:
    """Borra las copias más viejas y deja las últimas `conservar`."""
    nombres = almacen.listar()
    sobrantes = nombres[: max(len(nombres) - conservar, 0)]
    for nombre in sobrantes:
        almacen.borrar(nombre)
    return sobrantes


def ultimo_backup(almacen: Almacen) -> datetime | None:
    nombres = almacen.listar()
    return fecha_de_backup(nombres[-1]) if nombres else None


def backup_si_hace_falta(
    almacen: Almacen, base: Path, ahora: datetime, cada_horas: int, conservar: int
) -> str | None:
    """Hace una copia si la última tiene `cada_horas` o más. Devuelve su nombre o None."""
    ultimo = ultimo_backup(almacen)
    if ultimo is not None and ahora - ultimo < timedelta(hours=cada_horas):
        return None
    return hacer_backup(almacen, base, ahora, conservar)


def restaurar(almacen: Almacen, nombre: str, base: Path, carpeta_resguardo: Path) -> Path:
    """Reemplaza el contenido de la base por el de una copia.

    Antes guarda la base actual en `carpeta_resguardo` (por si hay que deshacer) y devuelve
    esa ruta. Se escribe con la API de backup de SQLite, así que la base queda consistente
    aunque la app esté levantada; conviene reiniciarla después para aplicar migraciones.
    """
    if nombre not in almacen.listar():
        raise ValueError(f"No existe la copia {nombre}")
    with _candado, tempfile.TemporaryDirectory() as tmp:
        comprimida = Path(tmp) / nombre
        restaurada = Path(tmp) / "restaurada.db"
        almacen.bajar(nombre, comprimida)
        with gzip.open(comprimida, "rb") as entrada, open(restaurada, "wb") as salida:
            shutil.copyfileobj(entrada, salida)
        verificar_base(restaurada)

        carpeta_resguardo.mkdir(parents=True, exist_ok=True)
        momento = datetime.now(UTC).strftime(FORMATO_FECHA)
        resguardo = carpeta_resguardo / f"antes-de-restaurar-{momento}.db"
        copiar_base(base, resguardo)
        copiar_base(restaurada, base)
    logger.info("Base restaurada desde %s (resguardo en %s)", nombre, resguardo)
    return resguardo


# --- Estado y ciclo automático -------------------------------------------------------------


@dataclass
class EstadoBackups:
    destino: str
    automatico: bool
    copias: int
    ultimo: datetime | None
    horas_desde_ultimo: float | None
    atrasado: bool


def estado(almacen: Almacen, settings: Settings, ahora: datetime) -> EstadoBackups:
    nombres = almacen.listar()
    ultimo = fecha_de_backup(nombres[-1]) if nombres else None
    horas = None if ultimo is None else round((ahora - ultimo).total_seconds() / 3600, 1)
    return EstadoBackups(
        destino=almacen.descripcion,
        automatico=settings.backup_automatico,
        copias=len(nombres),
        ultimo=ultimo,
        horas_desde_ultimo=horas,
        atrasado=horas is None or horas > settings.backup_alerta_horas,
    )


def ahora_utc() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def ciclo_automatico(revisar: Callable[[], object], cada_segundos: float = 3600) -> None:
    """Revisa cada hora si toca hacer una copia. Un error no corta el ciclo."""
    while True:
        try:
            await asyncio.to_thread(revisar)
        except Exception:
            logger.exception("Falló el backup automático; se reintenta en la próxima vuelta")
        await asyncio.sleep(cada_segundos)
