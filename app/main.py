from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.errores import ErrorDominio
from app.routers import catalogo, empresas, fechas, mi, pedidos

app = FastAPI(title="Tasty Lunch · Pedidos", version="0.2.0")

for modulo in (empresas, catalogo, fechas, pedidos, mi):
    app.include_router(modulo.router)


@app.exception_handler(ErrorDominio)
def _error_dominio(_request: Request, exc: ErrorDominio) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.mensaje})


@app.get("/health", tags=["sistema"])
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    """Chequeo de vida: responde si la app y la base funcionan."""
    db.execute(text("SELECT 1"))
    return {"estado": "ok"}
