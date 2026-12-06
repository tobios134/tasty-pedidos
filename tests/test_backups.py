import asyncio
import gzip
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import backups
from app import main as modulo_main
from app.cli import main as cli
from app.config import Settings, validar_configuracion
from app.main import app
from app.routers.backups import Respaldo, get_respaldo
from tests.conftest import crear_admin

AHORA = datetime(2026, 12, 6, 6, 0)


def _filas(ruta: Path) -> list[str]:
    conexion = sqlite3.connect(ruta)
    try:
        return [f[0] for f in conexion.execute("SELECT nombre FROM platos ORDER BY nombre")]
    finally:
        conexion.close()


def _agregar(ruta: Path, nombre: str) -> None:
    conexion = sqlite3.connect(ruta)
    with conexion:
        conexion.execute("INSERT INTO platos (nombre) VALUES (?)", (nombre,))
    conexion.close()


@pytest.fixture
def base(tmp_path) -> Path:
    ruta = tmp_path / "datos" / "tasty.db"
    ruta.parent.mkdir()
    conexion = sqlite3.connect(ruta)
    with conexion:
        conexion.execute("PRAGMA journal_mode=WAL")
        conexion.execute("CREATE TABLE platos (nombre TEXT)")
    conexion.close()
    _agregar(ruta, "Milanesa")
    return ruta


@pytest.fixture
def almacen(tmp_path) -> backups.AlmacenLocal:
    return backups.AlmacenLocal(tmp_path / "copias")


def _contenido(almacen: backups.AlmacenLocal, nombre: str, tmp_path: Path) -> list[str]:
    destino = tmp_path / "abierta.db"
    with gzip.open(almacen.carpeta / nombre, "rb") as f:
        destino.write_bytes(f.read())
    return _filas(destino)


# --- Nombres y configuración --------------------------------------------------------------


def test_nombre_y_fecha_de_backup_van_y_vuelven():
    nombre = backups.nombre_de_backup(AHORA)
    assert nombre == "tasty-20261206-060000.db.gz"
    assert backups.fecha_de_backup(nombre) == AHORA
    assert backups.es_nombre_de_backup(nombre)


@pytest.mark.parametrize(
    "nombre", ["otra-cosa.txt", "tasty-hoy.db.gz", "tasty-20261206-060000.db", "antes.db"]
)
def test_nombres_que_no_son_backups(nombre):
    assert not backups.es_nombre_de_backup(nombre)


def test_ruta_de_la_base():
    assert backups.ruta_de_la_base("sqlite:////data/tasty.db") == Path("/data/tasty.db")
    for url in ("sqlite://", "sqlite:///:memory:", "postgresql://u@h/db"):
        with pytest.raises(ValueError):
            backups.ruta_de_la_base(url)


def test_usa_r2_solo_con_todas_las_variables():
    r2 = {
        "r2_account_id": "cuenta",
        "r2_access_key_id": "id",
        "r2_secret_access_key": "secreto",
        "r2_bucket": "tasty",
    }
    assert Settings(**r2).usa_r2
    assert not Settings(**(r2 | {"r2_bucket": ""})).usa_r2


def test_produccion_con_backups_automaticos_exige_r2():
    settings = Settings(entorno="produccion", secret_key="x" * 40, backup_automatico=True)
    with pytest.raises(RuntimeError, match="TASTY_R2_"):
        validar_configuracion(settings)


def test_almacen_desde_settings(tmp_path):
    local = backups.almacen_desde_settings(Settings(backup_dir=str(tmp_path)))
    assert isinstance(local, backups.AlmacenLocal)
    r2 = backups.almacen_desde_settings(
        Settings(
            r2_account_id="abc123",
            r2_access_key_id="id",
            r2_secret_access_key="secreto",
            r2_bucket="tasty-backups",
        )
    )
    assert isinstance(r2, backups.AlmacenR2)
    assert r2.cliente.meta.endpoint_url == "https://abc123.r2.cloudflarestorage.com"
    assert r2.descripcion == "Cloudflare R2 (tasty-backups)"


# --- Copias ------------------------------------------------------------------------------


def test_hacer_backup_sube_una_copia_comprimida_y_legible(base, almacen, tmp_path):
    nombre = backups.hacer_backup(almacen, base, AHORA, conservar=30)
    assert almacen.listar() == [nombre]
    assert _contenido(almacen, nombre, tmp_path) == ["Milanesa"]


def test_la_copia_incluye_lo_escrito_en_el_wal(base, almacen, tmp_path):
    # Con una conexión abierta, lo último puede estar solo en el WAL y no en el archivo.
    abierta = sqlite3.connect(base)
    abierta.execute("INSERT INTO platos (nombre) VALUES ('Tarta')")
    abierta.commit()
    nombre = backups.hacer_backup(almacen, base, AHORA, conservar=30)
    abierta.close()
    assert _contenido(almacen, nombre, tmp_path) == ["Milanesa", "Tarta"]


def test_no_copia_una_base_que_no_existe(tmp_path, almacen):
    with pytest.raises(FileNotFoundError):
        backups.hacer_backup(almacen, tmp_path / "no-hay.db", AHORA, conservar=30)
    assert not (tmp_path / "no-hay.db").exists()


def test_retencion_deja_las_ultimas(base, almacen):
    for dia in range(5):
        backups.hacer_backup(almacen, base, AHORA + timedelta(days=dia), conservar=3)
    assert almacen.listar() == [
        backups.nombre_de_backup(AHORA + timedelta(days=d)) for d in (2, 3, 4)
    ]


def test_la_retencion_no_toca_otros_archivos(base, almacen):
    almacen.carpeta.mkdir()
    (almacen.carpeta / "notas.txt").write_text("no borrar")
    backups.hacer_backup(almacen, base, AHORA, conservar=1)
    backups.hacer_backup(almacen, base, AHORA + timedelta(days=1), conservar=1)
    assert (almacen.carpeta / "notas.txt").exists()
    assert len(almacen.listar()) == 1


def test_backup_si_hace_falta(base, almacen):
    def revisar(ahora):
        return backups.backup_si_hace_falta(almacen, base, ahora, cada_horas=24, conservar=30)

    assert backups.ultimo_backup(almacen) is None
    assert revisar(AHORA) is not None  # sin copias: hace la primera
    assert revisar(AHORA + timedelta(hours=23)) is None
    assert revisar(AHORA + timedelta(hours=24)) is not None
    assert backups.ultimo_backup(almacen) == AHORA + timedelta(hours=24)


def test_estado(base, almacen):
    settings = Settings(backup_alerta_horas=36)
    vacio = backups.estado(almacen, settings, AHORA)
    assert (vacio.copias, vacio.ultimo, vacio.atrasado) == (0, None, True)

    backups.hacer_backup(almacen, base, AHORA, conservar=30)
    al_dia = backups.estado(almacen, settings, AHORA + timedelta(hours=30))
    assert (al_dia.copias, al_dia.horas_desde_ultimo, al_dia.atrasado) == (1, 30.0, False)
    assert backups.estado(almacen, settings, AHORA + timedelta(hours=37)).atrasado


# --- Restauración ------------------------------------------------------------------------


def test_restaurar_vuelve_los_datos_y_guarda_la_base_anterior(base, almacen, tmp_path):
    nombre = backups.hacer_backup(almacen, base, AHORA, conservar=30)
    _agregar(base, "Tarta")
    resguardo = backups.restaurar(almacen, nombre, base, tmp_path / "resguardos")
    assert _filas(base) == ["Milanesa"]
    assert _filas(resguardo) == ["Milanesa", "Tarta"]


def test_restaurar_una_copia_que_no_existe(base, almacen, tmp_path):
    with pytest.raises(ValueError, match="No existe"):
        backups.restaurar(almacen, "tasty-20200101-000000.db.gz", base, tmp_path)


def test_no_restaura_una_copia_rota(base, almacen, tmp_path):
    almacen.carpeta.mkdir()
    nombre = backups.nombre_de_backup(AHORA)
    with gzip.open(almacen.carpeta / nombre, "wb") as f:
        f.write(b"esto no es una base" * 100)
    with pytest.raises(ValueError, match="no es una base"):
        backups.restaurar(almacen, nombre, base, tmp_path / "resguardos")
    assert _filas(base) == ["Milanesa"]


def test_verificar_base_detecta_corrupcion(tmp_path, monkeypatch):
    class Conexion:
        def execute(self, _sql):
            return self

        def fetchone(self):
            return ("*** in database main ***",)

        def close(self):
            pass

    monkeypatch.setattr(backups.sqlite3, "connect", lambda _ruta: Conexion())
    with pytest.raises(ValueError, match="integridad"):
        backups.verificar_base(tmp_path / "x.db")


# --- R2 ----------------------------------------------------------------------------------


class S3Falso:
    """Lo mínimo del cliente de boto3 que usa AlmacenR2, guardando en memoria."""

    def __init__(self, por_pagina: int = 2) -> None:
        self.objetos: dict[str, bytes] = {}
        self.por_pagina = por_pagina

    def upload_file(self, origen, bucket, clave):
        assert bucket == "tasty"
        self.objetos[clave] = Path(origen).read_bytes()

    def download_file(self, bucket, clave, destino):
        Path(destino).write_bytes(self.objetos[clave])

    def delete_object(self, Bucket, Key):  # noqa: N803 (nombres de boto3)
        del self.objetos[Key]

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):  # noqa: N803
        claves = sorted(k for k in self.objetos if k.startswith(Prefix))
        inicio = int(ContinuationToken or 0)
        pagina = claves[inicio : inicio + self.por_pagina]
        respuesta = {"Contents": [{"Key": k} for k in pagina]} if pagina else {}
        if inicio + self.por_pagina < len(claves):
            respuesta |= {
                "IsTruncated": True,
                "NextContinuationToken": str(inicio + self.por_pagina),
            }
        return respuesta


def test_almacen_r2_sube_lista_con_paginas_restaura_y_borra(base, tmp_path):
    s3 = S3Falso()
    s3.objetos["backups/leeme.txt"] = b"no es una copia"
    almacen = backups.AlmacenR2(s3, "tasty")
    for dia in range(4):
        backups.hacer_backup(almacen, base, AHORA + timedelta(days=dia), conservar=3)
    esperadas = [backups.nombre_de_backup(AHORA + timedelta(days=d)) for d in (1, 2, 3)]
    assert almacen.listar() == esperadas
    assert set(s3.objetos) == {"backups/leeme.txt"} | {f"backups/{n}" for n in esperadas}

    _agregar(base, "Tarta")
    backups.restaurar(almacen, esperadas[-1], base, tmp_path / "resguardos")
    assert _filas(base) == ["Milanesa"]


# --- Ciclo automático --------------------------------------------------------------------


def test_el_ciclo_sigue_aunque_falle_una_vuelta(caplog):
    vueltas = []

    def revisar():
        vueltas.append(1)
        if len(vueltas) == 1:
            raise RuntimeError("R2 no responde")

    async def correr():
        tarea = asyncio.create_task(backups.ciclo_automatico(revisar, cada_segundos=0.01))
        while len(vueltas) < 3:
            await asyncio.sleep(0.01)
        tarea.cancel()

    asyncio.run(correr())
    assert len(vueltas) >= 3
    assert "Falló el backup automático" in caplog.text


def test_la_app_arranca_el_ciclo_si_los_backups_automaticos_estan_prendidos(monkeypatch):
    llamadas = []
    monkeypatch.setattr(modulo_main.settings, "backup_automatico", True)
    monkeypatch.setattr(modulo_main, "_revisar_backup", lambda: llamadas.append(1))
    with TestClient(app):
        for _ in range(100):
            if llamadas:
                break
            time.sleep(0.01)
    assert llamadas


def test_revisar_backup_usa_el_almacen_configurado(base, almacen, monkeypatch):
    monkeypatch.setattr(modulo_main, "get_respaldo", lambda: Respaldo(almacen, base, Settings()))
    assert modulo_main._revisar_backup() is not None
    assert modulo_main._revisar_backup() is None  # ya hay una copia de hace menos de 24 h


# --- API del panel -----------------------------------------------------------------------


@pytest.fixture
def respaldo(base, almacen):
    r = Respaldo(almacen, base, Settings(backup_automatico=True))
    app.dependency_overrides[get_respaldo] = lambda: r
    yield r
    app.dependency_overrides.pop(get_respaldo, None)


def test_api_estado_y_backup_en_el_momento(client, respaldo):
    r = client.get("/api/backups")
    assert r.status_code == 200
    assert r.json() | {"destino": None} == {
        "destino": None,
        "automatico": True,
        "copias": 0,
        "ultimo": None,
        "horas_desde_ultimo": None,
        "atrasado": True,
    }

    r = client.post("/api/backups")
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["copias"] == 1
    assert cuerpo["atrasado"] is False
    assert cuerpo["ultimo"].endswith("Z")


def test_api_descargar_copia(client, respaldo, tmp_path):
    r = client.get("/api/backups/descargar")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/gzip"
    assert "attachment" in r.headers["content-disposition"]
    copia = tmp_path / "bajada.db"
    copia.write_bytes(gzip.decompress(r.content))
    assert _filas(copia) == ["Milanesa"]
    assert respaldo.almacen.listar() == []  # descargar no cuenta como copia guardada


def test_api_backups_solo_para_tasty(client, base_empresa, respaldo, anonimo):
    admin = crear_admin(client, base_empresa["id"])
    for metodo, url in (("get", "/api/backups"), ("post", "/api/backups")):
        assert getattr(client, metodo)(url, headers=admin).status_code == 403
        assert getattr(anonimo, metodo)(url).status_code == 401
    assert client.get("/api/backups/descargar", headers=admin).status_code == 403


@pytest.fixture
def base_empresa(client):
    r = client.post("/api/empresas", json={"nombre": "ACME"})
    assert r.status_code == 201
    return r.json()


def test_get_respaldo_real_usa_la_configuracion(monkeypatch, tmp_path):
    from app.routers import backups as router

    router._almacen.cache_clear()
    monkeypatch.setattr(
        router,
        "get_settings",
        lambda: Settings(database_url="sqlite:///./x.db", backup_dir=str(tmp_path)),
    )
    r = router.get_respaldo()
    router._almacen.cache_clear()
    assert r.base == Path("x.db")
    assert isinstance(r.almacen, backups.AlmacenLocal)


# --- CLI ---------------------------------------------------------------------------------


@pytest.fixture
def config_cli(base, monkeypatch):
    monkeypatch.setattr(
        "app.cli.get_settings", lambda: Settings(database_url=f"sqlite:///{base.as_posix()}")
    )


def test_cli_backup_listar_y_restaurar(config_cli, base, almacen, capsys):
    assert cli(["listar-backups"], almacen=almacen) == 0
    assert "No hay copias" in capsys.readouterr().out

    cli(["backup"], almacen=almacen)
    nombre = almacen.listar()[0]
    assert nombre in capsys.readouterr().out
    cli(["listar-backups"], almacen=almacen)
    assert capsys.readouterr().out.strip() == nombre

    _agregar(base, "Tarta")
    cli(["restaurar-backup", nombre, "--si"], almacen=almacen)
    assert "Base restaurada" in capsys.readouterr().out
    assert _filas(base) == ["Milanesa"]
    assert len(list((base.parent / "resguardos").iterdir())) == 1


def test_cli_restaurar_pide_confirmacion(config_cli, base, almacen, monkeypatch):
    cli(["backup"], almacen=almacen)
    nombre = almacen.listar()[0]
    _agregar(base, "Tarta")

    monkeypatch.setattr("builtins.input", lambda _texto: "no")
    with pytest.raises(SystemExit, match="No se restauró"):
        cli(["restaurar-backup", nombre], almacen=almacen)
    assert _filas(base) == ["Milanesa", "Tarta"]

    monkeypatch.setattr("builtins.input", lambda _texto: "restaurar")
    cli(["restaurar-backup", nombre], almacen=almacen)
    assert _filas(base) == ["Milanesa"]


def test_cli_restaurar_copia_inexistente(config_cli, almacen):
    with pytest.raises(SystemExit, match="No existe"):
        cli(["restaurar-backup", "tasty-20200101-000000.db.gz", "--si"], almacen=almacen)


def test_cli_sin_almacen_usa_el_de_la_configuracion(config_cli, monkeypatch, almacen, capsys):
    monkeypatch.setattr(backups, "almacen_desde_settings", lambda _s: almacen)
    cli(["listar-backups"])
    assert "No hay copias" in capsys.readouterr().out
