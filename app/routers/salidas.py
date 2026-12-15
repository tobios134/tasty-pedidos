"""Descargas e informes: comanda y etiquetas en Word, hoja de reparto y pedidos en Excel o CSV."""

from datetime import date, time

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.deps import DB, UsuarioActual, solo_tasty, verificar_acceso_empresa
from app.models import EstadoPedido, Rol
from app.salidas import (
    comanda_docx,
    comanda_texto,
    etiquetas_docx,
    pedidos_csv,
    pedidos_para_salida,
    pedidos_xlsx,
    reparto,
)

router = APIRouter(prefix="/api/salidas", tags=["salidas"])
SoloTasty = [Depends(solo_tasty)]

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _descarga(contenido: bytes, tipo: str, nombre: str) -> Response:
    return Response(
        contenido,
        media_type=tipo,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


def _rango_txt(desde: date, hasta: date) -> str:
    return f"{desde:%d-%m-%Y}" if desde == hasta else f"{desde:%d-%m-%Y} a {hasta:%d-%m-%Y}"


class ComandaOut(BaseModel):
    texto: str


def _comanda(db, fecha: date, empresa_id: int | None, por_empresa: bool) -> str:
    pedidos = pedidos_para_salida(db, desde=fecha, hasta=fecha, empresa_id=empresa_id)
    return comanda_texto(pedidos, por_empresa=por_empresa)


@router.get("/comanda", response_model=ComandaOut, dependencies=SoloTasty)
def comanda(db: DB, fecha: date, empresa_id: int | None = None, por_empresa: bool = False):
    """Lo que hay que cocinar ese día: cantidades por plato y guarnición, con las aclaraciones.
    Nunca lleva nombres. `por_empresa` suma un bloque por empresa después del total."""
    return ComandaOut(texto=_comanda(db, fecha, empresa_id, por_empresa))


@router.get("/comanda.docx", dependencies=SoloTasty)
def comanda_word(db: DB, fecha: date, empresa_id: int | None = None, por_empresa: bool = False):
    texto = _comanda(db, fecha, empresa_id, por_empresa)
    titulo = f"Comanda del {fecha:%d/%m/%Y}"
    return _descarga(comanda_docx(texto, titulo), DOCX, f"Comanda {fecha:%d-%m-%Y}.docx")


@router.get("/etiquetas", dependencies=SoloTasty)
def etiquetas(db: DB, fecha: date, empresa_id: int | None = None, elaboracion: date | None = None):
    """Word con una etiqueta por vianda (sin las canceladas), ordenadas por empresa y nombre.
    `elaboracion` es la fecha que se imprime como 'F. Elab.' (por defecto, la de entrega)."""
    pedidos = pedidos_para_salida(db, desde=fecha, hasta=fecha, empresa_id=empresa_id)
    return _descarga(etiquetas_docx(pedidos, elaboracion), DOCX, f"Etiquetas {fecha:%d-%m-%Y}.docx")


@router.get("/pedidos.{formato}")
def exportar_pedidos(
    formato: str,
    db: DB,
    usuario: UsuarioActual,
    desde: date,
    hasta: date | None = None,
    empresa_id: int | None = None,
    incluir_cancelados: bool = False,
):
    """Pedidos del rango en Excel (`xlsx`: consolidado por día, por persona y por día) o `csv`.
    Un admin de empresa solo exporta los de su empresa."""
    if formato not in ("xlsx", "csv"):
        return Response(status_code=404)
    if usuario.rol is Rol.ADMIN_EMPRESA:
        if empresa_id is not None:
            verificar_acceso_empresa(usuario, empresa_id)
        empresa_id = usuario.empresa_id
    hasta = hasta or desde
    pedidos = pedidos_para_salida(
        db, desde=desde, hasta=hasta, empresa_id=empresa_id, incluir_cancelados=incluir_cancelados
    )
    nombre = f"Pedidos {_rango_txt(desde, hasta)}.{formato}"
    if formato == "xlsx":
        return _descarga(pedidos_xlsx(pedidos), XLSX, nombre)
    return _descarga(pedidos_csv(pedidos), "text/csv; charset=utf-8", nombre)


class ViandaOut(BaseModel):
    empleado: str
    vianda: str
    estado: EstadoPedido
    comentario: str | None = None


class ParadaOut(BaseModel):
    empresa_id: int
    empresa: str
    direccion: str | None
    hora_entrega: time | None
    viandas: list[ViandaOut]
    consolidado: list[tuple[str, int]]


@router.get("/reparto", response_model=list[ParadaOut], dependencies=SoloTasty)
def hoja_de_reparto(db: DB, fecha: date):
    """Una parada por empresa con entrega ese día: dirección, horario y viandas."""
    return reparto(db, fecha)
