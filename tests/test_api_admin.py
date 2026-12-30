"""Empresas, empleados, catálogo, feriados y fechas de entrega."""

from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from app import backups, cli
from app.models import FechaEntrega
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


def test_plato_lleva_guarnicion_salvo_que_se_indique(client, base):
    assert base.milanesa["lleva_guarnicion"] is True
    r = client.post("/api/platos", json={"nombre": "Pastel de papa", "lleva_guarnicion": False})
    assert r.status_code == 201
    assert r.json()["lleva_guarnicion"] is False
    platos = {p["nombre"]: p["lleva_guarnicion"] for p in client.get("/api/platos").json()}
    assert platos == {
        "Milanesa napolitana": True,
        "Pastel de papa": False,
        "Tarta de verdura": True,
    }


def test_crear_plato_sin_guarnicion_ignora_la_guarnicion_por_defecto(client, base):
    for i, id_ in enumerate((base.pure["id"], 999)):
        cuerpo = {"nombre": f"P{i}", "lleva_guarnicion": False, "guarnicion_default_id": id_}
        r = client.post("/api/platos", json=cuerpo)
        assert r.status_code == 201, r.text
        assert r.json()["guarnicion_default_id"] is None


def test_marcar_y_desmarcar_que_no_lleva_guarnicion(client, base):
    url = f"/api/platos/{base.milanesa['id']}"
    pure = base.pure["id"]

    def editar(**cambios):
        r = client.patch(url, json=cambios)
        assert r.status_code == 200, r.text
        return r.json()["lleva_guarnicion"], r.json()["guarnicion_default_id"]

    assert editar(descripcion="Con jamón") == (True, pure)  # otro cambio no la toca
    assert editar(lleva_guarnicion=False) == (False, None)
    assert editar(guarnicion_default_id=pure) == (False, None)
    assert editar(lleva_guarnicion=False, guarnicion_default_id=pure) == (False, None)
    assert editar(lleva_guarnicion=True) == (True, None)
    assert editar(guarnicion_default_id=pure) == (True, pure)
    editar(lleva_guarnicion=False)
    assert editar(lleva_guarnicion=True, guarnicion_default_id=pure) == (True, pure)


def test_lleva_guarnicion_no_acepta_null(client, base):
    url = f"/api/platos/{base.milanesa['id']}"
    r = client.patch(url, json={"nombre": "Otra", "lleva_guarnicion": None})
    assert r.status_code == 422
    assert r.json()["detail"] == "Indicá si el plato lleva guarnición o no"
    plato = next(p for p in client.get("/api/platos").json() if p["id"] == base.milanesa["id"])
    assert plato == base.milanesa
    r = client.post("/api/platos", json={"nombre": "Pastel de papa", "lleva_guarnicion": None})
    assert r.status_code == 422


# ---------------------------------------------------------------- fechas de entrega


def test_abrir_fecha_calcula_cierre(client, base):
    fe = base.abrir("2026-12-16")  # miércoles
    assert fe["cierre_at"] == "2026-12-15T17:00:00-03:00"  # martes 17 h
    assert fe["cierre_manual"] is False
    assert fe["hora_entrega"] == "12:30:00"  # heredada de la empresa


def test_lunes_cierra_el_viernes_anterior(client, base):
    assert base.abrir("2026-12-14")["cierre_at"] == "2026-12-11T17:00:00-03:00"


def test_no_se_abre_fin_de_semana_ni_feriado(client, base):
    url = f"/api/empresas/{base.empresa['id']}/fechas"
    assert client.post(url, json={"fecha": "2026-12-19"}).status_code == 422
    client.post("/api/feriados", json={"fecha": "2026-12-25", "descripcion": "Navidad"})
    assert client.post(url, json={"fecha": "2026-12-25"}).status_code == 422


def test_tasty_abre_una_fecha_pasada_y_carga_pedidos(client, base):
    """Para completar el mes: el cierre ya venció, así que solo Tasty carga pedidos."""
    ids = [base.milanesa["id"], base.tarta["id"]]
    client.put("/api/menu/semanas/2026-12-07/fijos", json={"plato_ids": ids})
    pasada = base.abrir("2026-12-07")  # el reloj de prueba está en el jueves 10
    assert pasada["cierre_at"] == "2026-12-04T17:00:00-03:00"
    r = client.put(
        f"/api/fechas/{pasada['id']}/pedidos/{base.ana['id']}", json={"plato_id": base.tarta["id"]}
    )
    assert r.status_code == 201
    r = client.put(
        f"/api/mi/pedidos/{pasada['id']}",
        json={"plato_id": base.tarta["id"]},
        headers=token(base.beto),
    )
    assert r.status_code == 422


def test_no_se_abre_fecha_en_empresa_inactiva(client, base):
    url = f"/api/empresas/{base.empresa['id']}/fechas"
    client.patch(f"/api/empresas/{base.empresa['id']}", json={"activa": False})
    assert client.post(url, json={"fecha": "2026-12-16"}).status_code == 422


def test_fecha_duplicada_para_la_misma_empresa(client, base):
    base.abrir("2026-12-16")
    r = client.post(f"/api/empresas/{base.empresa['id']}/fechas", json={"fecha": "2026-12-16"})
    assert r.status_code == 409
    # Otra empresa sí puede tener entrega ese día.
    assert base.abrir("2026-12-16", empresa=base.otra_empresa)["fecha"] == "2026-12-16"


def test_quitar_entrega(client, base):
    fe = base.abrir("2026-12-16")
    pedir = f"/api/mi/pedidos/{fe['id']}"
    client.put(pedir, json={"plato_id": base.tarta["id"]}, headers=token(base.ana))
    # Con un pedido activo no se puede quitar.
    assert client.delete(f"/api/fechas/{fe['id']}").status_code == 409
    # Cancelado, sí (y el pedido cancelado se va con la entrega).
    client.delete(pedir, headers=token(base.ana))
    assert client.delete(f"/api/fechas/{fe['id']}").status_code == 204
    assert client.get(f"/api/fechas/{fe['id']}").status_code == 404
    assert client.delete(f"/api/fechas/{fe['id']}").status_code == 404


def test_cierre_manual_y_volver_a_la_regla(client, base):
    fe = base.abrir("2026-12-16", cierre_manual="2026-12-15T10:00:00")
    assert fe["cierre_at"] == "2026-12-15T10:00:00-03:00"
    assert fe["cierre_manual"] is True
    r = client.patch(f"/api/fechas/{fe['id']}", json={"cierre_manual": None})
    assert r.json()["cierre_at"] == "2026-12-15T17:00:00-03:00"
    assert r.json()["cierre_manual"] is False


def test_listar_fechas_por_rango(client, base):
    for dia in ("2026-12-14", "2026-12-15", "2026-12-16"):
        base.abrir(dia)
    url = f"/api/empresas/{base.empresa['id']}/fechas?desde=2026-12-15&hasta=2026-12-16"
    assert [f["fecha"] for f in client.get(url).json()] == ["2026-12-15", "2026-12-16"]


def test_cambiar_horario_de_entrega(client, base):
    fe = base.abrir("2026-12-16")
    r = client.patch(f"/api/fechas/{fe['id']}", json={"hora_entrega": "13:00"})
    assert r.json()["hora_entrega"] == "13:00:00"
    assert r.json()["cierre_at"] == fe["cierre_at"]


# ---------------------------------------------------------------- feriados


def test_cli_recalcula_cierres_de_fechas_ya_cargadas(client, base, engine, monkeypatch, capsys):
    """Si cambia la regla de cierre, el arranque alinea las fechas ya abiertas."""
    fe = base.abrir("2026-12-16")
    manual = base.abrir("2026-12-17", cierre_manual="2026-12-16T09:00:00")
    with Session(engine) as db:  # como si se hubiera abierto con la regla vieja (lunes 17 h)
        db.get(FechaEntrega, fe["id"]).cierre_at = datetime(2026, 12, 14, 20, 0)
        db.commit()
    monkeypatch.setattr(backups, "ahora_utc", lambda: datetime(2026, 12, 10, 12, 0))

    assert cli.main(["recalcular-cierres"], session_factory=sessionmaker(bind=engine)) == 0
    assert "1 fecha(s)" in capsys.readouterr().out
    assert client.get(f"/api/fechas/{fe['id']}").json()["cierre_at"] == "2026-12-15T17:00:00-03:00"
    assert client.get(f"/api/fechas/{manual['id']}").json()["cierre_at"].startswith("2026-12-16T09")


def test_feriado_nuevo_recalcula_cierres(client, base):
    fe = base.abrir("2026-12-16")  # cierra el martes 15
    manual = base.abrir("2026-12-17", cierre_manual="2026-12-16T09:00:00")
    client.post("/api/feriados", json={"fecha": "2026-12-15"})
    assert client.get(f"/api/fechas/{fe['id']}").json()["cierre_at"] == "2026-12-14T17:00:00-03:00"
    # El cierre manual no se toca.
    assert client.get(f"/api/fechas/{manual['id']}").json()["cierre_at"].startswith("2026-12-16T09")
    # Al quitar el feriado vuelve al martes.
    assert client.delete("/api/feriados/2026-12-15").status_code == 204
    assert client.get(f"/api/fechas/{fe['id']}").json()["cierre_at"] == "2026-12-15T17:00:00-03:00"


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
