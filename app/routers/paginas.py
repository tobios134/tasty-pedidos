"""Páginas HTML: la semana del empleado, su entrada por link y el panel de Tasty.

Son archivos estáticos; los datos los cargan con JavaScript desde la API.
"""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

PAGINAS = Path(__file__).resolve().parent.parent / "paginas"
SIN_CACHE = {"Cache-Control": "no-cache"}

router = APIRouter(include_in_schema=False)


def _pagina(nombre: str) -> FileResponse:
    return FileResponse(PAGINAS / nombre, media_type="text/html", headers=SIN_CACHE)


@router.get("/")
def semana_del_empleado():
    return _pagina("semana.html")


@router.get("/pedido/{empresa}/{token}")
def registro_con_link_de_empresa(empresa: str, token: str):
    return _pagina("registro.html")


@router.get("/acceso/{token}")
def entrada_con_link_personal(token: str):
    return _pagina("registro.html")


@router.get("/panel")
def panel():
    return _pagina("panel.html")
