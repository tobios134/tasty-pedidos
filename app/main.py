import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import backups
from app.config import get_settings, validar_configuracion
from app.db import get_db
from app.errores import ErrorDominio
from app.routers import (
    acceso,
    auth,
    catalogo,
    empresas,
    fechas,
    menu,
    mi,
    paginas,
    pedidos,
    salidas,
    usuarios,
)
from app.routers import backups as backups_router
from app.routers.backups import get_respaldo

settings = get_settings()
validar_configuracion(settings)
# Que los mensajes de la app (por ejemplo, de los backups) salgan en los logs del servidor.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")


def _revisar_backup() -> str | None:
    r = get_respaldo()
    return backups.backup_si_hace_falta(
        r.almacen,
        r.base,
        backups.ahora_utc(),
        r.settings.backup_cada_horas,
        r.settings.backup_conservar,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Con backups automáticos, revisa cada hora si toca hacer la copia diaria."""
    tarea = None
    if settings.backup_automatico:
        tarea = asyncio.create_task(backups.ciclo_automatico(_revisar_backup))
    yield
    if tarea is not None:
        tarea.cancel()
        with suppress(asyncio.CancelledError):
            await tarea


# En producción no se publica la documentación interactiva (RNF de seguridad).
docs = (
    {} if not settings.es_produccion else {"docs_url": None, "redoc_url": None, "openapi_url": None}
)
app = FastAPI(title="Tasty Lunch · Pedidos", version="0.6.0", lifespan=lifespan, **docs)

for modulo in (
    auth,
    backups_router,
    usuarios,
    empresas,
    catalogo,
    menu,
    fechas,
    pedidos,
    salidas,
    acceso,
    mi,
    paginas,
):
    app.include_router(modulo.router)

app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)

# Las páginas solo cargan recursos propios. /docs usa Swagger desde un CDN, así que queda afuera.
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'self'"
)


@app.middleware("http")
async def cabeceras_de_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    # Los links de acceso llevan un token en la URL: que no viaje como Referer a otros sitios.
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["X-Frame-Options"] = "DENY"
    if not request.url.path.startswith(("/docs", "/redoc")):
        respuesta.headers["Content-Security-Policy"] = CSP
    # JS y CSS: el navegador puede guardarlos, pero pregunta siempre si cambiaron (responde 304
    # si no). Así una versión nueva llega a todos con solo recargar, sin vaciar la caché.
    if request.url.path.startswith("/static/"):
        respuesta.headers["Cache-Control"] = "no-cache"
    return respuesta


@app.exception_handler(ErrorDominio)
def _error_dominio(_request: Request, exc: ErrorDominio) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.mensaje})


@app.get("/health", tags=["sistema"])
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Chequeo de vida: responde si la app y la base funcionan."""
    db.execute(text("SELECT 1"))
    return {"estado": "ok"}
