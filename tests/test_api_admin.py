"""Empresas, empleados, catálogo, feriados y fechas de entrega."""

from datetime import datetime

from tests.conftest import token

# ---------------------------------------------------------------- empresas y empleados


def test_crear_empresa_genera_link_de_invitacion(client):
    r = client.post("/api/empresas", json={"nombre": "ACME", "horario_entrega": "12:30"})
    assert r.status_code == 201
    empresa = r.json()
    assert len(empresa["token_invitacion"]) >= 30
    assert empresa["activa"] is True


def test_nombre_de_empresa_duplicado(client):
    client.post("/api/empresas", json={"nombre": "ACME"})
    r = client.post("/api/empresas", json={"nombre": "ACME"})
    assert r.status_code == 409


def test_regenerar_token_de_empresa(client, base):
    anterior = base.empresa["token_invitacion"]
    r = client.post(f"/api/empresas/{base.empresa['id']}/regenerar-token")
    assert r.json()["token_invitacion"] != anterior


def test_empresa_inexistente(client):
    assert client.get("/api/empresas/999").status_code == 404
    assert client.post("/api/empresas/999/empleados", json={"nombre": "X"}).status_code == 404


def test_actualizar_empresa(client, base):
    r = client.patch(f"/api/empresas/{base.empresa['id']}", json={"direccion": "Nueva 123"})
    assert r.json()["direccion"] == "Nueva 123"
    assert r.json()["nombre"] == "ACME"


def test_listar_empleados_y_dar_de_baja(client, base):
    empresa_id = base.empresa["id"]
    client.patch(f"/api/empleados/{base.beto['id']}", json={"activo": False})
    todos = client.get(f"/api/empresas/{empresa_id}/empleados").json()
    activos = client.get(f"/api/empresas/{empresa_id}/empleados?solo_activos=true").json()
    assert [e["nombre"] for e in todos] == ["Ana", "Beto"]
    assert [e["nombre"] for e in activos] == ["Ana"]


def test_empleado_dado_de_baja_pierde_acceso(client, base):
    client.patch(f"/api/empleados/{base.ana['id']}", json={"activo": False})
    assert client.get("/api/mi/semana", headers=token(base.ana)).status_code == 401


def test_regenerar_token_de_empleado_invalida_el_anterior(client, base):
    nuevo = client.post(f"/api/empleados/{base.ana['id']}/regenerar-token").json()
    assert client.get("/api/mi/semana", headers=token(base.ana)).status_code == 401
    assert client.get("/api/mi/semana", headers=token(nuevo)).status_code == 200


def test_empresa_inactiva_bloquea_a_sus_empleados(client, base):
    client.patch(f"/api/empresas/{base.empresa['id']}", json={"activa": False})
    assert client.get("/api/mi/semana", headers=token(base.ana)).status_code == 401


# ---------------------------------------------------------------- catálogo


def test_plato_con_guarnicion_default_inexistente(client):
    r = client.post("/api/platos", json={"nombre": "Bife", "guarnicion_default_id": 999})
    assert r.status_code == 404


def test_cambiar_y_quitar_guarnicion_default(client, base):
    url = f"/api/platos/{base.tarta['id']}"
    r = client.patch(url, json={"guarnicion_default_id": base.arroz["id"]})
    assert r.json()["guarnicion_default_id"] == base.arroz["id"]
    r = client.patch(url, json={"guarnicion_default_id": None})
    assert r.json()["guarnicion_default_id"] is None


def test_listar_solo_activos(client, base):
    client.patch(f"/api/platos/{base.tarta['id']}", json={"activo": False})
    client.patch(f"/api/guarniciones/{base.arroz['id']}", json={"activa": False})
    platos = client.get("/api/platos?solo_activos=true").json()
    guarniciones = client.get("/api/guarniciones?solo_activas=true").json()
    assert [p["nombre"] for p in platos] == ["Milanesa napolitana"]
    assert "Arroz" not in [g["nombre"] for g in guarniciones]


def test_plato_y_guarnicion_duplicados(client, base):
    assert client.post("/api/platos", json={"nombre": "Tarta de verdura"}).status_code == 409
    assert client.post("/api/guarniciones", json={"nombre": "Arroz"}).status_code == 409


# ---------------------------------------------------------------- fechas de entrega


def test_abrir_fecha_calcula_cierre_y_suma_guarnicion_default(client, base):
    fe = base.abrir("2026-12-16")  # miércoles
    assert fe["cierre_at"] == "2026-12-14T17:00:00-03:00"  # lunes 17 h
    assert fe["cierre_manual"] is False
    assert fe["hora_entrega"] == "12:30:00"  # heredada de la empresa
    nombres = {g["nombre"] for g in fe["guarniciones"]}
    assert nombres == {"Ensalada", "Puré de calabaza"}  # el puré viene de la milanesa


def test_lunes_cierra_el_viernes_anterior(client, base):
    assert base.abrir("2026-12-14")["cierre_at"] == "2026-12-11T17:00:00-03:00"


def test_no_se_abre_fin_de_semana_ni_feriado(client, base):
    url = f"/api/empresas/{base.empresa['id']}/fechas"
    cuerpo = {"plato_ids": [base.milanesa["id"]]}
    assert client.post(url, json=cuerpo | {"fecha": "2026-12-19"}).status_code == 422
    client.post("/api/feriados", json={"fecha": "2026-12-25", "descripcion": "Navidad"})
    assert client.post(url, json=cuerpo | {"fecha": "2026-12-25"}).status_code == 422


def test_no_se_abre_fecha_pasada(client, base):
    r = client.post(
        f"/api/empresas/{base.empresa['id']}/fechas",
        json={"fecha": "2026-12-09", "plato_ids": [base.milanesa["id"]]},
    )
    assert r.status_code == 422


def test_fecha_duplicada_para_la_misma_empresa(client, base):
    base.abrir("2026-12-16")
    r = client.post(
        f"/api/empresas/{base.empresa['id']}/fechas",
        json={"fecha": "2026-12-16", "plato_ids": [base.milanesa["id"]]},
    )
    assert r.status_code == 409
    # Otra empresa sí puede tener entrega ese día.
    assert base.abrir("2026-12-16", empresa=base.otra_empresa)["fecha"] == "2026-12-16"


def test_menu_sin_platos_o_con_plato_inactivo(client, base):
    url = f"/api/empresas/{base.empresa['id']}/fechas"
    assert client.post(url, json={"fecha": "2026-12-16"}).status_code == 422
    client.patch(f"/api/platos/{base.tarta['id']}", json={"activo": False})
    r = client.post(url, json={"fecha": "2026-12-16", "plato_ids": [base.tarta["id"]]})
    assert r.status_code == 422


def test_copiar_menu_de_otra_fecha(client, base):
    origen = base.abrir("2026-12-14")
    r = client.post(
        f"/api/empresas/{base.empresa['id']}/fechas",
        json={"fecha": "2026-12-15", "copiar_menu_de": origen["id"]},
    )
    assert r.status_code == 201
    assert {p["id"] for p in r.json()["platos"]} == {p["id"] for p in origen["platos"]}


def test_cierre_manual_y_volver_a_la_regla(client, base):
    fe = base.abrir("2026-12-16", cierre_manual="2026-12-15T10:00:00")
    assert fe["cierre_at"] == "2026-12-15T10:00:00-03:00"
    assert fe["cierre_manual"] is True
    r = client.patch(f"/api/fechas/{fe['id']}", json={"cierre_manual": None})
    assert r.json()["cierre_at"] == "2026-12-14T17:00:00-03:00"
    assert r.json()["cierre_manual"] is False


def test_listar_fechas_por_rango(client, base):
    for dia in ("2026-12-14", "2026-12-15", "2026-12-16"):
        base.abrir(dia)
    url = f"/api/empresas/{base.empresa['id']}/fechas?desde=2026-12-15&hasta=2026-12-16"
    assert [f["fecha"] for f in client.get(url).json()] == ["2026-12-15", "2026-12-16"]


def test_no_se_quita_del_menu_un_plato_ya_pedido(client, base):
    fe = base.abrir("2026-12-16")
    client.put(
        f"/api/mi/pedidos/{fe['id']}", json={"plato_id": base.tarta["id"]}, headers=token(base.ana)
    )
    r = client.patch(f"/api/fechas/{fe['id']}", json={"plato_ids": [base.milanesa["id"]]})
    assert r.status_code == 409
    # El menú quedó como estaba.
    platos = client.get(f"/api/fechas/{fe['id']}").json()["platos"]
    assert {p["id"] for p in platos} == {base.milanesa["id"], base.tarta["id"]}


def test_agregar_opciones_al_menu(client, base):
    fe = base.abrir("2026-12-16")
    r = client.patch(
        f"/api/fechas/{fe['id']}",
        json={"guarnicion_ids": [base.ensalada["id"], base.arroz["id"]], "hora_entrega": "13:00"},
    )
    assert {g["nombre"] for g in r.json()["guarniciones"]} == {
        "Ensalada",
        "Arroz",
        "Puré de calabaza",
    }
    assert r.json()["hora_entrega"] == "13:00:00"


# ---------------------------------------------------------------- feriados


def test_feriado_nuevo_recalcula_cierres(client, base):
    fe = base.abrir("2026-12-16")  # cierra el lunes 14
    manual = base.abrir("2026-12-17", cierre_manual="2026-12-15T09:00:00")
    client.post("/api/feriados", json={"fecha": "2026-12-14"})
    assert client.get(f"/api/fechas/{fe['id']}").json()["cierre_at"] == "2026-12-11T17:00:00-03:00"
    # El cierre manual no se toca.
    assert client.get(f"/api/fechas/{manual['id']}").json()["cierre_at"].startswith("2026-12-15T09")
    # Al quitar el feriado vuelve al lunes.
    assert client.delete("/api/feriados/2026-12-14").status_code == 204
    assert client.get(f"/api/fechas/{fe['id']}").json()["cierre_at"] == "2026-12-14T17:00:00-03:00"


def test_no_se_marca_feriado_un_dia_con_entregas(client, base):
    base.abrir("2026-12-16")
    assert client.post("/api/feriados", json={"fecha": "2026-12-16"}).status_code == 409


def test_feriado_duplicado_e_inexistente(client):
    client.post("/api/feriados", json={"fecha": "2026-12-25"})
    assert client.post("/api/feriados", json={"fecha": "2026-12-25"}).status_code == 409
    assert client.delete("/api/feriados/2026-07-09").status_code == 404


def test_listar_feriados_por_anio(client):
    for fecha in ("2026-12-25", "2027-01-01"):
        client.post("/api/feriados", json={"fecha": fecha})
    assert [f["fecha"] for f in client.get("/api/feriados?anio=2027").json()] == ["2027-01-01"]


def test_reloj_de_prueba(reloj):
    assert reloj.ahora == datetime(2026, 12, 10, 12, 0)
