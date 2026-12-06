from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Empleado

DB = Annotated[Session, Depends(get_db)]


def get_ahora() -> datetime:
    """Momento actual en UTC sin zona. Los tests lo reemplazan para fijar el reloj."""
    return datetime.now(UTC).replace(tzinfo=None)


Ahora = Annotated[datetime, Depends(get_ahora)]


def empleado_actual(db: DB, x_empleado_token: Annotated[str | None, Header()] = None) -> Empleado:
    """Identifica al empleado por su token personal.

    En la Etapa 3 el token pasa a guardarse en una cookie al entrar por el link de la empresa.
    """
    no_autorizado = HTTPException(status.HTTP_401_UNAUTHORIZED, "Acceso no válido")
    if not x_empleado_token:
        raise no_autorizado
    empleado = db.scalar(select(Empleado).where(Empleado.token_acceso == x_empleado_token))
    if empleado is None or not empleado.activo or not empleado.empresa.activa:
        raise no_autorizado
    return empleado


EmpleadoActual = Annotated[Empleado, Depends(empleado_actual)]
