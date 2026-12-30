# Cómo está armado el sistema

Punto de entrada a la documentación técnica. Describe el código al 30/12/2026.

| Documento | Qué responde |
|---|---|
| [requerimientos.md](requerimientos.md) | Qué tiene que hacer el sistema y por qué (RF, RN, decisiones) |
| **arquitectura.md** (este) | Cómo se conectan las piezas |
| [api.md](api.md) | Qué endpoints hay, quién los usa, qué reciben y qué devuelven |
| [servicios.md](servicios.md) | Qué hace cada función de cada módulo |
| [agentes.md](agentes.md) | Cómo se divide el trabajo entre agentes, y pendientes detectados |
| [despliegue.md](despliegue.md) | Cómo se pone en marcha y se mantiene en Fly.io |

## Vista general

Es **una sola aplicación** FastAPI, no varios servicios: sirve la API, las páginas y la copia
diaria desde un único proceso, con una base SQLite en un archivo.

```mermaid
flowchart TD
    E["Empleado (celular)<br/>semana.html, registro.html"] -->|cookie| R
    P["Tasty y admins (panel)<br/>panel.html"] -->|JWT| R
    R["routers/: reciben el pedido HTTP"] --> D["deps.py: quién sos y qué podés"]
    R --> S["servicios.py: reglas de negocio"]
    R --> O["salidas.py: Word, Excel, CSV, reparto"]
    S --> C["cierre.py: cálculo del cierre"]
    S --> M["models.py: tablas"]
    O --> M
    M --> DB[("SQLite")]
    B["backups.py: copia diaria"] --> DB
    B --> R2[("Cloudflare R2")]
```

## Capas

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Páginas | `app/paginas/`, `app/static/` | HTML, CSS y JavaScript sin compilación. Piden los datos a la API. |
| Entrada HTTP | `app/routers/`, `app/schemas.py` | Validar la forma de los datos, aplicar permisos y armar la respuesta. |
| Permisos | `app/deps.py`, `app/seguridad.py`, `app/intentos.py` | Identificar a quien llama; contraseñas, tokens y límite de intentos. |
| Negocio | `app/servicios.py`, `app/cierre.py` | Menú, entregas, feriados, cierres y pedidos. |
| Informes | `app/salidas.py` | Comanda, etiquetas, reparto y exportaciones. |
| Datos | `app/models.py`, `app/db.py`, `alembic/` | Tablas, conexión y migraciones. |
| Operación | `app/backups.py`, `app/cli.py`, `app/config.py`, `app/main.py`, Docker, Fly, CI | Copias, consola, configuración, arranque y despliegue. |

La división no es estricta: las operaciones simples (empresas, empleados, usuarios, platos,
registro de empleados) están resueltas directamente en su router, sin pasar por `servicios.py`.

## Recorrido de un pedido

Un empleado guarda su vianda del martes:

1. `empleado.js` llama a `PUT /api/mi/pedidos/{fecha_id}` con plato, guarnición y comentario.
2. `deps.empleado_actual` lo identifica por la cookie. Si está de baja, o su empresa inactiva: `401`.
3. `routers/mi.pedir` comprueba que la entrega sea de su empresa. Si no: `404`.
4. `servicios.guardar_pedido` verifica en orden: misma empresa, empleado activo, día sin cerrar,
   plato en el menú, guarnición activa (o ninguna, si el plato no lleva) y pedido no entregado. Lo que el pedido ya tenía se puede
   conservar aunque esté pausado.
5. Crea el pedido (`201`) o modifica el que ya tenía (`200`).

Tasty usa la misma función desde `PUT /api/fechas/{fecha_id}/pedidos/{empleado_id}`, con
`autor="tasty"`: es lo que le permite saltear el cierre, y solo el cierre.

## Conceptos que conviene tener claros

**Fecha de entrega.** Es la combinación empresa + día. Sin ella no se puede pedir. Guarda su
propio horario, copiado de la empresa al crearla: cambiar después el horario de la empresa no
modifica las entregas ya abiertas.

**Menú.** Es común a todas las empresas. El de un día se arma con los especiales de esa fecha más
los fijos de su semana, solo platos activos. Las guarniciones son todas las activas.

**Semana heredada.** Una semana sin armar *muestra* los fijos de la última armada. Queda armada (y
deja de seguir a la anterior) la primera vez que alguien llama a `GET /api/menu/semanas/{fecha}`.
Ese `GET` escribe en la base, y el panel lo usa en "Menú de la semana" **y también en "Pedidos"**.

**Cierre.** Se guarda calculado en cada entrega (`cierre_at`). Se recalcula al cargar o quitar
feriados y en cada arranque del contenedor, solo para fechas de hoy en adelante sin cierre manual.
En el instante exacto del cierre ya está cerrado.

**Horas.** En la base, `cierre_at` va en UTC sin zona. La API lo devuelve en hora de Argentina.
La hora actual entra por la dependencia `Ahora`, que los tests reemplazan por un reloj fijo.

**Estados del pedido.** `confirmado → entregado` o `confirmado → cancelado`. No hay vuelta atrás
desde *entregado*. Después de cancelar se puede pedir de nuevo: se crea otro pedido y el cancelado
queda como historial, salvo que se quite la entrega, que borra sus cancelados.

## Tablas

| Tabla | Qué guarda | Restricciones destacadas |
|---|---|---|
| `empresa` | Clientes y su token de invitación | Nombre y token únicos |
| `usuario_interno` | Tasty y admins de empresa | Un `tasty` no lleva empresa; un `admin_empresa` sí. `sesion_version` permite cerrar sus sesiones. |
| `empleado` | Personas y su token personal | Token único; el nombre **no** es único en la base |
| `plato`, `guarnicion` | Catálogo | Nombre único |
| `menu_semana`, `menu_fijos` | Fijos de cada semana | Una fila por lunes |
| `especial` | Platos que se suman un día | Clave: fecha + plato |
| `feriado` | Días sin entrega | Clave: fecha |
| `fecha_entrega` | Días de entrega por empresa | Una por empresa y fecha |
| `pedido` | Viandas pedidas | Un solo pedido no cancelado por empleado y entrega |

Empresas, empleados, usuarios, platos y guarniciones no se borran desde la API: se desactivan.

## Arranque

En el contenedor, `docker-entrypoint.sh` entrega `/data` al usuario de la app, corre las
migraciones, recalcula los cierres y levanta Uvicorn. Al importar `app/main.py` se valida la
configuración: en producción no arranca con una clave de sesión insegura, ni con copias automáticas
y sin R2. Si las copias automáticas están prendidas, queda una tarea que revisa cada hora.

En local, `uvicorn` solo levanta la app: las migraciones se corren a mano (ver el README).

## Tests

`pytest` corre todo; al escribir este documento son 298 tests, con 99 % de cobertura de `app/`.
Cubren el backend y que las páginas se sirvan; **el JavaScript no tiene tests automáticos**.

| Archivo | Cubre |
|---|---|
| `test_api_admin.py` | Empresas, empleados, catálogo, entregas, cierres y feriados |
| `test_api_menu.py` | Fijos, especiales y semana del panel |
| `test_api_pedidos.py` | Semana del empleado, pedidos, cierre y estados |
| `test_auth.py` | Login, permisos por rol, links y cookie |
| `test_intentos.py` | Límite de contraseñas mal puestas |
| `test_salidas.py` | Comanda, etiquetas, Excel, CSV y reparto |
| `test_backups.py` | Copias, retención, restauración, R2 simulado y consola |
| `test_cierre.py`, `test_models.py`, `test_migraciones.py` | Regla de cierre, restricciones y que migraciones y modelos coincidan |
| `test_paginas.py`, `test_health.py` | Páginas, estáticos, cabeceras y chequeo de vida |

`tests/conftest.py` crea una base en memoria, un usuario de Tasty, un reloj controlable y el
escenario `base` (dos empresas, tres empleados y un menú).
