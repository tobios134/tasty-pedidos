# Tasty Lunch · Portal de pedidos

Portal para que los empleados de las empresas clientas de Tasty Lunch carguen su vianda de lunes a viernes, y para que el equipo de Tasty consulte, consolide y exporte los pedidos. Los requerimientos están en [docs/requerimientos.md](docs/requerimientos.md).

**Estado:** Etapas 1 (base) y 2 (núcleo) completas. Hay API para empresas, empleados, catálogo, feriados, fechas de entrega con menú y pedidos con la regla de cierre. Todavía no hay frontend.

> ⚠️ Hasta la Etapa 3 los endpoints de Tasty (`/api/...` salvo `/api/mi/...`) **no tienen login**. No desplegar en público antes de esa etapa.

## API

Documentación interactiva en `/docs`. Resumen:

| Quién | Endpoints |
|---|---|
| Tasty: empresas y empleados | `POST/GET /api/empresas`, `GET/PATCH /api/empresas/{id}`, `POST /api/empresas/{id}/regenerar-token`, `POST/GET /api/empresas/{id}/empleados`, `PATCH /api/empleados/{id}`, `POST /api/empleados/{id}/regenerar-token` |
| Tasty: catálogo y feriados | `POST/GET /api/platos`, `PATCH /api/platos/{id}`, `POST/GET /api/guarniciones`, `PATCH /api/guarniciones/{id}`, `POST/GET /api/feriados`, `DELETE /api/feriados/{fecha}` |
| Tasty: fechas de entrega | `POST/GET /api/empresas/{id}/fechas`, `GET/PATCH /api/fechas/{id}`, `POST /api/fechas/{id}/entregar` |
| Tasty: pedidos | `GET /api/pedidos?fecha=&empresa_id=&estado=`, `PUT /api/fechas/{id}/pedidos/{empleado_id}`, `POST /api/pedidos/{id}/cancelar`, `POST /api/pedidos/{id}/entregar` |
| Empleado (header `X-Empleado-Token`) | `GET /api/mi/semana?dia=`, `PUT /api/mi/pedidos/{fecha_id}`, `DELETE /api/mi/pedidos/{fecha_id}` |

Reglas principales:
- **Cierre:** 17:00 dos días antes de la entrega; si cae en fin de semana o feriado, pasa al día hábil anterior. Tasty puede fijarlo a mano por fecha.
- **Guarnición por defecto:** si el pedido no indica guarnición se usa la del plato; `"guarnicion_id": null` pide sin guarnición.
- **Errores:** `404` (no existe), `409` (conflicto con el estado actual), `422` (regla de negocio), con el motivo en `detail`.

## Stack

FastAPI · SQLAlchemy 2 · Alembic · SQLite · pydantic-settings · pytest · ruff · Docker · GitHub Actions

## Desarrollo local

Requiere Python 3.11 o superior.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

La app queda en http://127.0.0.1:8000 (documentación en `/docs`, chequeo en `/health`).

## Tests y lint

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

## Migraciones

```powershell
.\.venv\Scripts\alembic.exe revision --autogenerate -m "descripcion"
.\.venv\Scripts\alembic.exe upgrade head
```

## Docker

```powershell
docker build -t tasty-pedidos .
docker run -p 8000:8000 -v tasty-data:/data tasty-pedidos
```

La base SQLite vive en `/data` dentro del contenedor: montar ahí un volumen o disco persistente. Al arrancar, el contenedor aplica las migraciones pendientes.

## Configuración

Variables de entorno con prefijo `TASTY_` (ver `.env.example`): `DATABASE_URL`, `SECRET_KEY`, `TIMEZONE`, `CIERRE_HORA`, `CIERRE_DIAS_ANTES`.
