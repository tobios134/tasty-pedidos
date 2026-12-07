"""Páginas HTML, archivos estáticos y cabeceras de seguridad."""

import pytest


@pytest.mark.parametrize(
    ("url", "titulo"),
    [
        ("/", "Tu semana"),
        ("/pedido/acme/un-token", "Pedí tu vianda"),
        ("/acceso/un-token", "Pedí tu vianda"),
        ("/panel", "Panel"),
    ],
)
def test_paginas(anonimo, url, titulo):
    r = anonimo.get(url)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert f"<title>{titulo}" in r.text
    assert r.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "url",
    [
        "/static/css/tasty.css",
        "/static/js/comun.js",
        "/static/js/empleado.js",
        "/static/js/registro.js",
        "/static/js/panel.js",
        "/static/img/logo.png",
        "/static/fonts/Now-Regular.otf",
        "/static/fonts/HelveticaWorld-Regular.otf",
    ],
)
def test_archivos_estaticos(anonimo, url):
    assert anonimo.get(url).status_code == 200


def test_las_paginas_solo_usan_recursos_propios(anonimo):
    for url in ("/", "/pedido/acme/x", "/panel"):
        html = anonimo.get(url).text
        assert "http://" not in html and "https://" not in html
        assert "<script>" not in html and "style=" not in html  # todo pasa la CSP


def test_cabeceras_de_seguridad(anonimo):
    r = anonimo.get("/pedido/acme/token-secreto")
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "script-src 'self'" in r.headers["content-security-policy"]
    # La API también las lleva.
    assert anonimo.get("/health").headers["referrer-policy"] == "no-referrer"


def test_js_y_css_se_revalidan_para_que_llegue_la_version_nueva(anonimo):
    for archivo in ("/static/js/panel.js", "/static/css/tasty.css"):
        r = anonimo.get(archivo)
        assert r.status_code == 200
        assert r.headers["cache-control"] == "no-cache"
        # Si no cambió, el navegador recibe un 304 sin volver a bajar el archivo.
        r2 = anonimo.get(archivo, headers={"If-None-Match": r.headers["etag"]})
        assert r2.status_code == 304


def test_docs_sin_csp_para_que_cargue_swagger(anonimo):
    r = anonimo.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers


def test_las_paginas_no_aparecen_en_la_documentacion(anonimo):
    rutas = anonimo.get("/openapi.json").json()["paths"]
    assert "/panel" not in rutas and "/" not in rutas
    assert "/api/menu/semanas/{fecha}" in rutas
