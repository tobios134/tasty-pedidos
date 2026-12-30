# Tasty Lunch · Portal de pedidos

[![CI](https://github.com/tobios134/tasty-pedidos/actions/workflows/ci.yml/badge.svg)](https://github.com/tobios134/tasty-pedidos/actions/workflows/ci.yml)

Portal para que los empleados de las empresas clientas de Tasty Lunch carguen su vianda de lunes a viernes, y para que el equipo de Tasty consulte, consolide y exporte los pedidos. Los requerimientos están en [docs/requerimientos.md](docs/requerimientos.md) y la documentación técnica empieza en [docs/arquitectura.md](docs/arquitectura.md).

**Estado:** Etapas 1 a 6 completas (base, núcleo, acceso, frontend, salidas, y despliegue con backups). La puesta en marcha en Fly.io con copias en Cloudflare R2 está en [docs/despliegue.md](docs/despliegue.md).

## Copias de seguridad

Una vez por día la app copia la base con la API de backup de SQLite, la comprime y la sube a Cloudflare R2; quedan las últimas 30. En el panel, **Copias de seguridad** muestra la última copia, avisa si pasaron más de 36 h, hace una copia en el momento y descarga la base. Desde la consola: `python -m app.cli backup`, `listar-backups` y `restaurar-backup <nombre>` (en el contenedor, `tasty backup`, etc.).

## Salidas para cocina y reparto

Desde **Pedidos** en el panel:
- **Para cocina:** el consolidado del día por plato y guarnición, en pantalla.
- **Comanda:** lo que hay que cocinar ese día, sin nombres: cantidad de cada plato, sus guarniciones y las aclaraciones agrupadas. Todas las empresas juntas o separada por empresa; se copia como texto o se baja en Word.
- **Etiquetas (Word):** una por vianda, con nombre, empresa, "F. Elab." y el plato con su guarnición. A4, 2 columnas, Calibri 16, como el modelo que ya usa Tasty. Se elige la fecha de elaboración.
- **Hoja de reparto:** una hoja por empresa con dirección, horario, cantidades y la lista de viandas con casilla para tildar. Se imprime desde el navegador.
- **Exportar Excel:** pedidos de un rango (hojas "Consolidado por día", "Por persona" y "Por día") o CSV con `;` para Excel en español. El admin de empresa exporta solo los de su empresa.

## Páginas

| Página | Para quién |
|---|---|
| `/` | Empleado: su semana de lunes a viernes. Elige plato y guarnición en una hoja que se abre desde abajo (pensado para celular). Pasado el cierre, botón de WhatsApp a Tasty. |
| `/pedido/<empresa>/<token>` | Empleado nuevo: link de la empresa para registrarse con su nombre. |
| `/acceso/<token>` | Empleado en otro dispositivo: su link personal. |
| `/panel` | Tasty (pedidos del día, menú de la semana, platos y guarniciones, empresas, feriados, usuarios) y admins de empresa (pedidos y empleados de su empresa). |

Las páginas son HTML, CSS y JavaScript sin paso de compilación (`app/paginas` y `app/static`), con los colores y tipografías de la guía de estilo de Tasty. El diseño aprobado está en `docs/mockup/index.html`.

## Cómo se arma el menú

Hay **un solo menú para todas las empresas**:
- **Fijos de la semana:** se pueden pedir de lunes a viernes. Una semana nueva arranca con los fijos de la anterior.
- **Especiales de cada día:** se suman a los fijos solo esa fecha.
- **Guarniciones:** todas las activas del catálogo se ofrecen todos los días; cada plato propone la suya por defecto.

Cada empresa solo define qué días recibe entrega (tabla de entregas en "Menú de la semana").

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
| Tasty: empresas | `POST/GET /api/empresas`, `PATCH /api/empresas/{id}` |
| Tasty y admin de esa empresa | `GET /api/empresas/{id}`, `POST /api/empresas/{id}/regenerar-token`, `POST/GET /api/empresas/{id}/empleados`, `PATCH /api/empleados/{id}`, `POST /api/empleados/{id}/regenerar-token`, `GET /api/pedidos` (el admin solo ve su empresa) |
| Tasty: catálogo y feriados | `POST/GET /api/platos`, `PATCH /api/platos/{id}`, `POST/GET /api/guarniciones`, `PATCH /api/guarniciones/{id}`, `POST/GET /api/feriados`, `DELETE /api/feriados/{fecha}` |
| Tasty: menú | `GET /api/menu/semanas/{fecha}`, `PUT /api/menu/semanas/{fecha}/fijos`, `PUT /api/menu/dias/{fecha}/especiales`, `GET /api/menu/dias/{fecha}` |
| Tasty: entregas | `POST/GET /api/empresas/{id}/fechas`, `GET/PATCH/DELETE /api/fechas/{id}`, `POST /api/fechas/{id}/entregar` |
| Tasty: pedidos | `PUT /api/fechas/{id}/pedidos/{empleado_id}`, `POST /api/pedidos/{id}/cancelar`, `POST /api/pedidos/{id}/entregar` |
| Tasty: salidas | `GET /api/salidas/comanda?fecha=&empresa_id=&por_empresa=` (y `comanda.docx`), `GET /api/salidas/etiquetas?fecha=&empresa_id=&elaboracion=`, `GET /api/salidas/reparto?fecha=` |
| Tasty y admin (su empresa) | `GET /api/salidas/pedidos.xlsx?desde=&hasta=&empresa_id=&incluir_cancelados=`, `GET /api/salidas/pedidos.csv?...` |
| Tasty: copias de seguridad | `GET /api/backups` (estado), `POST /api/backups` (copia ahora), `GET /api/backups/descargar` |
| Público (links) | `GET/POST /api/invitacion/{token}`, `POST /api/acceso/{token}` |
| Empleado (cookie o header `X-Empleado-Token`) | `GET /api/mi/semana?dia=`, `PUT /api/mi/pedidos/{fecha_id}`, `DELETE /api/mi/pedidos/{fecha_id}`, `POST /api/mi/salir` |

Reglas principales:
- **Cierre:** 17:00 del día anterior a la entrega; si cae en fin de semana o feriado, pasa al día hábil anterior. Tasty puede fijarlo a mano por fecha ("Cambiar cierre" en Pedidos). Al arrancar, la app recalcula el cierre de las fechas futuras con la regla vigente (`python -m app.cli recalcular-cierres`).
- **Platos que no llevan guarnición:** se marcan en el catálogo; al pedirlos no se ofrecen ni se aceptan guarniciones.
- **Guarnición por defecto:** si el pedido no indica guarnición se usa la del plato; `"guarnicion_id": null` pide sin guarnición.
- **Errores:** `401` (sin sesión), `403` (sin permiso), `404` (no existe), `409` (conflicto con el estado actual), `422` (regla de negocio), con el motivo en `detail`.
- **Menú:** no se puede sacar del menú un plato que se está ofreciendo y ya tiene pedidos activos ese día, ni quitar una entrega con pedidos.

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

La app queda en http://127.0.0.1:8000: el panel en `/panel`, la documentación en `/docs` y el chequeo en `/health`.

## Primer usuario de Tasty

Los usuarios de Tasty se crean desde la consola (pide la contraseña dos veces):

```powershell
.\.venv\Scripts\python.exe -m app.cli crear-usuario-tasty rocio
```

En el contenedor: `docker exec -it <contenedor> tasty crear-usuario-tasty rocio` (en Fly.io, desde `fly ssh console`). Sin consola interactiva, se puede pasar la contraseña en la variable `TASTY_PASSWORD_INICIAL`. Después, Tasty crea al resto de los usuarios desde el panel.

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

La base SQLite vive en `/data` dentro del contenedor: montar ahí un volumen o disco persistente. Al arrancar, el contenedor le da `/data` al usuario de la app, aplica las migraciones pendientes y levanta la app sin privilegios de root.

## Despliegue

`fly.toml` define la app en Fly.io (una máquina siempre prendida en São Paulo con un volumen en `/data`). El workflow de GitHub Actions despliega solo cuando los tests y la prueba de la imagen pasan en `main` y existe el secreto `FLY_API_TOKEN`. Paso a paso, costos y simulacro de restauración: [docs/despliegue.md](docs/despliegue.md).

## Configuración

Variables de entorno con prefijo `TASTY_` (ver `.env.example`): `ENTORNO`, `DATABASE_URL`, `SECRET_KEY`, `TIMEZONE`, `CIERRE_HORA`, `CIERRE_DIAS_ANTES`, `SESION_HORAS`, `COOKIE_EMPLEADO_DIAS`, y para las copias `BACKUP_AUTOMATICO`, `BACKUP_CADA_HORAS`, `BACKUP_ALERTA_HORAS`, `BACKUP_CONSERVAR`, `BACKUP_DIR`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`.

Con `TASTY_ENTORNO=produccion` la app no arranca si `SECRET_KEY` es la de ejemplo o tiene menos de 32 caracteres, ni si las copias automáticas están prendidas sin las variables de R2. Además la cookie del empleado se marca `Secure` (solo HTTPS) y se apaga `/docs`.
