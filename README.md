# Tasty Lunch · Portal de pedidos

[![CI](https://github.com/tobios134/tasty-pedidos/actions/workflows/ci.yml/badge.svg)](https://github.com/tobios134/tasty-pedidos/actions/workflows/ci.yml)

Portal para que los empleados de las empresas clientas de Tasty Lunch carguen su vianda de lunes a viernes, y para que el equipo de Tasty consulte, consolide y exporte los pedidos. Los requerimientos están en [docs/requerimientos.md](docs/requerimientos.md).

**Estado:** Etapas 1 (base), 2 (núcleo) y 3 (acceso) completas. Todavía no hay frontend (Etapa 4).

## Cómo se entra

| Quién | Cómo |
|---|---|
| **Equipo Tasty** | Usuario y contraseña en `POST /api/auth/login` → token `Bearer` (vence a las 12 h). |
| **Admin de empresa** | Igual que Tasty. Lo crea Tasty y solo ve su empresa. |
| **Empleado** | Sin contraseña. Entra por el **link de su empresa** (`/api/invitacion/{token}`), escribe su nombre y el navegador lo recuerda con una cookie. Desde otro dispositivo usa su **link personal** (`/api/acceso/{token}`), que le pasa su admin o Tasty. |

Si un empleado pierde el acceso, su admin o Tasty le regenera el link personal y el anterior deja de funcionar. Lo mismo con el link de la empresa.

## API

Con `TASTY_ENTORNO=desarrollo`, la documentación interactiva está en `/docs` (botón **Authorize** para pegar el token). En producción se desactiva.

| Quién | Endpoints |
|---|---|
| Todos | `POST /api/auth/login`, `GET /api/auth/yo`, `POST /api/auth/cambiar-password` |
| Tasty: usuarios | `POST/GET /api/usuarios`, `PATCH /api/usuarios/{id}` (baja o restablecer contraseña) |
| Tasty: empresas | `POST/GET /api/empresas`, `PATCH /api/empresas/{id}`, `POST /api/empresas/{id}/empleados` |
| Tasty y admin de esa empresa | `GET /api/empresas/{id}`, `POST /api/empresas/{id}/regenerar-token`, `GET /api/empresas/{id}/empleados`, `PATCH /api/empleados/{id}`, `POST /api/empleados/{id}/regenerar-token`, `GET /api/pedidos` (el admin solo ve su empresa) |
| Tasty: catálogo y feriados | `POST/GET /api/platos`, `PATCH /api/platos/{id}`, `POST/GET /api/guarniciones`, `PATCH /api/guarniciones/{id}`, `POST/GET /api/feriados`, `DELETE /api/feriados/{fecha}` |
| Tasty: fechas de entrega | `POST/GET /api/empresas/{id}/fechas`, `GET/PATCH /api/fechas/{id}`, `POST /api/fechas/{id}/entregar` |
| Tasty: pedidos | `PUT /api/fechas/{id}/pedidos/{empleado_id}`, `POST /api/pedidos/{id}/cancelar`, `POST /api/pedidos/{id}/entregar` |
| Público (links) | `GET/POST /api/invitacion/{token}`, `POST /api/acceso/{token}` |
| Empleado (cookie o header `X-Empleado-Token`) | `GET /api/mi/semana?dia=`, `PUT /api/mi/pedidos/{fecha_id}`, `DELETE /api/mi/pedidos/{fecha_id}`, `POST /api/mi/salir` |

Reglas principales:
- **Cierre:** 17:00 dos días antes de la entrega; si cae en fin de semana o feriado, pasa al día hábil anterior. Tasty puede fijarlo a mano por fecha.
- **Guarnición por defecto:** si el pedido no indica guarnición se usa la del plato; `"guarnicion_id": null` pide sin guarnición.
- **Errores:** `401` (sin sesión), `403` (sin permiso), `404` (no existe), `409` (conflicto con el estado actual), `422` (regla de negocio), con el motivo en `detail`.

## Stack

FastAPI · SQLAlchemy 2 · Alembic · SQLite · PyJWT · pwdlib (Argon2) · pydantic-settings · pytest · ruff · Docker · GitHub Actions

## Desarrollo local

Requiere Python 3.11 o superior.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli crear-usuario-tasty rocio
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

La app queda en http://127.0.0.1:8000 (documentación en `/docs`, chequeo en `/health`).

## Primer usuario de Tasty

Los usuarios de Tasty se crean desde la consola (pide la contraseña dos veces):

```powershell
.\.venv\Scripts\python.exe -m app.cli crear-usuario-tasty rocio
```

En el contenedor: `docker exec -it <contenedor> python -m app.cli crear-usuario-tasty rocio`. Sin consola interactiva, se puede pasar la contraseña en la variable `TASTY_PASSWORD_INICIAL`. Después, Tasty crea al resto de los usuarios desde la API.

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
docker run -p 8000:8000 -v tasty-data:/data -e TASTY_ENTORNO=produccion -e TASTY_SECRET_KEY=<clave> tasty-pedidos
```

La base SQLite vive en `/data` dentro del contenedor: montar ahí un volumen o disco persistente. Al arrancar, el contenedor aplica las migraciones pendientes.

## Configuración

Variables de entorno con prefijo `TASTY_` (ver `.env.example`): `ENTORNO`, `DATABASE_URL`, `SECRET_KEY`, `TIMEZONE`, `CIERRE_HORA`, `CIERRE_DIAS_ANTES`, `SESION_HORAS`, `COOKIE_EMPLEADO_DIAS`.

Con `TASTY_ENTORNO=produccion` la app no arranca si `SECRET_KEY` es la de ejemplo o tiene menos de 32 caracteres, la cookie del empleado se marca `Secure` (solo HTTPS) y se apaga `/docs`.
