"""Salidas para Tasty (RF-17 a RF-20): etiquetas, hoja de reparto y exportación de pedidos."""

import csv
import io
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, time

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.errores import ReglaNegocio
from app.models import Empleado, Empresa, EstadoPedido, FechaEntrega, Pedido

MAX_DIAS_EXPORTACION = 366


# ---------------------------------------------------------------- consulta común


def pedidos_para_salida(
    db: Session,
    *,
    desde: date,
    hasta: date,
    empresa_id: int | None = None,
    incluir_cancelados: bool = False,
) -> list[Pedido]:
    """Pedidos del rango ordenados por fecha, empresa y empleado (el orden de armado)."""
    if hasta < desde:
        raise ReglaNegocio("La fecha 'hasta' no puede ser anterior a 'desde'")
    if (hasta - desde).days >= MAX_DIAS_EXPORTACION:
        raise ReglaNegocio("Elegí un rango de un año como máximo")
    consulta = (
        select(Pedido)
        .join(Pedido.fecha_entrega)
        .join(FechaEntrega.empresa)
        .join(Pedido.empleado)
        .options(
            joinedload(Pedido.fecha_entrega).joinedload(FechaEntrega.empresa),
            joinedload(Pedido.empleado),
            joinedload(Pedido.plato),
            joinedload(Pedido.guarnicion),
        )
        .where(FechaEntrega.fecha.between(desde, hasta))
        .order_by(FechaEntrega.fecha, Empresa.nombre, Empleado.nombre)
    )
    if empresa_id is not None:
        consulta = consulta.where(FechaEntrega.empresa_id == empresa_id)
    if not incluir_cancelados:
        consulta = consulta.where(Pedido.estado != EstadoPedido.CANCELADO)
    return list(db.scalars(consulta).unique())


def texto_vianda(plato: str, guarnicion: str | None) -> str:
    """'Bife con papas asadas'. Si el plato ya trae su 'con' o un relleno, la guarnición va
    después de una coma: 'Zapallitos rellenos de carne, con puré de calabaza'."""
    if not guarnicion:
        return plato
    g = guarnicion[0].lower() + guarnicion[1:]
    nombre = plato.lower()
    separador = ", con " if (" con " in nombre or "relleno" in nombre) else " con "
    return f"{plato}{separador}{g}"


def _vianda(p: Pedido) -> str:
    return texto_vianda(p.plato.nombre, p.guarnicion.nombre if p.guarnicion else None)


# ---------------------------------------------------------------- etiquetas (Word)


def etiquetas_docx(pedidos: list[Pedido], elaboracion: date | None = None) -> bytes:
    """Una etiqueta por vianda, con el formato del modelo de Tasty: A4, márgenes estrechos,
    2 columnas, Calibri 16. Cada etiqueta es un solo párrafo que no se parte entre columnas."""
    doc = Document()
    seccion = doc.sections[0]
    seccion.page_width, seccion.page_height = Twips(11906), Twips(16838)
    for lado in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(seccion, lado, Twips(720))
    seccion.header_distance = seccion.footer_distance = Twips(708)
    columnas = seccion._sectPr.find(qn("w:cols"))
    if columnas is None:
        columnas = OxmlElement("w:cols")
        seccion._sectPr.append(columnas)
    columnas.set(qn("w:num"), "2")
    columnas.set(qn("w:space"), "708")

    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(16)
    rpr = estilo.element.get_or_add_rPr()
    fuentes = rpr.find(qn("w:rFonts"))
    if fuentes is None:
        fuentes = OxmlElement("w:rFonts")
        rpr.append(fuentes)
    for atributo in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fuentes.set(qn(atributo), "Calibri")
    idioma = OxmlElement("w:lang")
    idioma.set(qn("w:val"), "es-AR")
    rpr.append(idioma)
    formato = estilo.paragraph_format
    formato.space_after = Twips(160)
    formato.line_spacing = 259 / 240
    formato.keep_together = True
    ppr = estilo.element.get_or_add_pPr()
    ppr.append(OxmlElement("w:contextualSpacing"))

    # El documento nuevo trae un párrafo vacío: se reutiliza para la primera etiqueta.
    vacio = doc.paragraphs[0] if doc.paragraphs else None
    for i, p in enumerate(pedidos):
        fecha = elaboracion or p.fecha_entrega.fecha
        lineas = [
            f"{p.empleado.nombre} ({p.fecha_entrega.empresa.nombre})",
            f"F. Elab.: {fecha:%d/%m/%Y}",
            _vianda(p),
        ]
        if p.comentario:
            lineas.append(f"Nota: {p.comentario}")
        parrafo = vacio if (i == 0 and vacio is not None) else doc.add_paragraph()
        run = parrafo.add_run(lineas[0])
        for linea in lineas[1:]:
            run.add_break(WD_BREAK.LINE)
            run = parrafo.add_run(linea)

    salida = io.BytesIO()
    doc.save(salida)
    return salida.getvalue()


# ---------------------------------------------------------------- comanda para la cocina


SOLO_PLATO = "Solo el plato"


def _cantidad(texto: str, n: int, *, mostrar_uno: bool) -> str:
    return f"{texto} ×{n}" if (n > 1 or mostrar_uno) else texto


def _notas(pedidos: list[Pedido], sangria: str) -> list[str]:
    """Las aclaraciones de esos pedidos, con las iguales sumadas."""
    notas = Counter(p.comentario for p in pedidos if p.comentario)
    return [
        f"{sangria}Nota: {_cantidad(nota, n, mostrar_uno=False)}"
        for nota, n in sorted(notas.items(), key=lambda x: (-x[1], x[0].lower()))
    ]


def _grupo_comanda(p: Pedido) -> str:
    if p.guarnicion:
        return p.guarnicion.nombre
    return "Sin guarnición" if p.plato.lleva_guarnicion else SOLO_PLATO


def _bloque_comanda(titulo: str, pedidos: list[Pedido]) -> list[str]:
    """'PEDIDO – 12 viandas' y, por plato, sus guarniciones y aclaraciones. Sin nombres.

    Un plato que no lleva guarnición (RF-11d) sale solo, con sus aclaraciones debajo. Si algún
    pedido viejo conserva la suya, los demás se cuentan aparte como 'Solo el plato'."""
    viandas = "vianda" if len(pedidos) == 1 else "viandas"
    lineas = [f"{titulo} – {len(pedidos)} {viandas}"]
    por_plato: dict[str, list[Pedido]] = {}
    for p in pedidos:
        por_plato.setdefault(p.plato.nombre, []).append(p)
    for plato, suyos in sorted(por_plato.items(), key=lambda x: (-len(x[1]), x[0].lower())):
        lineas += ["", f"{len(suyos)} × {plato}"]
        grupos: dict[str, list[Pedido]] = {}
        for p in suyos:
            grupos.setdefault(_grupo_comanda(p), []).append(p)
        if list(grupos) == [SOLO_PLATO]:
            lineas += _notas(suyos, "   ")
            continue
        varios = len(grupos) > 1
        for grupo, del_grupo in sorted(grupos.items(), key=lambda x: (-len(x[1]), x[0].lower())):
            lineas.append(f"   - {_cantidad(grupo, len(del_grupo), mostrar_uno=varios)}")
            lineas += _notas(del_grupo, "       ")
    return lineas


def comanda_texto(pedidos: list[Pedido], *, por_empresa: bool = False) -> str:
    """La comanda del día: cuánto hacer de cada plato y guarnición, con las aclaraciones.
    Sin canceladas. Por empresa, un bloque por cada una después del total."""
    activos = [p for p in pedidos if p.estado is not EstadoPedido.CANCELADO]
    if not activos:
        return "No hay viandas para este día."
    lineas = _bloque_comanda("PEDIDO", activos)
    if por_empresa:
        empresas: dict[str, list[Pedido]] = {}
        for p in activos:
            empresas.setdefault(p.fecha_entrega.empresa.nombre, []).append(p)
        for nombre in sorted(empresas, key=str.lower):
            lineas += ["", "", *_bloque_comanda(nombre.upper(), empresas[nombre])]
    return "\n".join(lineas)


def comanda_docx(texto: str, titulo: str) -> bytes:
    """El mismo texto en Word, para imprimir: Calibri 13, títulos en negrita."""
    doc = Document()
    seccion = doc.sections[0]
    seccion.page_width, seccion.page_height = Twips(11906), Twips(16838)
    for lado in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(seccion, lado, Twips(1000))
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(13)
    estilo.paragraph_format.space_after = Pt(0)
    encabezado = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
    encabezado.add_run(titulo).italic = True
    for linea in texto.splitlines():
        parrafo = doc.add_paragraph()
        run = parrafo.add_run(linea)
        if linea and not linea.startswith(" "):
            run.bold = True
            if "×" not in linea:  # el título de cada bloque
                run.font.size = Pt(16)
                parrafo.paragraph_format.keep_with_next = True
        else:
            parrafo.paragraph_format.keep_with_next = bool(linea)
    salida = io.BytesIO()
    doc.save(salida)
    return salida.getvalue()


# ---------------------------------------------------------------- exportación (Excel y CSV)

COLUMNAS = [
    "Fecha",
    "Empresa",
    "Empleado",
    "Plato",
    "Guarnición",
    "Comentario",
    "Estado",
    "Cargado por",
]


def _fila(p: Pedido) -> list:
    sin_guarnicion = "Sin guarnición" if p.plato.lleva_guarnicion else "No lleva"
    return [
        p.fecha_entrega.fecha,
        p.fecha_entrega.empresa.nombre,
        p.empleado.nombre,
        p.plato.nombre,
        p.guarnicion.nombre if p.guarnicion else sin_guarnicion,
        p.comentario or "",
        p.estado.value.capitalize(),
        "Tasty" if p.creado_por == "tasty" else "Empleado",
    ]


def _agregar(hoja, fila: list, *, negrita: bool = False) -> None:
    hoja.append(fila)
    for celda in hoja[hoja.max_row]:
        if celda.data_type == "f":  # un texto que empieza con "=" no es una fórmula
            celda.data_type = "s"
        if isinstance(celda.value, date):
            celda.number_format = "DD/MM/YYYY"
        if negrita:
            celda.font = Font(bold=True)


def _ajustar_columnas(hoja) -> None:
    for i, columna in enumerate(hoja.iter_cols(), start=1):
        largo = max(len(str(c.value)) if c.value is not None else 0 for c in columna)
        hoja.column_dimensions[get_column_letter(i)].width = min(max(largo + 2, 10), 60)


def _activos(pedidos: list[Pedido]) -> list[Pedido]:
    return [p for p in pedidos if p.estado is not EstadoPedido.CANCELADO]


def _hoja_consolidado(hoja, pedidos: list[Pedido]) -> None:
    """Cuántas viandas hubo cada día. Sin canceladas ni detalle de platos."""
    _agregar(hoja, ["Fecha", "Viandas"], negrita=True)
    conteo = Counter(p.fecha_entrega.fecha for p in _activos(pedidos))
    for fecha, n in sorted(conteo.items()):
        _agregar(hoja, [fecha, n])
    if conteo:
        _agregar(hoja, ["Total", conteo.total()], negrita=True)


def _hoja_por_persona(hoja, pedidos: list[Pedido]) -> None:
    """Cuántas viandas pidió cada empleado en el rango. Sin canceladas ni detalle de platos."""
    _agregar(hoja, ["Empresa", "Empleado", "Viandas"], negrita=True)
    # El id separa a dos personas con el mismo nombre.
    conteo = Counter(
        (p.fecha_entrega.empresa.nombre, p.empleado.nombre, p.empleado_id)
        for p in _activos(pedidos)
    )
    for (empresa, empleado, _), n in sorted(conteo.items()):
        _agregar(hoja, [empresa, empleado, n])
    if conteo:
        _agregar(hoja, ["Total", None, conteo.total()], negrita=True)


def _hoja_por_dia(hoja, pedidos: list[Pedido]) -> None:
    """Una fila por vianda, ordenadas por fecha, empresa y empleado."""
    _agregar(hoja, COLUMNAS, negrita=True)
    for p in pedidos:
        _agregar(hoja, _fila(p))


def pedidos_xlsx(pedidos: list[Pedido]) -> bytes:
    """Tres hojas: cantidad por día, cantidad por persona y el detalle de cada vianda."""
    libro = Workbook()
    libro.remove(libro.active)
    for titulo, armar in (
        ("Consolidado por día", _hoja_consolidado),
        ("Por persona", _hoja_por_persona),
        ("Por día", _hoja_por_dia),
    ):
        hoja = libro.create_sheet(titulo)
        armar(hoja, pedidos)
        hoja.freeze_panes = "A2"
        hoja.auto_filter.ref = hoja.dimensions
        _ajustar_columnas(hoja)

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def pedidos_csv(pedidos: list[Pedido]) -> bytes:
    """CSV con ';' y BOM UTF-8, para que Excel en español lo abra bien con doble clic."""
    texto = io.StringIO()
    escritor = csv.writer(texto, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUMNAS)
    for p in pedidos:
        fila = _fila(p)
        fila[0] = f"{fila[0]:%d/%m/%Y}"
        # Excel tomaría como fórmula un texto que empieza así, por ejemplo "-sin aceto".
        fila = [f"'{v}" if v.startswith(("=", "+", "-", "@")) else v for v in fila]
        escritor.writerow(fila)
    return ("﻿" + texto.getvalue()).encode("utf-8")


# ---------------------------------------------------------------- hoja de reparto


@dataclass
class Vianda:
    empleado: str
    vianda: str
    estado: EstadoPedido
    comentario: str | None = None


@dataclass
class ParadaReparto:
    empresa_id: int
    empresa: str
    direccion: str | None
    hora_entrega: time | None
    viandas: list[Vianda] = field(default_factory=list)
    consolidado: list[tuple[str, int]] = field(default_factory=list)


def reparto(db: Session, fecha: date) -> list[ParadaReparto]:
    """Una parada por empresa con entrega ese día, ordenadas por horario y nombre."""
    entregas = db.scalars(
        select(FechaEntrega)
        .join(FechaEntrega.empresa)
        .options(joinedload(FechaEntrega.empresa))
        .where(FechaEntrega.fecha == fecha)
        .order_by(Empresa.nombre)
    ).all()
    pedidos = pedidos_para_salida(db, desde=fecha, hasta=fecha)
    paradas = []
    for fe in entregas:
        suyos = [p for p in pedidos if p.fecha_entrega_id == fe.id]
        textos = [_vianda(p) for p in suyos]
        paradas.append(
            ParadaReparto(
                empresa_id=fe.empresa_id,
                empresa=fe.empresa.nombre,
                direccion=fe.empresa.direccion,
                hora_entrega=fe.hora_entrega,
                viandas=[
                    Vianda(p.empleado.nombre, t, p.estado, p.comentario)
                    for p, t in zip(suyos, textos, strict=True)
                ],
                consolidado=sorted(Counter(textos).items(), key=lambda x: (-x[1], x[0])),
            )
        )
    paradas.sort(key=lambda x: (x.hora_entrega or time.max, x.empresa))
    return paradas
