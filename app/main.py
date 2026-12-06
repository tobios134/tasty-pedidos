from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings, validar_configuracion
from app.db import get_db
from app.errores import ErrorDominio
from app.routers import acceso, auth, catalogo, empresas, fechas, mi, pedidos, usuarios

settings = get_settings()
validar_configuracion(settings)

# En producción no se publica la documentación interactiva (RNF de seguridad).
docs = (
    {} if not settings.es_produccion else {"docs_url": None, "redoc_url": None, "openapi_url": None}
)
app = FastAPI(title="Tasty Lunch · Pedidos", version="0.3.0", **docs)

for modulo in (auth, usuarios, empresas, catalogo, fechas, pedidos, acceso, mi):
    app.include_router(modulo.router)


@app.exception_handler(ErrorDominio)
def _error_dominio(_request: Request, exc: ErrorDominio) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.mensaje})


@app.get("/health", tags=["sistema"])
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Chequeo de vida: responde si la app y la base funcionan."""
    db.execute(text("SELECT 1"))
    return {"estado": "ok"}
