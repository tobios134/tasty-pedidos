"""Límite de intentos: contraseñas mal puestas en el login y al cambiar la contraseña."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Lock
from time import sleep

import pytest

from app import intentos, seguridad
from app.config import get_settings
from app.intentos import Contador, DemasiadosIntentos
from app.routers import auth
from tests.conftest import AHORA_INICIAL, PASSWORD_PRUEBA, crear_admin, login

MINUTO = timedelta(minutes=1)


@pytest.fixture
def produccion(monkeypatch):
    monkeypatch.setattr(get_settings(), "entorno", "produccion")


@pytest.fixture
def argon2_falso(monkeypatch):
    """Reemplaza la verificación por una rápida y anota cada llamada."""
    llamadas = []

    def verificar(password, password_hash):
        llamadas.append(password)
        return password_hash is not None and password == PASSWORD_PRUEBA

    monkeypatch.setattr(auth, "verificar_password", verificar)
    return llamadas


def entrar(cliente, usuario="rocio", password=PASSWORD_PRUEBA, **cabeceras):
    return cliente.post(
        "/api/auth/login",
        json={"usuario": usuario, "password": password},
        headers={k.replace("_", "-"): v for k, v in cabeceras.items()},
    )


def errar(cliente, veces, usuario="rocio", **cabeceras):
    for _ in range(veces):
        assert entrar(cliente, usuario, "mal", **cabeceras).status_code == 401


# ---------------------------------------------------------------- usuario + conexión


def test_cinco_errores_bloquean_aunque_el_sexto_sea_correcto(client):
    errar(client, 5)
    r = login(client, "rocio")
    assert r.status_code == 429
    assert r.json()["detail"] == "Demasiados intentos. Probá de nuevo en 15 minutos."
    assert r.headers["retry-after"] == "900"


def test_con_cuatro_errores_todavia_se_puede_entrar(client):
    errar(client, 4)
    assert login(client, "rocio").status_code == 200


def test_la_espera_termina_a_los_15_minutos_y_los_intentos_no_la_alargan(
    client, reloj, argon2_falso
):
    errar(client, 5)
    reloj.ahora += 10 * MINUTO
    r = entrar(client)
    assert r.json()["detail"].endswith("en 5 minutos.") and r.headers["retry-after"] == "300"
    reloj.ahora += 4 * MINUTO + timedelta(seconds=30)
    r = entrar(client)
    assert r.json()["detail"].endswith("en 1 minuto.") and r.headers["retry-after"] == "30"
    assert len(argon2_falso) == 5  # durante la espera no se llega a verificar
    reloj.ahora += timedelta(seconds=30)
    assert entrar(client).status_code == 200


def test_la_espera_se_cuenta_desde_el_ultimo_error(client, reloj, argon2_falso):
    for _ in range(5):
        errar(client, 1)
        reloj.ahora += 3 * MINUTO
    # El primer error ya tiene 15 minutos, pero el quinto fue hace 3.
    assert entrar(client).headers["retry-after"] == str(12 * 60)


def test_al_terminar_la_espera_se_empieza_de_cero(client, reloj, argon2_falso):
    errar(client, 5)
    reloj.ahora += 15 * MINUTO
    errar(client, 4)
    assert entrar(client).status_code == 200


def test_los_errores_viejos_caducan(client, reloj, argon2_falso):
    errar(client, 4)
    reloj.ahora += 15 * MINUTO
    errar(client, 4)
    assert entrar(client).status_code == 200


def test_entrar_bien_borra_los_errores_del_usuario(client, argon2_falso):
    for _ in range(3):
        errar(client, 4)
        assert entrar(client).status_code == 200


def test_usuario_inexistente_se_comporta_igual(client, argon2_falso):
    def recorrido(usuario):
        respuestas = [entrar(client, usuario, "mal") for _ in range(7)]
        return [(r.status_code, r.json(), r.headers.get("retry-after")) for r in respuestas]

    real = recorrido("rocio")
    assert [r[0] for r in real] == [401] * 5 + [429] * 2
    assert recorrido("nadie") == real


def test_mayusculas_y_espacios_no_esquivan_el_limite(client, argon2_falso):
    for variante in ("rocio", "ROCIO", " rocio", "Rocio  ", "\trocio\n"):
        errar(client, 1, variante)
    assert entrar(client).status_code == 429


def test_textos_enormes_se_rechazan_sin_contarlos(client, argon2_falso):
    assert entrar(client, "u" * 201).status_code == 422
    assert entrar(client, "rocio", "p" * 1025).status_code == 422
    assert len(intentos._por_usuario) == 0 and argon2_falso == []


# ---------------------------------------------------------------- conexión


def test_otra_conexion_no_queda_bloqueada(client, produccion, argon2_falso):
    errar(client, 5, Fly_Client_IP="200.1.1.1")
    assert entrar(client, Fly_Client_IP="200.1.1.1").status_code == 429
    assert entrar(client, Fly_Client_IP="200.1.1.2").status_code == 200


def test_otro_usuario_de_la_misma_conexion_entra_hasta_los_20_errores(
    client, reloj, produccion, argon2_falso
):
    aca = {"Fly_Client_IP": "200.1.1.1"}
    for n in range(4):
        assert entrar(client, **aca).status_code == 200
        errar(client, 5, f"usuario{n}", **aca)
    r = entrar(client, **aca)
    assert r.status_code == 429 and r.headers["retry-after"] == "900"
    assert entrar(client, Fly_Client_IP="200.1.1.2").status_code == 200
    reloj.ahora += 15 * MINUTO
    assert entrar(client, **aca).status_code == 200


def test_entrar_bien_no_reinicia_el_contador_de_la_conexion(client, argon2_falso):
    for n in range(19):
        errar(client, 1, f"usuario{n}")
        assert entrar(client).status_code == 200
    errar(client, 1, "usuario19")
    assert entrar(client).status_code == 429


def test_intentar_durante_la_espera_no_suma_a_la_conexion(client, argon2_falso):
    errar(client, 5)
    for _ in range(30):
        assert entrar(client).status_code == 429
    errar(client, 1, "otra")


def test_x_forwarded_for_inventado_no_esquiva_el_limite(client, produccion, argon2_falso):
    for n in range(5):
        errar(client, 1, Fly_Client_IP="200.1.1.1", X_Forwarded_For=f"9.9.9.{n}")
    r = entrar(client, Fly_Client_IP="200.1.1.1", X_Forwarded_For="8.8.8.8")
    assert r.status_code == 429


def test_en_produccion_sin_la_cabecera_se_usa_la_conexion_directa(client, produccion, argon2_falso):
    errar(client, 5)
    assert entrar(client).status_code == 429
    assert entrar(client, Fly_Client_IP="200.1.1.1").status_code == 200


def test_en_desarrollo_se_ignora_la_cabecera(client, argon2_falso):
    for n in range(5):
        errar(client, 1, Fly_Client_IP=f"200.1.1.{n}")
    assert entrar(client, Fly_Client_IP="200.1.1.99").status_code == 429


def test_ipv6_se_agrupa_por_64(client, produccion, argon2_falso):
    for n in range(5):
        errar(client, 1, Fly_Client_IP=f"2800:810:1:2:{n}::1")
    assert entrar(client, Fly_Client_IP="2800:810:1:2:ffff::9").status_code == 429
    assert entrar(client, Fly_Client_IP="2800:810:1:3::1").status_code == 200


def test_ipv4_escrita_como_ipv6_no_se_agrupa(client, produccion, argon2_falso):
    errar(client, 5, Fly_Client_IP="::ffff:200.1.1.1")
    assert entrar(client, Fly_Client_IP="200.1.1.1").status_code == 429
    assert entrar(client, Fly_Client_IP="::ffff:200.1.1.2").status_code == 200


# ---------------------------------------------------------------- cambiar la contraseña


def cambiar(cliente, actual, **kwargs):
    cuerpo = {"actual": actual, "nueva": "nueva-clave-1"}
    return cliente.post("/api/auth/cambiar-password", json=cuerpo, **kwargs)


def test_cambiar_password_se_bloquea_a_los_cinco_errores(client, reloj, argon2_falso):
    for _ in range(5):
        assert cambiar(client, "mal").status_code == 422
    r = cambiar(client, PASSWORD_PRUEBA)
    assert r.status_code == 429
    assert r.json()["detail"] == "Demasiados intentos. Probá de nuevo en 15 minutos."
    assert r.headers["retry-after"] == "900"
    assert len(argon2_falso) == 5
    reloj.ahora += 15 * MINUTO
    assert cambiar(client, PASSWORD_PRUEBA).status_code == 200


def test_errores_desde_otra_conexion_no_impiden_cambiar_la_propia(
    client, monkeypatch, argon2_falso
):
    monkeypatch.setattr(get_settings(), "entorno", "produccion")
    ajena, propia = {"Fly-Client-IP": "203.0.113.9"}, {"Fly-Client-IP": "198.51.100.7"}
    for _ in range(5):
        cambiar(client, "mal", headers=ajena)
    assert cambiar(client, PASSWORD_PRUEBA, headers=ajena).status_code == 429
    assert cambiar(client, PASSWORD_PRUEBA, headers=propia).status_code == 200


def test_el_contador_del_cambio_es_aparte_del_login(client, argon2_falso):
    for _ in range(5):
        cambiar(client, "mal")
    assert entrar(client).status_code == 200
    intentos.reiniciar()
    errar(client, 5)
    assert cambiar(client, PASSWORD_PRUEBA).status_code == 200


def test_el_contador_del_cambio_es_por_usuario(client, base, argon2_falso):
    cabecera = crear_admin(client, base.empresa["id"])
    for _ in range(5):
        cambiar(client, "mal")
    assert cambiar(client, PASSWORD_PRUEBA, headers=cabecera).status_code == 200


def test_cambiarla_bien_borra_los_errores(client, argon2_falso):
    for _ in range(4):
        cambiar(client, "mal")
    nuevo = cambiar(client, PASSWORD_PRUEBA).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {nuevo}"
    for _ in range(4):
        assert cambiar(client, "mal").status_code == 422
    assert cambiar(client, PASSWORD_PRUEBA).status_code == 200


# ---------------------------------------------------------------- simultáneos y memoria


def test_el_intento_se_cuenta_antes_de_verificar(client, monkeypatch):
    errar(client, 4)

    def verificar(_password, _hash):
        # Mientras se verifica el quinto, un sexto simultáneo ya no pasa.
        with pytest.raises(DemasiadosIntentos):
            intentos.empezar_login("rocio", "testclient", AHORA_INICIAL)
        return True

    monkeypatch.setattr(auth, "verificar_password", verificar)
    assert entrar(client).status_code == 200
    # El quinto estaba bien: se descontó y no queda nadie esperando.
    intentos.empezar_login("rocio", "testclient", AHORA_INICIAL)


@pytest.mark.parametrize(
    ("empezar", "maximo"),
    [
        (lambda n: intentos.empezar_login("rocio", "1.1.1.1", AHORA_INICIAL), 5),
        (lambda n: intentos.empezar_login(f"u{n}", "1.1.1.1", AHORA_INICIAL), 20),
        (lambda n: intentos.empezar_cambio_password(1, "1.1.1.1", AHORA_INICIAL), 5),
    ],
)
def test_pedidos_simultaneos_no_pasan_el_limite(empezar, maximo):
    hilos = 40
    largada = Barrier(hilos)

    def probar(n):
        largada.wait()
        try:
            empezar(n)
        except DemasiadosIntentos:
            return False
        return True

    with ThreadPoolExecutor(hilos) as grupo:
        assert sum(grupo.map(probar, range(hilos))) == maximo


def test_la_memoria_tiene_tope_y_conserva_a_los_que_esperan():
    contador = Contador(maximo=2, tope_de_claves=50)
    contador.sumar("bloqueada", AHORA_INICIAL)
    contador.sumar("bloqueada", AHORA_INICIAL)
    for n in range(500):
        contador.sumar(n, AHORA_INICIAL + timedelta(seconds=n))
        assert len(contador) <= 50
    ahora = AHORA_INICIAL + timedelta(seconds=500)
    assert contador.falta("bloqueada", ahora) is not None


def test_la_memoria_no_pasa_el_tope_aunque_todas_esperen():
    contador = Contador(maximo=1, tope_de_claves=50)
    for n in range(200):
        contador.sumar(n, AHORA_INICIAL)
        assert len(contador) <= 50


def test_lo_vencido_se_limpia_solo():
    contador = Contador(maximo=5, tope_de_claves=1000)
    for n in range(100):
        contador.sumar(n, AHORA_INICIAL)
    contador.sumar("nueva", AHORA_INICIAL + 15 * MINUTO)
    assert len(contador) == 1


def test_descontar_algo_que_ya_se_limpio_no_falla():
    contador = Contador(maximo=5)
    contador.restar("nadie", AHORA_INICIAL)
    assert len(contador) == 0


# ---------------------------------------------------------------- Argon2 de a una


@pytest.fixture
def cola_llena():
    """Ocupa todos los lugares, como si hubiera muchos ingresos a la vez."""
    lugares = 1 + seguridad.MAXIMO_EN_ESPERA
    for _ in range(lugares):
        assert seguridad._lugares.acquire(blocking=False)
    yield
    for _ in range(lugares):
        seguridad._lugares.release()


def test_las_passwords_se_verifican_de_a_una(monkeypatch):
    activas, maximo, candado = 0, 0, Lock()

    class HasherLento:
        def verify(self, password, password_hash):
            nonlocal activas, maximo
            with candado:
                activas += 1
                maximo = max(maximo, activas)
            sleep(0.02)
            with candado:
                activas -= 1
            return True

    monkeypatch.setattr(seguridad, "_hasher", HasherLento())
    hilos = 30
    largada = Barrier(hilos)

    def probar(_):
        largada.wait()
        try:
            return seguridad.verificar_password("x", "hash")
        except seguridad.ServidorOcupado:
            return None

    with ThreadPoolExecutor(hilos) as grupo:
        resultados = list(grupo.map(probar, range(hilos)))
    assert maximo == 1
    assert resultados.count(True) >= 1 + seguridad.MAXIMO_EN_ESPERA
    assert None in resultados  # el resto no espera: recibe el 503
    assert seguridad.verificar_password("x", "hash")  # los lugares se liberaron


def test_si_el_turno_tarda_mucho_responde_ocupado(monkeypatch):
    monkeypatch.setattr(seguridad, "ESPERA_MAXIMA_SEGUNDOS", 0.01)
    with seguridad._turno, pytest.raises(seguridad.ServidorOcupado):
        seguridad.hashear_password("clave-de-prueba")
    assert seguridad.hashear_password("clave-de-prueba")


def test_ocupado_no_cuenta_como_error(client, cola_llena):
    for _ in range(25):
        r = entrar(client, password="mal")
        assert r.status_code == 503
        assert "unos segundos" in r.json()["detail"] and r.headers["retry-after"] == "5"
        assert cambiar(client, "mal").status_code == 503
    assert not intentos._por_usuario and not intentos._por_conexion
    assert not intentos._cambio_password


def test_ocupado_no_cambia_nada_a_medias(client, base, cola_llena):
    admin = client.get("/api/usuarios").json()[0]
    r = client.patch(f"/api/usuarios/{admin['id']}", json={"password": "otra-clave-1"})
    assert r.status_code == 503
    assert client.get("/api/auth/yo").status_code == 200  # la sesión sigue
