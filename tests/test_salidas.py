"""Salidas: etiquetas en Word, exportación a Excel/CSV y hoja de reparto."""

import io

import pytest
from docx import Document
from openpyxl import load_workbook

from app.salidas import texto_vianda
from tests.conftest import crear_admin, token


@pytest.fixture
def dia(client, base):
    """Miércoles 16: Ana y Beto (ACME) piden, Zoe (Globex) pide, y un pedido cancelado."""
    acme = base.abrir("2026-12-16")
    globex = base.abrir("2026-12-16", empresa=base.otra_empresa)

    def pedir(empleado, fe, **cuerpo):
        r = client.put(f"/api/mi/pedidos/{fe['id']}", json=cuerpo, headers=token(empleado))
        assert r.status_code == 201, r.text

    pedir(base.beto, acme, plato_id=base.milanesa["id"])  # con puré por defecto
    pedir(
        base.ana,
        acme,
        plato_id=base.tarta["id"],
        guarnicion_id=base.ensalada["id"],
        comentario="  Sin aceto,\n por favor ",
    )
    pedir(base.zoe, globex, plato_id=base.tarta["id"])
    cancelado = client.post(
        f"/api/empresas/{base.empresa['id']}/empleados", json={"nombre": "Cami"}
    )
    cami = cancelado.json()
    pedir(cami, acme, plato_id=base.tarta["id"])
    client.delete(f"/api/mi/pedidos/{acme['id']}", headers=token(cami))
    return {"acme": acme, "globex": globex}


@pytest.mark.parametrize(
    ("plato", "guarnicion", "esperado"),
    [
        ("Bife", "Papas asadas", "Bife con papas asadas"),
        ("Tarta de verdura", None, "Tarta de verdura"),
        ("Pollo con salsa de verdeo", "Arroz", "Pollo con salsa de verdeo, con arroz"),
        ("Zapallitos rellenos de carne", "Puré", "Zapallitos rellenos de carne, con puré"),
    ],
)
def test_texto_de_la_vianda(plato, guarnicion, esperado):
    assert texto_vianda(plato, guarnicion) == esperado


# ---------------------------------------------------------------- etiquetas


def _etiquetas(r):
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    doc = Document(io.BytesIO(r.content))
    return doc, [p.text for p in doc.paragraphs]


def test_etiquetas_una_por_vianda_ordenadas_por_empresa(client, dia):
    r = client.get("/api/salidas/etiquetas?fecha=2026-12-16")
    assert 'filename="Etiquetas 16-12-2026.docx"' in r.headers["content-disposition"]
    _, textos = _etiquetas(r)
    assert textos == [
        "Ana (ACME)\nF. Elab.: 16/12/2026\nTarta de verdura con ensalada"
        "\nNota: Sin aceto, por favor",
        "Beto (ACME)\nF. Elab.: 16/12/2026\nMilanesa napolitana con puré de calabaza",
        "Zoe (Globex)\nF. Elab.: 16/12/2026\nTarta de verdura",
    ]


def test_etiquetas_formato_de_impresion(client, dia):
    doc, textos = _etiquetas(client.get("/api/salidas/etiquetas?fecha=2026-12-16"))
    assert len(textos) == 3  # la cancelada no sale
    seccion = doc.sections[0]
    assert (seccion.page_width.twips, seccion.page_height.twips) == (11906, 16838)  # A4
    assert seccion.left_margin.twips == 720
    columnas = seccion._sectPr.xpath("./w:cols")[0]
    assert columnas.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}num") == "2"
    normal = doc.styles["Normal"]
    assert normal.font.name == "Calibri" and normal.font.size.pt == 16
    assert normal.paragraph_format.keep_together is True


def test_etiquetas_por_empresa_y_fecha_de_elaboracion(client, base, dia):
    url = f"/api/salidas/etiquetas?fecha=2026-12-16&empresa_id={base.otra_empresa['id']}"
    _, textos = _etiquetas(client.get(url + "&elaboracion=2026-12-15"))
    assert textos == ["Zoe (Globex)\nF. Elab.: 15/12/2026\nTarta de verdura"]


def test_etiquetas_sin_pedidos(client, base):
    _, textos = _etiquetas(client.get("/api/salidas/etiquetas?fecha=2026-12-16"))
    assert textos in ([], [""])


# ---------------------------------------------------------------- comanda


def test_comanda_del_dia_sin_nombres(client, dia):
    texto = client.get("/api/salidas/comanda?fecha=2026-12-16").json()["texto"]
    assert texto.splitlines() == [
        "PEDIDO – 3 viandas",
        "",
        "2 × Tarta de verdura",
        "   - Ensalada ×1",
        "       Nota: Sin aceto, por favor",
        "   - Sin guarnición ×1",
        "",
        "1 × Milanesa napolitana",
        "   - Puré de calabaza",
    ]
    for nombre in ("Ana", "Beto", "Zoe", "Cami"):  # tampoco la cancelada
        assert nombre not in texto


def test_comanda_por_empresa(client, dia):
    url = "/api/salidas/comanda?fecha=2026-12-16&por_empresa=true"
    lineas = client.get(url).json()["texto"].splitlines()
    assert lineas[0] == "PEDIDO – 3 viandas"
    assert lineas[10:] == [
        "",
        "ACME – 2 viandas",
        "",
        "1 × Milanesa napolitana",
        "   - Puré de calabaza",
        "",
        "1 × Tarta de verdura",
        "   - Ensalada",
        "       Nota: Sin aceto, por favor",
        "",
        "",
        "GLOBEX – 1 vianda",
        "",
        "1 × Tarta de verdura",
        "   - Sin guarnición",
    ]


def test_comanda_suma_las_notas_iguales(client, base):
    fe = base.abrir("2026-12-16")
    for empleado in (base.ana, base.beto):
        cuerpo = {"plato_id": base.tarta["id"], "comentario": "Sin cebolla"}
        client.put(f"/api/mi/pedidos/{fe['id']}", json=cuerpo, headers=token(empleado))
    texto = client.get("/api/salidas/comanda?fecha=2026-12-16").json()["texto"]
    assert "       Nota: Sin cebolla ×2" in texto.splitlines()


def test_comanda_vacia_y_en_word(client, base, dia):
    vacia = client.get("/api/salidas/comanda?fecha=2026-12-17").json()["texto"]
    assert vacia == "No hay viandas para este día."
    url = f"/api/salidas/comanda.docx?fecha=2026-12-16&empresa_id={base.otra_empresa['id']}"
    r = client.get(url)
    assert 'filename="Comanda 16-12-2026.docx"' in r.headers["content-disposition"]
    _, textos = _etiquetas(r)
    assert textos == [
        "Comanda del 16/12/2026",
        "PEDIDO – 1 vianda",
        "",
        "1 × Tarta de verdura",
        "   - Sin guarnición",
    ]


def test_la_comanda_es_solo_de_tasty(anonimo, client, base):
    admin = crear_admin(client, base.empresa["id"])
    assert anonimo.get("/api/salidas/comanda?fecha=2026-12-16", headers=admin).status_code == 403
    r = anonimo.get("/api/salidas/comanda.docx?fecha=2026-12-16", headers=admin)
    assert r.status_code == 403


# ---------------------------------------------------------------- Excel y CSV


def test_excel_con_pedidos_y_consolidado(client, dia):
    r = client.get("/api/salidas/pedidos.xlsx?desde=2026-12-14&hasta=2026-12-18")
    assert r.status_code == 200
    assert 'filename="Pedidos 14-12-2026 a 18-12-2026.xlsx"' in r.headers["content-disposition"]
    libro = load_workbook(io.BytesIO(r.content))
    filas = list(libro["Por día"].iter_rows(values_only=True))
    assert filas[0] == (
        "Fecha",
        "Empresa",
        "Empleado",
        "Plato",
        "Guarnición",
        "Comentario",
        "Estado",
        "Cargado por",
    )
    assert [f[1:3] for f in filas[1:]] == [("ACME", "Ana"), ("ACME", "Beto"), ("Globex", "Zoe")]
    assert filas[2][4] == "Puré de calabaza" and filas[3][4] == "Sin guarnición"
    assert filas[1][5] == "Sin aceto, por favor" and filas[2][5] is None
    assert filas[1][0].date().isoformat() == "2026-12-16"
    assert libro.sheetnames == ["Consolidado por día", "Por persona", "Por día"]
    consolidado = list(libro["Consolidado por día"].iter_rows(values_only=True))
    assert consolidado[0] == ("Fecha", "Viandas")
    assert consolidado[1][0].date().isoformat() == "2026-12-16"
    assert [f[1] for f in consolidado[1:]] == [3, 3]


def _hoja(r, nombre):
    return list(load_workbook(io.BytesIO(r.content))[nombre].iter_rows(values_only=True))[1:]


def test_excel_agrupa_por_persona_y_totaliza_cada_dia(client, base, dia):
    jueves = base.abrir("2026-12-17")
    r = client.put(
        f"/api/mi/pedidos/{jueves['id']}",
        json={"plato_id": base.milanesa["id"]},
        headers=token(base.ana),
    )
    assert r.status_code == 201
    r = client.get(
        "/api/salidas/pedidos.xlsx?desde=2026-12-14&hasta=2026-12-18&incluir_cancelados=true"
    )
    assert _hoja(r, "Por persona") == [
        ("ACME", "Ana", 2),
        ("ACME", "Beto", 1),  # Cami no figura: su única vianda está cancelada
        ("Globex", "Zoe", 1),
        ("Total", None, 4),
    ]
    por_dia = _hoja(r, "Consolidado por día")
    assert [(f[0] if f[0] == "Total" else f[0].day, f[1]) for f in por_dia] == [
        (16, 3),
        (17, 1),
        ("Total", 4),
    ]


def test_excel_sin_pedidos(client, base):
    r = client.get("/api/salidas/pedidos.xlsx?desde=2026-12-16")
    assert r.status_code == 200
    assert _hoja(r, "Consolidado por día") == _hoja(r, "Por persona") == []


def test_un_comentario_no_se_vuelve_formula(client, base):
    fe = base.abrir("2026-12-16")
    cuerpo = {"plato_id": base.tarta["id"], "comentario": "=1+1"}
    client.put(f"/api/mi/pedidos/{fe['id']}", json=cuerpo, headers=token(base.ana))
    r = client.get("/api/salidas/pedidos.xlsx?desde=2026-12-16")
    celda = load_workbook(io.BytesIO(r.content))["Por día"]["F2"]
    assert (celda.value, celda.data_type) == ("=1+1", "s")
    r = client.get("/api/salidas/pedidos.csv?desde=2026-12-16")
    assert ";'=1+1;" in r.content.decode("utf-8-sig")


def test_admin_baja_el_excel_solo_de_su_empresa(client, anonimo, base, dia):
    admin = crear_admin(client, base.empresa["id"])
    r = anonimo.get("/api/salidas/pedidos.xlsx?desde=2026-12-16", headers=admin)
    assert _hoja(r, "Por persona") == [("ACME", "Ana", 1), ("ACME", "Beto", 1), ("Total", None, 2)]
    assert _hoja(r, "Consolidado por día")[-1] == ("Total", 2)


def test_excel_con_cancelados(client, dia):
    r = client.get("/api/salidas/pedidos.xlsx?desde=2026-12-16&incluir_cancelados=true")
    filas = list(load_workbook(io.BytesIO(r.content))["Por día"].iter_rows(values_only=True))
    assert ("Cami", "Cancelado") in [(f[2], f[6]) for f in filas[1:]]


def test_csv_para_excel_en_espanol(client, dia):
    r = client.get("/api/salidas/pedidos.csv?desde=2026-12-16")
    assert r.status_code == 200
    assert r.content.startswith("﻿".encode())
    lineas = r.content.decode("utf-8-sig").splitlines()
    assert lineas[0] == "Fecha;Empresa;Empleado;Plato;Guarnición;Comentario;Estado;Cargado por"
    assert lineas[1] == (
        "16/12/2026;ACME;Ana;Tarta de verdura;Ensalada;Sin aceto, por favor;Confirmado;Empleado"
    )
    assert len(lineas) == 4


def test_rango_invalido_o_formato_desconocido(client, base):
    assert (
        client.get("/api/salidas/pedidos.csv?desde=2026-12-16&hasta=2026-12-10").status_code == 422
    )
    assert (
        client.get("/api/salidas/pedidos.csv?desde=2026-01-01&hasta=2027-06-01").status_code == 422
    )
    assert client.get("/api/salidas/pedidos.pdf?desde=2026-12-16").status_code == 404


def test_admin_exporta_solo_su_empresa(client, anonimo, base, dia):
    admin = crear_admin(client, base.empresa["id"])
    r = anonimo.get("/api/salidas/pedidos.csv?desde=2026-12-16", headers=admin)
    empresas = {linea.split(";")[1] for linea in r.content.decode("utf-8-sig").splitlines()[1:]}
    assert empresas == {"ACME"}
    otra = f"/api/salidas/pedidos.csv?desde=2026-12-16&empresa_id={base.otra_empresa['id']}"
    assert anonimo.get(otra, headers=admin).status_code == 403
    # Etiquetas y reparto son solo de Tasty.
    assert anonimo.get("/api/salidas/etiquetas?fecha=2026-12-16", headers=admin).status_code == 403
    assert anonimo.get("/api/salidas/reparto?fecha=2026-12-16", headers=admin).status_code == 403


# ---------------------------------------------------------------- platos que no llevan guarnición


@pytest.fixture
def pastel(client, base):
    """`pedir` carga pedidos de la tarta para el 16; `no_lleva` la marca como RF-11d."""
    entregas = {
        base.empresa["id"]: base.abrir("2026-12-16"),
        base.otra_empresa["id"]: base.abrir("2026-12-16", empresa=base.otra_empresa),
    }

    class Pastel:
        def pedir(self, empleado, **cuerpo):
            fe = entregas[empleado["empresa_id"]]
            cuerpo = {"plato_id": base.tarta["id"]} | cuerpo
            r = client.put(f"/api/mi/pedidos/{fe['id']}", json=cuerpo, headers=token(empleado))
            assert r.status_code == 201, r.text

        def no_lleva(self):
            url = f"/api/platos/{base.tarta['id']}"
            r = client.patch(url, json={"lleva_guarnicion": False})
            assert r.status_code == 200, r.text

    return Pastel()


@pytest.fixture
def mezcla(base, pastel):
    """Ana pidió con ensalada antes de marcar el plato; Beto y Zoe, sin guarnición."""
    pastel.pedir(base.ana, guarnicion_id=base.ensalada["id"], comentario="Sin aceto")
    pastel.no_lleva()
    pastel.pedir(base.beto, comentario="Sin sal")
    pastel.pedir(base.zoe, comentario="Sin sal")


def _comanda(client, extra=""):
    r = client.get(f"/api/salidas/comanda?fecha=2026-12-16{extra}")
    return r.json()["texto"].splitlines()


def test_comanda_plato_que_no_lleva_sale_solo(client, base, pastel):
    pastel.no_lleva()
    pastel.pedir(base.ana)
    pastel.pedir(base.beto)
    assert _comanda(client) == ["PEDIDO – 2 viandas", "", "2 × Tarta de verdura"]


def test_comanda_plato_que_no_lleva_conserva_las_notas(client, base, pastel):
    pastel.no_lleva()
    pastel.pedir(base.ana, comentario="Sin sal")
    pastel.pedir(base.beto, comentario="Bien cocido")
    pastel.pedir(base.zoe, comentario="Sin sal")
    assert _comanda(client) == [
        "PEDIDO – 3 viandas",
        "",
        "3 × Tarta de verdura",
        "   Nota: Sin sal ×2",
        "   Nota: Bien cocido",
    ]


def test_comanda_mezcla_con_pedidos_viejos_con_guarnicion(client, mezcla):
    assert _comanda(client) == [
        "PEDIDO – 3 viandas",
        "",
        "3 × Tarta de verdura",
        "   - Solo el plato ×2",
        "       Nota: Sin sal ×2",
        "   - Ensalada ×1",
        "       Nota: Sin aceto",
    ]
    # Cada bloque decide por sus propios pedidos: en Globex no hay mezcla.
    assert _comanda(client, "&por_empresa=true")[-4:] == [
        "GLOBEX – 1 vianda",
        "",
        "1 × Tarta de verdura",
        "   Nota: Sin sal",
    ]


def test_comanda_solo_pedidos_viejos_muestra_la_guarnicion(client, base, pastel):
    pastel.pedir(base.ana, guarnicion_id=base.ensalada["id"])
    pastel.no_lleva()
    assert _comanda(client)[2:] == ["1 × Tarta de verdura", "   - Ensalada"]


def test_comanda_en_word_de_plato_que_no_lleva(client, base, pastel):
    pastel.no_lleva()
    pastel.pedir(base.ana, comentario="Sin sal")
    pastel.pedir(base.beto, plato_id=base.milanesa["id"])
    doc, textos = _etiquetas(client.get("/api/salidas/comanda.docx?fecha=2026-12-16"))
    assert textos == [
        "Comanda del 16/12/2026",
        "PEDIDO – 2 viandas",
        "",
        "1 × Milanesa napolitana",
        "   - Puré de calabaza",
        "",
        "1 × Tarta de verdura",
        "   Nota: Sin sal",
    ]
    negritas = [p.text for p in doc.paragraphs if any(r.bold for r in p.runs)]
    assert negritas == [textos[1], textos[3], textos[6]]
    grandes = [p.text for p in doc.paragraphs if any(r.font.size for r in p.runs)]
    assert grandes == [textos[1]]


def test_excel_y_csv_de_plato_que_no_lleva(client, mezcla):
    esperado = [("Ana", "Ensalada"), ("Beto", "No lleva"), ("Zoe", "No lleva")]
    r = client.get("/api/salidas/pedidos.xlsx?desde=2026-12-16")
    assert [(f[2], f[4]) for f in _hoja(r, "Por día")] == esperado
    r = client.get("/api/salidas/pedidos.csv?desde=2026-12-16")
    filas = [linea.split(";") for linea in r.content.decode("utf-8-sig").splitlines()[1:]]
    assert [(f[2], f[4]) for f in filas] == esperado


def test_etiquetas_y_reparto_de_plato_que_no_lleva(client, mezcla):
    _, textos = _etiquetas(client.get("/api/salidas/etiquetas?fecha=2026-12-16"))
    assert [t.split("\n")[2:] for t in textos] == [
        ["Tarta de verdura con ensalada", "Nota: Sin aceto"],
        ["Tarta de verdura", "Nota: Sin sal"],
        ["Tarta de verdura", "Nota: Sin sal"],
    ]
    acme, globex = client.get("/api/salidas/reparto?fecha=2026-12-16").json()
    assert [v["vianda"] for v in acme["viandas"]] == [
        "Tarta de verdura con ensalada",
        "Tarta de verdura",
    ]
    assert globex["consolidado"] == [["Tarta de verdura", 1]]


# ---------------------------------------------------------------- reparto


def test_hoja_de_reparto(client, base, dia):
    client.patch(f"/api/fechas/{dia['globex']['id']}", json={"hora_entrega": "11:00"})
    paradas = client.get("/api/salidas/reparto?fecha=2026-12-16").json()
    assert [p["empresa"] for p in paradas] == ["Globex", "ACME"]  # por horario
    acme = paradas[1]
    assert acme["direccion"] == "Av. Siempreviva 742" and acme["hora_entrega"] == "12:30:00"
    assert [(v["empleado"], v["comentario"]) for v in acme["viandas"]] == [
        ("Ana", "Sin aceto, por favor"),
        ("Beto", None),
    ]
    assert acme["consolidado"] == [
        ["Milanesa napolitana con puré de calabaza", 1],
        ["Tarta de verdura con ensalada", 1],
    ]


def test_reparto_sin_entregas(client, base):
    assert client.get("/api/salidas/reparto?fecha=2026-12-16").json() == []
