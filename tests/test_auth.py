"""Etapa 3: login de Tasty y admins, permisos por rol y acceso de empleados por link."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy.orm import sessionmaker

from app import cli
from app.config import SECRET_KEY_DE_EJEMPLO, Settings, get_settings, validar_configuracion
from app.models import UsuarioInterno
from tests.conftest import PASSWORD_PRUEBA, crear_admin, login, token

# ---------------------------------------------------------------- login


def test_login_correcto(client):
    r = login(client, "rocio")
    assert r.status_code == 200
    sesion = r.json()
    assert sesion["rol"] == "tasty" and sesion["empresa_id"] is None
    yo = client.get(
        "/api/auth/yo", headers={"Authorization": f"Bearer {sesion['access_token']}"}
    ).json()
    assert yo["usuario"] == "rocio"


@pytest.mark.parametrize(("usuario", "password"), [("rocio", "otra-clave"), ("nadie", "x")])
def test_login_incorrecto_no_revela_cual_fallo(client, usuario, password):
    r = login(client, usuario, password)
    assert r.status_code == 401
    assert r.json()["detail"] == "Usuario o contraseña incorrectos"


def test_usuario_dado_de_baja_no_entra(client, base):
    crear_admin(client, base.empresa["id"])
    admin = next(u for u in client.get("/api/usuarios").json() if u["usuario"] == "admin_acme")
    client.patch(f"/api/usuarios/{admin['id']}", json={"activo": False})
    assert login(client, "admin_acme").status_code == 401


def test_admin_de_empresa_inactiva_no_entra(client, base):
    cabecera = crear_admin(client, base.empresa["id"])
    client.patch(f"/api/empresas/{base.empresa['id']}", json={"activa": False})
    assert login(client, "admin_acme").status_code == 401
    assert client.get("/api/pedidos", headers=cabecera).status_code == 401


def test_cambiar_password(client):
    r = client.post(
        "/api/auth/cambiar-password", json={"actual": "incorrecta", "nueva": "nueva-clave-1"}
    )
    assert r.status_code == 422
    r = client.post(
        "/api/auth/cambiar-password", json={"actual": PASSWORD_PRUEBA, "nueva": "nueva-clave-1"}
    )
    assert r.status_code == 200
    assert login(client, "rocio").status_code == 401
    assert login(client, "rocio", "nueva-clave-1").status_code == 200


def _bearer(token_sesion: str) -> dict:
    return {"Authorization": f"Bearer {token_sesion}"}


def test_cambiar_password_cierra_las_demas_sesiones(client, anonimo):
    otra = login(anonimo, "rocio").json()["access_token"]
    r = client.post(
        "/api/auth/cambiar-password", json={"actual": PASSWORD_PRUEBA, "nueva": "nueva-clave-1"}
    )
    sesion = r.json()
    assert (sesion["usuario"], sesion["rol"], sesion["empresa_id"]) == ("rocio", "tasty", None)

    # El token con el que se hizo el cambio y el del otro dispositivo dejan de servir.
    assert client.get("/api/auth/yo").status_code == 401
    r = anonimo.get("/api/auth/yo", headers=_bearer(otra))
    assert r.status_code == 401 and r.json()["detail"] == "Iniciá sesión para continuar"
    nueva = _bearer(sesion["access_token"])
    assert anonimo.get("/api/auth/yo", headers=nueva).status_code == 200


def test_cambiar_password_pide_sesion(anonimo):
    r = anonimo.post(
        "/api/auth/cambiar-password", json={"actual": PASSWORD_PRUEBA, "nueva": "nueva-clave-1"}
    )
    assert r.status_code == 401


def test_token_sin_version_vale_hasta_el_primer_cambio(client, anonimo, usuario_tasty):
    datos = {"sub": str(usuario_tasty.id), "exp": datetime.now(UTC) + timedelta(hours=1)}
    viejo = _bearer(jwt.encode(datos, get_settings().secret_key, algorithm="HS256"))
    assert anonimo.get("/api/auth/yo", headers=viejo).status_code == 200
    client.post(
        "/api/auth/cambiar-password", json={"actual": PASSWORD_PRUEBA, "nueva": "nueva-clave-1"}
    )
    assert anonimo.get("/api/auth/yo", headers=viejo).status_code == 401


@pytest.mark.parametrize("version", [None, "x", [1], 7])
def test_token_con_version_rara_se_rechaza(anonimo, usuario_tasty, version):
    datos = {
        "sub": str(usuario_tasty.id),
        "ver": version,
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    t = jwt.encode(datos, get_settings().secret_key, algorithm="HS256")
    assert anonimo.get("/api/auth/yo", headers=_bearer(t)).status_code == 401


def test_password_corta(client):
    r = client.post(
        "/api/auth/cambiar-password", json={"actual": PASSWORD_PRUEBA, "nueva": "corta"}
    )
    assert r.status_code == 422


# ---------------------------------------------------------------- tokens


@pytest.mark.parametrize(
    "url",
    [
        "/api/empresas",
        "/api/platos",
        "/api/guarniciones",
        "/api/feriados",
        "/api/pedidos",
        "/api/usuarios",
        "/api/empresas/1/fechas",
        "/api/auth/yo",
    ],
)
def test_sin_sesion_no_hay_acceso(anonimo, url):
    r = anonimo.get(url)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_token_vencido_o_falso(anonimo, usuario_tasty):
    clave = get_settings().secret_key
    vencido = jwt.encode(
        {"sub": str(usuario_tasty.id), "exp": datetime.now(UTC) - timedelta(minutes=1)}, clave
    )
    falso = jwt.encode(
        {"sub": str(usuario_tasty.id), "exp": datetime.now(UTC) + timedelta(hours=1)},
        "otra-clave-que-no-es-la-del-servidor-1234",
    )
    for t in (vencido, falso, "basura"):
        r = anonimo.get("/api/empresas", headers={"Authorization": f"Bearer {t}"})
        assert r.status_code == 401


# ---------------------------------------------------------------- usuarios


def test_alta_de_usuarios_valida_rol_y_empresa(client, base):
    url = "/api/usuarios"
    datos = {"usuario": "pepe", "password": PASSWORD_PRUEBA}
    assert client.post(url, json=datos | {"rol": "admin_empresa"}).status_code == 422
    r = client.post(url, json=datos | {"rol": "tasty", "empresa_id": base.empresa["id"]})
    assert r.status_code == 422
    r = client.post(url, json=datos | {"rol": "admin_empresa", "empresa_id": 999})
    assert r.status_code == 404
    assert client.post(url, json=datos | {"rol": "tasty"}).status_code == 201
    assert client.post(url, json=datos | {"rol": "tasty"}).status_code == 409
    assert "password_hash" not in client.get(url).json()[0]


def test_tasty_restablece_la_password_de_un_admin(client, base):
    crear_admin(client, base.empresa["id"])
    admin = client.get(f"/api/usuarios?empresa_id={base.empresa['id']}").json()[0]
    client.patch(f"/api/usuarios/{admin['id']}", json={"password": "restablecida-1"})
    assert login(client, "admin_acme", "restablecida-1").status_code == 200


def test_restablecer_la_password_cierra_la_sesion_del_admin(client, base):
    cabecera = crear_admin(client, base.empresa["id"])
    admin = client.get(f"/api/usuarios?empresa_id={base.empresa['id']}").json()[0]
    url = f"/api/usuarios/{admin['id']}"

    # Otros cambios no la cierran.
    client.patch(url, json={"activo": True})
    assert client.get("/api/auth/yo", headers=cabecera).status_code == 200

    r = client.patch(url, json={"password": "restablecida-1"})
    assert r.status_code == 200 and "sesion_version" not in r.json()
    assert client.get("/api/auth/yo", headers=cabecera).status_code == 401
    assert client.get("/api/auth/yo").status_code == 200  # la de Tasty sigue


def test_restablecer_la_propia_password_te_deja_afuera(client, usuario_tasty):
    r = client.patch(f"/api/usuarios/{usuario_tasty.id}", json={"password": "restablecida-1"})
    assert r.status_code == 200
    assert client.get("/api/auth/yo").status_code == 401
    assert login(client, "rocio", "restablecida-1").status_code == 200


def test_no_te_podes_dar_de_baja_a_vos_misma(client, usuario_tasty):
    r = client.patch(f"/api/usuarios/{usuario_tasty.id}", json={"activo": False})
    assert r.status_code == 422


# ---------------------------------------------------------------- admin de empresa


def test_admin_de_empresa_gestiona_su_empresa(client, base):
    cabecera = crear_admin(client, base.empresa["id"])
    empresa_id = base.empresa["id"]

    assert client.get(f"/api/empresas/{empresa_id}", headers=cabecera).status_code == 200
    r = client.post(f"/api/empresas/{empresa_id}/regenerar-token", headers=cabecera)
    assert r.json()["token_invitacion"] != base.empresa["token_invitacion"]

    empleados = client.get(f"/api/empresas/{empresa_id}/empleados", headers=cabecera).json()
    assert [e["nombre"] for e in empleados] == ["Ana", "Beto"]

    r = client.patch(f"/api/empleados/{base.beto['id']}", json={"activo": False}, headers=cabecera)
    assert r.json()["activo"] is False
    r = client.post(f"/api/empleados/{base.ana['id']}/regenerar-token", headers=cabecera)
    assert r.json()["token_acceso"] != base.ana["token_acceso"]

    r = client.post(
        f"/api/empresas/{empresa_id}/empleados", json={"nombre": "Carla"}, headers=cabecera
    )
    assert r.status_code == 201
    assert r.json()["empresa_id"] == empresa_id and r.json()["token_acceso"]


def test_admin_ve_solo_los_pedidos_de_su_empresa(client, base):
    cabecera = crear_admin(client, base.empresa["id"])
    mia = base.abrir("2026-12-16")
    ajena = base.abrir("2026-12-16", empresa=base.otra_empresa)
    client.put(f"/api/fechas/{mia['id']}/pedidos/{base.ana['id']}", json={"plato_id": 1})
    client.put(f"/api/fechas/{ajena['id']}/pedidos/{base.zoe['id']}", json={"plato_id": 1})

    pedidos = client.get("/api/pedidos", headers=cabecera).json()
    assert [p["empleado"] for p in pedidos] == ["Ana"]
    otra = base.otra_empresa["id"]
    assert client.get(f"/api/pedidos?empresa_id={otra}", headers=cabecera).status_code == 403


def test_admin_no_toca_otra_empresa(client, base):
    cabecera = crear_admin(client, base.empresa["id"])
    otra = base.otra_empresa["id"]
    assert client.get(f"/api/empresas/{otra}", headers=cabecera).status_code == 403
    assert client.get(f"/api/empresas/{otra}/empleados", headers=cabecera).status_code == 403
    r = client.patch(f"/api/empleados/{base.zoe['id']}", json={"activo": False}, headers=cabecera)
    assert r.status_code == 403
    r = client.post(f"/api/empleados/{base.zoe['id']}/regenerar-token", headers=cabecera)
    assert r.status_code == 403
    r = client.post(f"/api/empresas/{otra}/empleados", json={"nombre": "X"}, headers=cabecera)
    assert r.status_code == 403


@pytest.mark.parametrize(
    ("metodo", "url", "cuerpo"),
    [
        ("get", "/api/empresas", None),
        ("post", "/api/empresas", {"nombre": "Nueva"}),
        ("patch", "/api/empresas/1", {"activa": False}),
        ("post", "/api/platos", {"nombre": "Bife"}),
        ("get", "/api/guarniciones", None),
        ("post", "/api/feriados", {"fecha": "2026-12-25"}),
        ("post", "/api/empresas/1/fechas", {"fecha": "2026-12-16"}),
        ("post", "/api/pedidos/1/entregar", None),
        ("get", "/api/usuarios", None),
    ],
)
def test_admin_no_hace_tareas_de_tasty(client, base, metodo, url, cuerpo):
    cabecera = crear_admin(client, base.empresa["id"])
    kwargs = {"headers": cabecera} | ({"json": cuerpo} if cuerpo is not None else {})
    assert getattr(client, metodo)(url, **kwargs).status_code == 403


# ---------------------------------------------------------------- empleados por link


def test_link_de_empresa_registra_y_recuerda_al_empleado(anonimo, base):
    invitacion = base.empresa["token_invitacion"]
    assert anonimo.get(f"/api/invitacion/{invitacion}").json() == {"empresa": "ACME"}

    r = anonimo.post(f"/api/invitacion/{invitacion}", json={"nombre": "  Carla   Gómez "})
    assert r.status_code == 201
    assert r.json()["empleado"] == "Carla Gómez"
    cookie = r.headers["set-cookie"]
    assert "tasty_empleado=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie

    # El navegador queda recordado: la cookie alcanza para ver la semana.
    semana = anonimo.get("/api/mi/semana")
    assert semana.status_code == 200
    assert semana.json()["empleado"] == "Carla Gómez"


def test_el_empleado_registrado_aparece_para_tasty(client, anonimo, base):
    anonimo.post(f"/api/invitacion/{base.empresa['token_invitacion']}", json={"nombre": "Carla"})
    nombres = [
        e["nombre"] for e in client.get(f"/api/empresas/{base.empresa['id']}/empleados").json()
    ]
    assert "Carla" in nombres


def test_nombre_repetido_en_la_empresa(anonimo, base):
    r = anonimo.post(f"/api/invitacion/{base.empresa['token_invitacion']}", json={"nombre": "ana"})
    assert r.status_code == 409
    assert "link personal" in r.json()["detail"]


def test_nombre_de_empleado_dado_de_baja_se_puede_reusar(client, anonimo, base):
    client.patch(f"/api/empleados/{base.ana['id']}", json={"activo": False})
    r = anonimo.post(f"/api/invitacion/{base.empresa['token_invitacion']}", json={"nombre": "Ana"})
    assert r.status_code == 201


def test_link_de_empresa_invalido_regenerado_o_inactivo(client, anonimo, base):
    assert anonimo.get("/api/invitacion/inventado").status_code == 404
    viejo = base.empresa["token_invitacion"]
    client.post(f"/api/empresas/{base.empresa['id']}/regenerar-token")
    assert anonimo.get(f"/api/invitacion/{viejo}").status_code == 404
    nuevo = client.get(f"/api/empresas/{base.empresa['id']}").json()["token_invitacion"]
    client.patch(f"/api/empresas/{base.empresa['id']}", json={"activa": False})
    assert anonimo.post(f"/api/invitacion/{nuevo}", json={"nombre": "X Y"}).status_code == 404


def test_link_personal_en_otro_dispositivo(anonimo, base):
    r = anonimo.post(f"/api/acceso/{base.ana['token_acceso']}")
    assert r.status_code == 200
    assert r.json() == {
        "empleado": "Ana",
        "empresa": "ACME",
        "token_acceso": base.ana["token_acceso"],
    }
    assert anonimo.get("/api/mi/semana").json()["empleado"] == "Ana"


def test_link_personal_invalido_o_de_baja(client, anonimo, base):
    assert anonimo.post("/api/acceso/inventado").status_code == 404
    client.patch(f"/api/empleados/{base.ana['id']}", json={"activo": False})
    assert anonimo.post(f"/api/acceso/{base.ana['token_acceso']}").status_code == 404


def test_salir_olvida_al_empleado(anonimo, base):
    anonimo.post(f"/api/acceso/{base.ana['token_acceso']}")
    assert anonimo.post("/api/mi/salir").status_code == 204
    assert anonimo.get("/api/mi/semana").status_code == 401


def test_el_empleado_pide_con_su_cookie(anonimo, base):
    fe = base.abrir("2026-12-16")
    anonimo.post(f"/api/acceso/{base.ana['token_acceso']}")
    r = anonimo.put(f"/api/mi/pedidos/{fe['id']}", json={"plato_id": base.milanesa["id"]})
    assert r.status_code == 201
    assert r.json()["empleado"] == "Ana"


def test_un_empleado_no_entra_a_la_api_de_tasty(anonimo, base):
    assert anonimo.get("/api/pedidos", headers=token(base.ana)).status_code == 401


# ---------------------------------------------------------------- configuración y CLI


def test_produccion_exige_secret_key_propia():
    with pytest.raises(RuntimeError):
        validar_configuracion(Settings(entorno="produccion", secret_key=SECRET_KEY_DE_EJEMPLO))
    with pytest.raises(RuntimeError):
        validar_configuracion(Settings(entorno="produccion", secret_key="corta"))
    validar_configuracion(Settings(entorno="produccion", secret_key="x" * 40))
    validar_configuracion(Settings(entorno="desarrollo"))


def test_cookie_segura_en_produccion(anonimo, base, monkeypatch):
    monkeypatch.setattr(get_settings(), "entorno", "produccion")
    r = anonimo.post(f"/api/acceso/{base.ana['token_acceso']}")
    assert "Secure" in r.headers["set-cookie"]


def test_cli_crea_el_primer_usuario_tasty(engine, monkeypatch, capsys):
    fabrica = sessionmaker(bind=engine)
    monkeypatch.setenv("TASTY_PASSWORD_INICIAL", "clave-inicial-1")
    assert cli.main(["crear-usuario-tasty", "marta"], session_factory=fabrica) == 0
    assert "creado" in capsys.readouterr().out
    with fabrica() as db:
        assert db.query(UsuarioInterno).filter_by(usuario="marta").one().rol.value == "tasty"

    with pytest.raises(SystemExit, match="ya existe"):
        cli.main(["crear-usuario-tasty", "marta"], session_factory=fabrica)
    monkeypatch.setenv("TASTY_PASSWORD_INICIAL", "corta")
    with pytest.raises(SystemExit, match="al menos"):
        cli.main(["crear-usuario-tasty", "otra"], session_factory=fabrica)
