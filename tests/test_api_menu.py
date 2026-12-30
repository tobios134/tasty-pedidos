"""Menú común: fijos de la semana, especiales del día y lo que ve el empleado."""

from tests.conftest import crear_admin, token

SEMANA = "/api/menu/semanas"


def ids(platos):
    return [p["id"] for p in platos]


def nuevo_plato(client, nombre, **extra):
    r = client.post("/api/platos", json={"nombre": nombre} | extra)
    assert r.status_code == 201, r.text
    return r.json()


def test_plato_con_descripcion(client):
    p = nuevo_plato(client, "Pollo al verdeo", descripcion="Con salsa de crema", tipo="Clásico")
    assert p["descripcion"] == "Con salsa de crema"
    r = client.patch(f"/api/platos/{p['id']}", json={"descripcion": None})
    assert r.json()["descripcion"] is None


def test_ver_semana_con_sus_fijos_y_dias(client, base):
    s = client.get(f"{SEMANA}/2026-12-16").json()  # cualquier día de la semana
    assert s["lunes"] == "2026-12-14"
    assert ids(s["fijos"]) == [base.milanesa["id"], base.tarta["id"]]  # ordenados por nombre
    assert [d["fecha"] for d in s["dias"]] == [f"2026-12-{d}" for d in range(14, 19)]
    assert s["dias"][0]["cierre"] == "2026-12-11T17:00:00-03:00"
    assert all(d["especiales"] == [] and d["entregas"] == [] for d in s["dias"])


def test_semana_nueva_copia_los_fijos_de_la_anterior(client, base):
    s = client.get(f"{SEMANA}/2026-12-21").json()
    assert ids(s["fijos"]) == [base.milanesa["id"], base.tarta["id"]]
    # Cambiar la nueva no toca la anterior.
    client.put(f"{SEMANA}/2026-12-21/fijos", json={"plato_ids": [base.tarta["id"]]})
    assert ids(client.get(f"{SEMANA}/2026-12-14").json()["fijos"]) == [
        base.milanesa["id"],
        base.tarta["id"],
    ]
    # La siguiente parte de la última armada.
    assert ids(client.get(f"{SEMANA}/2026-12-28").json()["fijos"]) == [base.tarta["id"]]


def test_semana_sin_antecedentes_arranca_vacia(client, base):
    assert client.get(f"{SEMANA}/2026-11-30").json()["fijos"] == []


def test_fijos_con_plato_pausado_o_inexistente(client, base):
    # Pausado y fuera del menú: no se puede sumar (si ya estaba, se conserva; ver más abajo).
    sopa = client.post("/api/platos", json={"nombre": "Sopa", "activo": False}).json()["id"]
    r = client.put(f"{SEMANA}/2026-12-14/fijos", json={"plato_ids": [base.tarta["id"], sopa]})
    assert r.status_code == 422
    assert "pausado" in r.json()["detail"]
    r = client.put(f"{SEMANA}/2026-12-14/fijos", json={"plato_ids": [999]})
    assert r.status_code == 404


def test_especiales_se_suman_solo_ese_dia(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    r = client.put("/api/menu/dias/2026-12-16/especiales", json={"plato_ids": [bife["id"]]})
    assert r.status_code == 200
    assert ids(r.json()) == [bife["id"]]

    miercoles = client.get("/api/menu/dias/2026-12-16").json()
    assert ids(miercoles["especiales"]) == [bife["id"]]
    assert ids(miercoles["fijos"]) == [base.milanesa["id"], base.tarta["id"]]
    assert {g["nombre"] for g in miercoles["guarniciones"]} == {
        "Arroz",
        "Ensalada",
        "Puré de calabaza",
    }
    assert client.get("/api/menu/dias/2026-12-17").json()["especiales"] == []

    s = client.get(f"{SEMANA}/2026-12-14").json()
    assert ids(s["dias"][2]["especiales"]) == [bife["id"]]


def test_un_fijo_marcado_especial_no_se_repite(client, base):
    client.put("/api/menu/dias/2026-12-16/especiales", json={"plato_ids": [base.tarta["id"]]})
    dia = client.get("/api/menu/dias/2026-12-16").json()
    assert ids(dia["especiales"]) == [base.tarta["id"]]
    assert ids(dia["fijos"]) == [base.milanesa["id"]]


def test_especiales_solo_en_dias_habiles(client, base):
    url = "/api/menu/dias/{}/especiales"
    cuerpo = {"plato_ids": [base.tarta["id"]]}
    assert client.put(url.format("2026-12-19"), json=cuerpo).status_code == 422
    client.post("/api/feriados", json={"fecha": "2026-12-25", "descripcion": "Navidad"})
    assert client.put(url.format("2026-12-25"), json=cuerpo).status_code == 422
    s = client.get(f"{SEMANA}/2026-12-21").json()
    assert s["dias"][4]["feriado"] == "Navidad"


def test_platos_y_guarniciones_pausados_no_se_ofrecen(client, base):
    client.patch(f"/api/platos/{base.tarta['id']}", json={"activo": False})
    client.patch(f"/api/guarniciones/{base.arroz['id']}", json={"activa": False})
    dia = client.get("/api/menu/dias/2026-12-16").json()
    assert ids(dia["fijos"]) == [base.milanesa["id"]]
    assert "Arroz" not in {g["nombre"] for g in dia["guarniciones"]}


def test_no_se_saca_del_menu_un_plato_ya_pedido(client, base):
    fe = base.abrir("2026-12-16")
    client.put(
        f"/api/mi/pedidos/{fe['id']}", json={"plato_id": base.tarta["id"]}, headers=token(base.ana)
    )
    r = client.put(f"{SEMANA}/2026-12-14/fijos", json={"plato_ids": [base.milanesa["id"]]})
    assert r.status_code == 409
    assert "Tarta de verdura" in r.json()["detail"]
    # El menú quedó como estaba.
    fijos = client.get(f"{SEMANA}/2026-12-14").json()["fijos"]
    assert ids(fijos) == [base.milanesa["id"], base.tarta["id"]]


def test_no_se_saca_un_especial_ya_pedido(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    url = "/api/menu/dias/2026-12-16/especiales"
    client.put(url, json={"plato_ids": [bife["id"]]})
    fe = base.abrir("2026-12-16")
    client.put(
        f"/api/mi/pedidos/{fe['id']}", json={"plato_id": bife["id"]}, headers=token(base.ana)
    )
    assert client.put(url, json={"plato_ids": []}).status_code == 409
    assert ids(client.get("/api/menu/dias/2026-12-16").json()["especiales"]) == [bife["id"]]


def test_un_pedido_con_plato_pausado_no_traba_el_menu(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    fe = base.abrir("2026-12-15")
    url_pedido = f"/api/mi/pedidos/{fe['id']}"
    client.put(url_pedido, json={"plato_id": base.tarta["id"]}, headers=token(base.ana))
    client.patch(f"/api/platos/{base.tarta['id']}", json={"activo": False})

    r = client.put("/api/menu/dias/2026-12-15/especiales", json={"plato_ids": [bife["id"]]})
    assert r.status_code == 200, r.text
    r = client.put(f"{SEMANA}/2026-12-14/fijos", json={"plato_ids": [base.milanesa["id"]]})
    assert r.status_code == 200, r.text
    # Ya fuera de los fijos, Ana conserva su pedido y lo puede ajustar.
    r = client.put(
        url_pedido,
        json={"plato_id": base.tarta["id"], "comentario": "Sin sal"},
        headers=token(base.ana),
    )
    assert r.status_code == 200, r.text


def test_un_especial_pausado_con_pedidos_se_puede_sacar(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    url = "/api/menu/dias/2026-12-15/especiales"
    client.put(url, json={"plato_ids": [bife["id"]]})
    fe = base.abrir("2026-12-15")
    client.put(
        f"/api/mi/pedidos/{fe['id']}", json={"plato_id": bife["id"]}, headers=token(base.ana)
    )
    client.patch(f"/api/platos/{bife['id']}", json={"activo": False})
    r = client.put(url, json={"plato_ids": []})
    assert r.status_code == 200, r.text


def test_un_plato_reactivado_fuera_del_menu_no_traba_otros_cambios(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    milanesa, tarta = base.milanesa["id"], base.tarta["id"]
    fijos, especiales = f"{SEMANA}/2026-12-14/fijos", "/api/menu/dias/2026-12-15/especiales"
    fe = base.abrir("2026-12-15")
    url_pedido = f"/api/mi/pedidos/{fe['id']}"
    client.put(url_pedido, json={"plato_id": tarta}, headers=token(base.ana))
    client.patch(f"/api/platos/{tarta}", json={"activo": False})
    client.put(fijos, json={"plato_ids": [milanesa]})
    client.patch(f"/api/platos/{tarta}", json={"activo": True})

    r = client.put(especiales, json={"plato_ids": [bife["id"]]})
    assert r.status_code == 200, r.text
    r = client.put(fijos, json={"plato_ids": [milanesa, bife["id"]]})
    assert r.status_code == 200, r.text
    # Ana conserva su plato; Beto no lo puede elegir porque no está en el menú.
    r = client.put(url_pedido, json={"plato_id": tarta}, headers=token(base.ana))
    assert r.status_code == 200, r.text
    r = client.put(url_pedido, json={"plato_id": tarta}, headers=token(base.beto))
    assert r.status_code == 422
    # Si vuelve al menú, no se puede sacar mientras tenga pedidos.
    assert client.put(fijos, json={"plato_ids": [milanesa, tarta]}).status_code == 200
    r = client.put(fijos, json={"plato_ids": [milanesa]})
    assert r.status_code == 409
    assert "Tarta de verdura" in r.json()["detail"]


def test_un_plato_pedido_puede_pasar_de_fijo_a_especial(client, base):
    milanesa, tarta = base.milanesa["id"], base.tarta["id"]
    fijos, especiales = f"{SEMANA}/2026-12-14/fijos", "/api/menu/dias/2026-12-15/especiales"
    fe = base.abrir("2026-12-15")
    client.put(f"/api/mi/pedidos/{fe['id']}", json={"plato_id": tarta}, headers=token(base.ana))
    assert client.put(especiales, json={"plato_ids": [tarta]}).status_code == 200
    assert client.put(fijos, json={"plato_ids": [milanesa]}).status_code == 200
    # Ahora está solo como especial: sacarlo de ahí sí lo quita del menú.
    assert client.put(especiales, json={"plato_ids": []}).status_code == 409


def test_panel_muestra_entregas_y_pedidos(client, base):
    fe = base.abrir("2026-12-16")
    base.abrir("2026-12-16", empresa=base.otra_empresa)
    for empleado in (base.ana, base.beto):
        client.put(
            f"/api/mi/pedidos/{fe['id']}",
            json={"plato_id": base.tarta["id"]},
            headers=token(empleado),
        )
    entregas = client.get(f"{SEMANA}/2026-12-14").json()["dias"][2]["entregas"]
    assert [(e["empresa"], e["pedidos"]) for e in entregas] == [("ACME", 2), ("Globex", 0)]
    assert entregas[0]["fecha_entrega_id"] == fe["id"]
    assert entregas[0]["cierre_at"] == "2026-12-15T17:00:00-03:00"


def test_el_empleado_ve_el_menu_de_cada_dia_con_entrega(client, base):
    bife = nuevo_plato(client, "Bife a la criolla")
    client.put("/api/menu/dias/2026-12-16/especiales", json={"plato_ids": [bife["id"]]})
    base.abrir("2026-12-16")
    dias = client.get("/api/mi/semana?dia=2026-12-16", headers=token(base.ana)).json()["dias"]
    assert dias[0]["menu"] is None  # sin entrega ese día
    menu = dias[2]["menu"]
    assert ids(menu["especiales"]) == [bife["id"]]
    assert ids(menu["fijos"]) == [base.milanesa["id"], base.tarta["id"]]
    assert menu["fijos"][0]["guarnicion_default_id"] == base.pure["id"]


def test_el_menu_es_solo_para_tasty(client, anonimo, base):
    tasty = {"Authorization": client.headers["Authorization"]}
    admin = crear_admin(client, base.empresa["id"])
    assert anonimo.get(f"{SEMANA}/2026-12-14").status_code == 401
    assert anonimo.get(f"{SEMANA}/2026-12-14", headers=admin).status_code == 403
    assert anonimo.get(f"{SEMANA}/2026-12-14", headers=tasty).status_code == 200


def test_un_plato_pausado_que_ya_estaba_no_traba_el_menu(client, base):
    """El panel reenvía la lista completa: el pausado se conserva y vuelve al reactivarlo."""
    tarta, milanesa = base.tarta["id"], base.milanesa["id"]
    sopa = client.post("/api/platos", json={"nombre": "Sopa"}).json()["id"]
    fijos, especiales = "/api/menu/semanas/2026-12-14/fijos", "/api/menu/dias/2026-12-15/especiales"
    assert client.put(especiales, json={"plato_ids": [tarta]}).status_code == 200
    client.patch(f"/api/platos/{tarta}", json={"activo": False})

    r = client.put(fijos, json={"plato_ids": [milanesa, tarta, sopa]})
    assert r.status_code == 200, r.text
    assert client.put(especiales, json={"plato_ids": [tarta, sopa]}).status_code == 200
    # Sigue sin ofrecerse, y no se puede sumar donde no estaba.
    menu = client.get("/api/menu/dias/2026-12-15").json()
    assert tarta not in [p["id"] for p in menu["especiales"] + menu["fijos"]]
    r = client.put("/api/menu/dias/2026-12-16/especiales", json={"plato_ids": [tarta]})
    assert r.status_code == 422

    client.patch(f"/api/platos/{tarta}", json={"activo": True})
    menu = client.get("/api/menu/dias/2026-12-16").json()
    assert tarta in [p["id"] for p in menu["fijos"]]
