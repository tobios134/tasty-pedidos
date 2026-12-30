"""Pedidos: la semana del empleado, el cierre y la gestión de Tasty."""

from datetime import datetime

import pytest

from tests.conftest import token

DESPUES_DEL_CIERRE_DEL_MIERCOLES = datetime(2026, 12, 15, 20, 0)  # martes 17:00 ART


def pedir(client, empleado, fecha_id, **cuerpo):
    return client.put(f"/api/mi/pedidos/{fecha_id}", json=cuerpo, headers=token(empleado))


# ---------------------------------------------------------------- acceso


def test_sin_token_o_con_token_invalido(client, base):
    assert client.get("/api/mi/semana").status_code == 401
    r = client.get("/api/mi/semana", headers={"X-Empleado-Token": "inventado"})
    assert r.status_code == 401


def test_fecha_de_otra_empresa_no_existe_para_el_empleado(client, base):
    fe = base.abrir("2026-12-16", empresa=base.otra_empresa)
    assert pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"]).status_code == 404


# ---------------------------------------------------------------- semana


def test_semana_de_lunes_a_viernes(client, base):
    base.abrir("2026-12-14")
    miercoles = base.abrir("2026-12-16")
    pedir(client, base.ana, miercoles["id"], plato_id=base.tarta["id"])

    r = client.get("/api/mi/semana?dia=2026-12-17", headers=token(base.ana))
    assert r.status_code == 200
    semana = r.json()
    assert semana["empleado"] == "Ana" and semana["empresa"] == "ACME"
    dias = semana["dias"]
    assert [d["fecha"] for d in dias] == [f"2026-12-{d}" for d in range(14, 19)]
    assert [d["fecha_entrega"] is not None for d in dias] == [True, False, True, False, False]
    assert [d["abierto"] for d in dias] == [True, False, True, False, False]
    assert dias[2]["pedido"]["plato"] == "Tarta de verdura"
    assert dias[0]["pedido"] is None


def test_semana_por_defecto_es_la_actual(client, base):
    dias = client.get("/api/mi/semana", headers=token(base.ana)).json()["dias"]
    assert dias[0]["fecha"] == "2026-12-07"  # lunes de la semana del jueves 10


def test_la_semana_marca_los_feriados(client, base):
    client.post("/api/feriados", json={"fecha": "2026-12-08", "descripcion": "Inmaculada"})
    client.post("/api/feriados", json={"fecha": "2026-12-25"})  # sin descripción
    semana_8 = client.get("/api/mi/semana?dia=2026-12-08", headers=token(base.ana)).json()
    assert [d["feriado"] for d in semana_8["dias"]] == [None, "Inmaculada", None, None, None]
    semana_25 = client.get("/api/mi/semana?dia=2026-12-25", headers=token(base.ana)).json()
    assert semana_25["dias"][4]["feriado"] == "Feriado"


def test_la_semana_no_muestra_pedidos_cancelados_ni_de_otros(client, base):
    fe = base.abrir("2026-12-16")
    pedir(client, base.beto, fe["id"], plato_id=base.tarta["id"])
    pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"])
    client.delete(f"/api/mi/pedidos/{fe['id']}", headers=token(base.ana))
    dias = client.get("/api/mi/semana?dia=2026-12-16", headers=token(base.ana)).json()["dias"]
    assert dias[2]["pedido"] is None


# ---------------------------------------------------------------- guarnición por defecto


def test_sin_indicar_guarnicion_se_usa_la_del_plato(client, base):
    fe = base.abrir("2026-12-16")
    r = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"])
    assert r.status_code == 201
    assert r.json()["guarnicion"] == "Puré de calabaza"
    assert r.json()["estado"] == "confirmado"
    assert r.json()["creado_por"] == "empleado"


def test_se_puede_cambiar_la_guarnicion(client, base):
    fe = base.abrir("2026-12-16")
    r = pedir(
        client, base.ana, fe["id"], plato_id=base.milanesa["id"], guarnicion_id=base.ensalada["id"]
    )
    assert r.json()["guarnicion"] == "Ensalada"


def test_se_puede_pedir_sin_guarnicion(client, base):
    fe = base.abrir("2026-12-16")
    r = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"], guarnicion_id=None)
    assert r.json()["guarnicion_id"] is None


def test_plato_sin_default_queda_sin_guarnicion(client, base):
    fe = base.abrir("2026-12-16")
    assert pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"]).json()["guarnicion"] is None


def test_solo_opciones_del_menu_del_dia(client, base):
    fe = base.abrir("2026-12-16")
    fuera_de_menu = client.post("/api/platos", json={"nombre": "Bife"}).json()
    assert pedir(client, base.ana, fe["id"], plato_id=fuera_de_menu["id"]).status_code == 422
    # Todas las guarniciones activas se ofrecen; una pausada no.
    client.patch(f"/api/guarniciones/{base.arroz['id']}", json={"activa": False})
    r = pedir(
        client, base.ana, fe["id"], plato_id=base.milanesa["id"], guarnicion_id=base.arroz["id"]
    )
    assert r.status_code == 422


# ---------------------------------------------------------------- modificar, cancelar y cierre


def test_volver_a_pedir_modifica_el_mismo_pedido(client, base):
    fe = base.abrir("2026-12-16")
    primero = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"]).json()
    r = pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"])
    assert r.status_code == 200
    assert r.json()["id"] == primero["id"]
    assert r.json()["plato"] == "Tarta de verdura"


def test_comentario_para_la_cocina(client, base):
    fe = base.abrir("2026-12-16")
    r = pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"], comentario=" Sin aceto ")
    assert r.status_code == 201
    assert r.json()["comentario"] == "Sin aceto"

    # Si no se manda, queda el que estaba; vacío lo borra.
    r = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"])
    assert r.json()["comentario"] == "Sin aceto"
    r = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"], comentario="   ")
    assert r.json()["comentario"] is None

    largo = pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"], comentario="x" * 201)
    assert largo.status_code == 422


def test_tasty_carga_un_pedido_con_comentario(client, base):
    fe = base.abrir("2026-12-16")
    url = f"/api/fechas/{fe['id']}/pedidos/{base.ana['id']}"
    r = client.put(url, json={"plato_id": base.tarta["id"], "comentario": "Sin cebolla"})
    assert r.json()["comentario"] == "Sin cebolla"
    lista = client.get("/api/pedidos?desde=2026-12-16&hasta=2026-12-16").json()
    assert [p["comentario"] for p in lista] == ["Sin cebolla"]


def test_cancelar_y_volver_a_pedir(client, base):
    fe = base.abrir("2026-12-16")
    primero = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"]).json()
    r = client.delete(f"/api/mi/pedidos/{fe['id']}", headers=token(base.ana))
    assert r.json()["estado"] == "cancelado"
    nuevo = pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"])
    assert nuevo.status_code == 201
    assert nuevo.json()["id"] != primero["id"]


def test_cancelar_sin_pedido(client, base):
    fe = base.abrir("2026-12-16")
    assert client.delete(f"/api/mi/pedidos/{fe['id']}", headers=token(base.ana)).status_code == 404


def test_despues_del_cierre_el_empleado_no_puede_pedir_ni_cancelar(client, base, reloj):
    fe = base.abrir("2026-12-16")
    pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"])
    reloj.ahora = DESPUES_DEL_CIERRE_DEL_MIERCOLES

    r = pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"])
    assert r.status_code == 422
    assert "WhatsApp" in r.json()["detail"]
    assert client.delete(f"/api/mi/pedidos/{fe['id']}", headers=token(base.ana)).status_code == 422
    assert pedir(client, base.beto, fe["id"], plato_id=base.tarta["id"]).status_code == 422


def test_un_minuto_antes_del_cierre_todavia_se_puede(client, base, reloj):
    fe = base.abrir("2026-12-16")
    reloj.ahora = datetime(2026, 12, 15, 19, 59)
    assert pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"]).status_code == 201


# ---------------------------------------------------------------- platos y guarniciones pausados


def pausar(client, que, id_):
    campo = "activo" if que == "platos" else "activa"
    assert client.patch(f"/api/{que}/{id_}", json={campo: False}).status_code == 200


@pytest.fixture(params=["empleado", "tasty"])
def guardar(request, client, base):
    """Guarda el pedido de Ana por cada uno de los dos caminos."""

    def _guardar(fecha_id, **cuerpo):
        if request.param == "empleado":
            return pedir(client, base.ana, fecha_id, **cuerpo)
        return client.put(f"/api/fechas/{fecha_id}/pedidos/{base.ana['id']}", json=cuerpo)

    return _guardar


def test_conserva_su_plato_pausado_y_cambia_lo_demas(client, base, guardar):
    fe = base.abrir("2026-12-15")
    pedido = guardar(fe["id"], plato_id=base.tarta["id"]).json()
    pausar(client, "platos", base.tarta["id"])

    r = guardar(
        fe["id"],
        plato_id=base.tarta["id"],
        guarnicion_id=base.ensalada["id"],
        comentario="Sin sal",
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == pedido["id"]
    assert (r.json()["plato"], r.json()["guarnicion"], r.json()["comentario"]) == (
        "Tarta de verdura",
        "Ensalada",
        "Sin sal",
    )


def test_conserva_su_guarnicion_pausada_y_cambia_lo_demas(client, base, guardar):
    fe = base.abrir("2026-12-15")
    arroz = base.arroz["id"]
    guardar(fe["id"], plato_id=base.milanesa["id"], guarnicion_id=arroz)
    pausar(client, "guarniciones", arroz)

    r = guardar(fe["id"], plato_id=base.milanesa["id"], guarnicion_id=arroz, comentario="Sin sal")
    assert r.status_code == 200, r.text
    assert (r.json()["guarnicion"], r.json()["comentario"]) == ("Arroz", "Sin sal")
    # También si cambia de plato.
    r = guardar(fe["id"], plato_id=base.tarta["id"], guarnicion_id=arroz)
    assert r.status_code == 200, r.text
    assert (r.json()["plato"], r.json()["guarnicion"]) == ("Tarta de verdura", "Arroz")


def test_sin_indicar_guarnicion_no_se_usa_la_del_plato_si_esta_pausada(client, base, guardar):
    fe = base.abrir("2026-12-15")
    guardar(fe["id"], plato_id=base.milanesa["id"])
    pausar(client, "guarniciones", base.pure["id"])
    r = guardar(fe["id"], plato_id=base.milanesa["id"])
    assert r.status_code == 200
    assert r.json()["guarnicion"] is None


def test_no_se_elige_un_pausado_que_no_es_el_del_pedido(client, base, guardar):
    fe = base.abrir("2026-12-15")
    # El pedido de otra persona no habilita nada.
    pedir(client, base.beto, fe["id"], plato_id=base.tarta["id"], guarnicion_id=base.arroz["id"])
    pausar(client, "platos", base.tarta["id"])
    pausar(client, "guarniciones", base.arroz["id"])
    assert guardar(fe["id"], plato_id=base.tarta["id"]).status_code == 422
    milanesa = base.milanesa["id"]
    assert guardar(fe["id"], plato_id=milanesa).status_code == 201
    assert guardar(fe["id"], plato_id=base.tarta["id"]).status_code == 422
    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=base.arroz["id"])
    assert r.status_code == 422


@pytest.mark.parametrize("soltar", ["cancelar", "cambiar"])
def test_no_se_vuelve_a_pedir_un_pausado_que_se_dejo(client, base, guardar, soltar):
    fe = base.abrir("2026-12-15")
    tarta, arroz = base.tarta["id"], base.arroz["id"]
    pedido = guardar(fe["id"], plato_id=tarta, guarnicion_id=arroz).json()
    pausar(client, "platos", tarta)
    pausar(client, "guarniciones", arroz)
    if soltar == "cancelar":
        assert client.post(f"/api/pedidos/{pedido['id']}/cancelar").status_code == 200
    else:
        r = guardar(fe["id"], plato_id=base.milanesa["id"], guarnicion_id=None)
        assert r.status_code == 200

    assert guardar(fe["id"], plato_id=tarta, guarnicion_id=None).status_code == 422
    r = guardar(fe["id"], plato_id=base.milanesa["id"], guarnicion_id=arroz)
    assert r.status_code == 422


def test_el_pedido_de_un_dia_no_habilita_el_pausado_en_otro(client, base, guardar):
    martes, miercoles = base.abrir("2026-12-15"), base.abrir("2026-12-16")
    guardar(martes["id"], plato_id=base.tarta["id"])
    pausar(client, "platos", base.tarta["id"])
    assert guardar(miercoles["id"], plato_id=base.tarta["id"]).status_code == 422


def test_con_plato_pausado_el_cierre_vale_solo_para_el_empleado(client, base, reloj):
    fe = base.abrir("2026-12-16")
    pedir(client, base.ana, fe["id"], plato_id=base.tarta["id"])
    pausar(client, "platos", base.tarta["id"])
    reloj.ahora = DESPUES_DEL_CIERRE_DEL_MIERCOLES
    cuerpo = {"plato_id": base.tarta["id"], "comentario": "Sin sal"}
    r = pedir(client, base.ana, fe["id"], **cuerpo)
    assert r.status_code == 422
    assert "WhatsApp" in r.json()["detail"]
    r = client.put(f"/api/fechas/{fe['id']}/pedidos/{base.ana['id']}", json=cuerpo)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- platos que no llevan guarnición


def marcar_sin_guarnicion(client, plato):
    r = client.patch(f"/api/platos/{plato['id']}", json={"lleva_guarnicion": False})
    assert r.status_code == 200, r.text


def test_plato_que_no_lleva_guarnicion_se_pide_solo(client, base, guardar):
    fe = base.abrir("2026-12-15")
    milanesa = base.milanesa["id"]
    marcar_sin_guarnicion(client, base.milanesa)

    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=base.ensalada["id"])
    assert r.status_code == 422
    assert r.json()["detail"] == "Ese plato no lleva guarnición"

    r = guardar(fe["id"], plato_id=milanesa)
    assert r.status_code == 201, r.text
    assert (r.json()["guarnicion_id"], r.json()["lleva_guarnicion"]) == (None, False)
    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=None, comentario="Sin sal")
    assert r.status_code == 200, r.text
    assert (r.json()["guarnicion_id"], r.json()["comentario"]) == (None, "Sin sal")
    # Ya con pedido, tampoco se le puede sumar una.
    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=base.ensalada["id"])
    assert r.status_code == 422


@pytest.mark.parametrize("pausada", [False, True])
def test_conserva_la_guarnicion_si_el_plato_se_marco_despues(client, base, guardar, pausada):
    fe = base.abrir("2026-12-15")
    milanesa, arroz = base.milanesa["id"], base.arroz["id"]
    guardar(fe["id"], plato_id=milanesa, guarnicion_id=arroz)
    marcar_sin_guarnicion(client, base.milanesa)
    if pausada:
        pausar(client, "guarniciones", arroz)

    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=arroz, comentario="Sin sal")
    assert r.status_code == 200, r.text
    assert (r.json()["guarnicion"], r.json()["comentario"]) == ("Arroz", "Sin sal")
    assert r.json()["lleva_guarnicion"] is False
    # Otra guarnición no; y si la suelta, no la recupera.
    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=base.ensalada["id"])
    assert r.status_code == 422
    assert guardar(fe["id"], plato_id=milanesa).json()["guarnicion"] is None
    r = guardar(fe["id"], plato_id=milanesa, guarnicion_id=arroz)
    assert r.status_code == 422
    assert r.json()["detail"] == "Ese plato no lleva guarnición"


def test_no_arrastra_la_guarnicion_a_un_plato_que_no_la_lleva(client, base, guardar):
    fe = base.abrir("2026-12-15")
    arroz = base.arroz["id"]
    guardar(fe["id"], plato_id=base.tarta["id"], guarnicion_id=arroz)
    marcar_sin_guarnicion(client, base.milanesa)

    r = guardar(fe["id"], plato_id=base.milanesa["id"], guarnicion_id=arroz)
    assert r.status_code == 422
    assert r.json()["detail"] == "Ese plato no lleva guarnición"
    r = guardar(fe["id"], plato_id=base.milanesa["id"])
    assert r.status_code == 200, r.text
    assert r.json()["guarnicion"] is None


def test_un_pedido_cancelado_no_habilita_la_guarnicion(client, base, guardar):
    fe = base.abrir("2026-12-15")
    cuerpo = {"plato_id": base.tarta["id"], "guarnicion_id": base.arroz["id"]}
    pedido = guardar(fe["id"], **cuerpo).json()
    marcar_sin_guarnicion(client, base.tarta)
    client.post(f"/api/pedidos/{pedido['id']}/cancelar")
    assert guardar(fe["id"], **cuerpo).status_code == 422


def test_marcar_el_plato_no_cambia_los_pedidos_hechos(client, base, guardar):
    fe = base.abrir("2026-12-15")
    pedido = guardar(fe["id"], plato_id=base.milanesa["id"]).json()
    assert (pedido["guarnicion"], pedido["lleva_guarnicion"]) == ("Puré de calabaza", True)
    marcar_sin_guarnicion(client, base.milanesa)
    esperado = pedido | {"lleva_guarnicion": False}
    assert client.get("/api/pedidos").json() == [esperado]

    # La semana del empleado trae el dato aunque el plato pausado ya no esté en el menú.
    pausar(client, "platos", base.milanesa["id"])
    dias = client.get("/api/mi/semana?dia=2026-12-15", headers=token(base.ana)).json()["dias"]
    assert dias[1]["pedido"] == esperado
    assert base.milanesa["id"] not in [p["id"] for p in dias[1]["menu"]["fijos"]]


def test_el_menu_indica_que_plato_no_lleva_guarnicion(client, base):
    base.abrir("2026-12-15")
    marcar_sin_guarnicion(client, base.milanesa)
    dias = client.get("/api/mi/semana?dia=2026-12-15", headers=token(base.ana)).json()["dias"]
    fijos = {p["nombre"]: p["lleva_guarnicion"] for p in dias[1]["menu"]["fijos"]}
    assert fijos == {"Milanesa napolitana": False, "Tarta de verdura": True}


# ---------------------------------------------------------------- Tasty


def test_tasty_carga_y_cambia_pedidos_despues_del_cierre(client, base, reloj):
    fe = base.abrir("2026-12-16")
    reloj.ahora = DESPUES_DEL_CIERRE_DEL_MIERCOLES
    url = f"/api/fechas/{fe['id']}/pedidos/{base.ana['id']}"

    r = client.put(url, json={"plato_id": base.milanesa["id"]})
    assert r.status_code == 201
    assert r.json()["creado_por"] == "tasty"
    assert r.json()["guarnicion"] == "Puré de calabaza"

    r = client.put(url, json={"plato_id": base.tarta["id"]})
    assert r.status_code == 200
    assert client.post(f"/api/pedidos/{r.json()['id']}/cancelar").json()["estado"] == "cancelado"


def test_tasty_no_carga_pedido_para_empleado_de_otra_empresa(client, base):
    fe = base.abrir("2026-12-16")
    r = client.put(f"/api/fechas/{fe['id']}/pedidos/{base.zoe['id']}", json={"plato_id": 1})
    assert r.status_code == 422


def test_tasty_no_carga_pedido_para_empleado_de_baja(client, base):
    fe = base.abrir("2026-12-16")
    client.patch(f"/api/empleados/{base.beto['id']}", json={"activo": False})
    r = client.put(
        f"/api/fechas/{fe['id']}/pedidos/{base.beto['id']}", json={"plato_id": base.tarta["id"]}
    )
    assert r.status_code == 422


def test_entregar_individual_y_transiciones_invalidas(client, base):
    fe = base.abrir("2026-12-16")
    pedido = pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"]).json()

    r = client.post(f"/api/pedidos/{pedido['id']}/entregar")
    assert r.json()["estado"] == "entregado"
    assert client.post(f"/api/pedidos/{pedido['id']}/entregar").status_code == 409
    assert client.post(f"/api/pedidos/{pedido['id']}/cancelar").status_code == 409
    # Un pedido entregado no se modifica, ni siquiera por Tasty.
    r = client.put(
        f"/api/fechas/{fe['id']}/pedidos/{base.ana['id']}", json={"plato_id": base.tarta["id"]}
    )
    assert r.status_code == 409


def test_entregar_todos_los_de_una_fecha(client, base):
    fe = base.abrir("2026-12-16")
    pedir(client, base.ana, fe["id"], plato_id=base.milanesa["id"])
    pedir(client, base.beto, fe["id"], plato_id=base.tarta["id"])
    client.delete(f"/api/mi/pedidos/{fe['id']}", headers=token(base.beto))

    assert client.post(f"/api/fechas/{fe['id']}/entregar").json() == {"entregados": 1}
    estados = {p["empleado"]: p["estado"] for p in client.get("/api/pedidos").json()}
    assert estados == {"Ana": "entregado", "Beto": "cancelado"}


def test_listar_pedidos_con_filtros(client, base):
    miercoles = base.abrir("2026-12-16")
    jueves = base.abrir("2026-12-17")
    otra = base.abrir("2026-12-16", empresa=base.otra_empresa)
    pedir(client, base.beto, miercoles["id"], plato_id=base.tarta["id"])
    pedir(client, base.ana, miercoles["id"], plato_id=base.milanesa["id"])
    pedir(client, base.ana, jueves["id"], plato_id=base.milanesa["id"])
    pedir(client, base.zoe, otra["id"], plato_id=base.milanesa["id"])

    todos = client.get("/api/pedidos").json()
    assert len(todos) == 4

    del_miercoles = client.get(
        f"/api/pedidos?fecha=2026-12-16&empresa_id={base.empresa['id']}"
    ).json()
    assert [p["empleado"] for p in del_miercoles] == ["Ana", "Beto"]  # ordenado por nombre

    client.post(f"/api/pedidos/{del_miercoles[0]['id']}/entregar")
    entregados = client.get("/api/pedidos?estado=entregado").json()
    assert [(p["empleado"], p["fecha"]) for p in entregados] == [("Ana", "2026-12-16")]


def test_pedido_inexistente(client):
    assert client.post("/api/pedidos/999/entregar").status_code == 404
