from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import intentos
from app.db import get_db
from app.deps import get_ahora
from app.main import app
from app.models import Base, Rol, UsuarioInterno
from app.seguridad import crear_token, hashear_password

# Jueves 10/12/2026, 09:00 en Argentina. La "semana próxima" va del lunes 14 al viernes 18.
AHORA_INICIAL = datetime(2026, 12, 10, 12, 0)

PASSWORD_PRUEBA = "clave-de-prueba"
HASH_PRUEBA = hashear_password(PASSWORD_PRUEBA)  # una vez: Argon2 es lento a propósito


@pytest.fixture(autouse=True)
def intentos_en_cero():
    """Los contadores de login viven en memoria: que un test no deje bloqueado al siguiente."""
    intentos.reiniciar()
    yield
    intentos.reiniciar()


@pytest.fixture
def engine():
    # StaticPool: una sola conexión compartida, para que TestClient (otro hilo) vea los datos.
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine) -> Session:
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


class Reloj:
    """Reloj controlable para probar la regla de cierre. Hora en UTC sin zona."""

    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora


@pytest.fixture
def reloj() -> Reloj:
    return Reloj(AHORA_INICIAL)


@pytest.fixture
def usuario_tasty(engine) -> UsuarioInterno:
    with Session(engine) as s:
        usuario = UsuarioInterno(usuario="rocio", password_hash=HASH_PRUEBA, rol=Rol.TASTY)
        s.add(usuario)
        s.commit()
        s.refresh(usuario)
        return usuario


@pytest.fixture
def client(engine, reloj, usuario_tasty):
    """Cliente con sesión iniciada como usuario de Tasty."""
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def _get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_ahora] = lambda: reloj.ahora
    with TestClient(app) as c:
        c.headers["Authorization"] = f"Bearer {crear_token(usuario_tasty)}"
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def anonimo(client):
    """Cliente sin sesión ni cookies (un navegador cualquiera)."""
    with TestClient(app) as c:
        yield c


def login(cliente, usuario: str, password: str = PASSWORD_PRUEBA):
    return cliente.post("/api/auth/login", json={"usuario": usuario, "password": password})


def crear_admin(client, empresa_id: int, usuario: str = "admin_acme") -> dict:
    """Crea un admin de empresa y devuelve el header de su sesión."""
    r = client.post(
        "/api/usuarios",
        json={
            "usuario": usuario,
            "password": PASSWORD_PRUEBA,
            "rol": "admin_empresa",
            "empresa_id": empresa_id,
        },
    )
    assert r.status_code == 201, r.text
    sesion = login(client, usuario).json()
    return {"Authorization": f"Bearer {sesion['access_token']}"}


class Base_:
    """Ids del escenario base creado por la fixture `base`."""


@pytest.fixture
def base(client):
    """Una empresa con dos empleados, un catálogo chico y un empleado de otra empresa."""

    def post(url, json):
        r = client.post(url, json=json)
        assert r.status_code == 201, r.text
        return r.json()

    b = Base_()
    b.empresa = post(
        "/api/empresas",
        {"nombre": "ACME", "direccion": "Av. Siempreviva 742", "horario_entrega": "12:30"},
    )
    b.otra_empresa = post("/api/empresas", {"nombre": "Globex"})
    b.pure = post("/api/guarniciones", {"nombre": "Puré de calabaza"})
    b.ensalada = post("/api/guarniciones", {"nombre": "Ensalada"})
    b.arroz = post("/api/guarniciones", {"nombre": "Arroz"})
    b.milanesa = post(
        "/api/platos",
        {"nombre": "Milanesa napolitana", "guarnicion_default_id": b.pure["id"]},
    )
    b.tarta = post("/api/platos", {"nombre": "Tarta de verdura"})
    b.ana = post(f"/api/empresas/{b.empresa['id']}/empleados", {"nombre": "Ana"})
    b.beto = post(f"/api/empresas/{b.empresa['id']}/empleados", {"nombre": "Beto"})
    b.zoe = post(f"/api/empresas/{b.otra_empresa['id']}/empleados", {"nombre": "Zoe"})

    # Menú común: milanesa y tarta fijas la semana del 14/12 (se copian a las siguientes).
    r = client.put(
        "/api/menu/semanas/2026-12-14/fijos",
        json={"plato_ids": [b.milanesa["id"], b.tarta["id"]]},
    )
    assert r.status_code == 200, r.text

    def abrir(fecha, empresa=None, **extra):
        cuerpo = {"fecha": fecha} | extra
        return post(f"/api/empresas/{(empresa or b.empresa)['id']}/fechas", cuerpo)

    b.abrir = abrir
    return b


def token(empleado: dict) -> dict:
    return {"X-Empleado-Token": empleado["token_acceso"]}
