# Referencia de la API

Todos los endpoints de `app/routers/`. El detalle de campos también está en `/docs` (Swagger) con
la app en desarrollo; en producción se desactiva. Las reglas de fondo están en
[servicios.md](servicios.md).

## Convenciones

**Quién puede llamar**

| Marca | Significa | Cómo se identifica |
|---|---|---|
| Público | Cualquiera, o quien tenga el link | El token va en la URL |
| Empleado | Empleado activo de una empresa activa | Cookie `tasty_empleado` o header `X-Empleado-Token` (si van los dos, gana el header) |
| Sesión | Tasty o admin de empresa | `Authorization: Bearer <token>` |
| Tasty + admin | Tasty en todas; el admin solo en su empresa | Ídem |
| Tasty | Solo el equipo de Tasty | Ídem |

**Errores.** El motivo viene en `detail`, en español y listo para mostrar.

| Código | Cuándo |
|---|---|
| `401` | Sin sesión, vencida, usuario o empleado de baja, o empresa inactiva |
| `403` | Con sesión pero sin permiso |
| `404` | No existe, o un empleado consulta una entrega de otra empresa |
| `409` | Choca con el estado actual: duplicado, plato con pedidos, pedido ya entregado |
| `422` | Regla de negocio (`detail` es un texto) o datos mal formados (`detail` es una lista) |
| `429` | Demasiadas contraseñas mal puestas. `Retry-After` dice cuántos segundos hay que esperar. |
| `503` | Hay muchas contraseñas en cola. No se verificó nada ni cuenta como error: se prueba de nuevo en unos segundos. |

**Formatos.** Fechas `AAAA-MM-DD`, horas `HH:MM`. En los `PATCH` solo cambia lo que se envía.

## Sesión · `routers/auth.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `POST /api/auth/login` | Público | Recibe `usuario` y `password`. Devuelve `access_token` (12 h), `rol` y `empresa_id`. El `401` no aclara qué falló. Después de 5 errores con el mismo usuario desde la misma conexión, o 20 desde la misma conexión, `429` durante 15 minutos. |
| `GET /api/auth/yo` | Sesión | Datos del usuario conectado |
| `POST /api/auth/cambiar-password` | Sesión | Recibe `actual` y `nueva` (mínimo 8). Cierra todas las sesiones y devuelve lo mismo que el login, con un token nuevo para seguir. `429` después de 5 errores en `actual` desde la misma conexión. |

## Usuarios internos · `routers/usuarios.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `POST /api/usuarios` | Tasty | Crea un usuario `tasty` (sin empresa) o `admin_empresa` (con `empresa_id`) |
| `GET /api/usuarios` | Tasty | Lista; filtro `empresa_id` |
| `PATCH /api/usuarios/{usuario_id}` | Tasty | `activo` y/o `password`. Una contraseña nueva cierra las sesiones de ese usuario. Nadie se da de baja a sí mismo. |

## Entrada de empleados · `routers/acceso.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/invitacion/{token}` | Público | Nombre de la empresa del link |
| `POST /api/invitacion/{token}` | Público | Registra un empleado por `nombre` y deja la cookie. `409` si ya hay un activo con ese nombre. |
| `POST /api/acceso/{token}` | Público | Entra con el link personal y deja la cookie |
| `POST /api/mi/salir` | Público | Borra la cookie de ese navegador. El link personal sigue sirviendo. |

## Semana del empleado · `routers/mi.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/mi/semana` | Empleado | Lunes a viernes de la semana de `dia` (por defecto, hoy): entrega, si está abierto, menú, pedido y feriado |
| `PUT /api/mi/pedidos/{fecha_id}` | Empleado | Crea (`201`) o cambia (`200`) la vianda, hasta el cierre |
| `DELETE /api/mi/pedidos/{fecha_id}` | Empleado | Cancela la vianda, hasta el cierre |

`fecha_id` es el id de la **entrega**, no el del pedido. Cuerpo del `PUT` (el mismo que usa Tasty):

| Campo | Si se envía | Si se omite |
|---|---|---|
| `plato_id` | Obligatorio; tiene que estar en el menú del día o ser el que ya tenía el pedido | Error `422` |
| `guarnicion_id` | Un id (activa, o la que ya tenía el pedido), o `null` para pedir sin guarnición. Si el plato no lleva, solo se acepta `null` o la que ya tenía ese mismo pedido. | Usa la del plato, si tiene |
| `comentario` | Hasta 200 caracteres; vacío lo borra | Conserva el anterior |

## Empresas y empleados · `routers/empresas.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `POST /api/empresas` | Tasty | Crea la empresa y su token de invitación |
| `GET /api/empresas` | Tasty | Lista todas |
| `GET /api/empresas/{empresa_id}` | Tasty + admin | Datos y token de invitación |
| `PATCH /api/empresas/{empresa_id}` | Tasty | Nombre, dirección, horario, `activa` |
| `POST /api/empresas/{empresa_id}/regenerar-token` | Tasty + admin | Link nuevo; el anterior deja de servir |
| `POST /api/empresas/{empresa_id}/empleados` | Tasty + admin | Agrega un empleado con su link personal. No controla nombres repetidos. |
| `GET /api/empresas/{empresa_id}/empleados` | Tasty + admin | Lista; filtro `solo_activos` |
| `PATCH /api/empleados/{empleado_id}` | Tasty + admin | Renombra, da de baja o reactiva |
| `POST /api/empleados/{empleado_id}/regenerar-token` | Tasty + admin | Link personal nuevo; el anterior y sus cookies dejan de servir |

## Catálogo y feriados · `routers/catalogo.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `POST /api/platos` | Tasty | Crea un plato. Con `lleva_guarnicion: false`, la guarnición por defecto queda vacía. |
| `GET /api/platos` | Tasty | Lista; filtro `solo_activos` |
| `PATCH /api/platos/{plato_id}` | Tasty | Edita o pausa (`activo: false`). Deja de ofrecerse, pero los pedidos ya hechos se respetan. |
| `POST /api/guarniciones` | Tasty | Crea una guarnición |
| `GET /api/guarniciones` | Tasty | Lista; filtro `solo_activas` |
| `PATCH /api/guarniciones/{guarnicion_id}` | Tasty | Edita o pausa (`activa: false`), con el mismo criterio que los platos |
| `POST /api/feriados` | Tasty | Carga un feriado y recalcula cierres. `409` si hay entregas ese día. |
| `GET /api/feriados` | Tasty | Lista; filtro `anio` |
| `DELETE /api/feriados/{fecha}` | Tasty | Lo quita y recalcula cierres |

## Menú · `routers/menu.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/menu/semanas/{fecha}` | Tasty | Semana que contiene la fecha: fijos, especiales, entregas y cantidad de pedidos. **Si no existía, la crea.** |
| `PUT /api/menu/semanas/{fecha}/fijos` | Tasty | Reemplaza los fijos con `plato_ids`. `409` si saca un plato que se ofrecía y tiene pedidos. Un pausado solo se acepta si ya estaba. |
| `PUT /api/menu/dias/{fecha}/especiales` | Tasty | Reemplaza los especiales del día (solo días hábiles), con las mismas reglas |
| `GET /api/menu/dias/{fecha}` | Tasty | Lo que se puede pedir ese día |

## Entregas · `routers/fechas.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `POST /api/empresas/{empresa_id}/fechas` | Tasty | Abre una entrega: `fecha`, y opcionales `hora_entrega` y `cierre_manual`. Admite días pasados; no feriados ni fines de semana. |
| `GET /api/empresas/{empresa_id}/fechas` | Tasty | Lista; filtros `desde` y `hasta` |
| `GET /api/fechas/{fecha_id}` | Tasty | Una entrega |
| `PATCH /api/fechas/{fecha_id}` | Tasty | Cambia horario o cierre. `cierre_manual: null` vuelve al automático. |
| `DELETE /api/fechas/{fecha_id}` | Tasty | La quita si no tiene pedidos activos; borra también los cancelados |
| `POST /api/fechas/{fecha_id}/entregar` | Tasty | Marca entregados todos los confirmados. No controla que el día haya llegado. |

## Pedidos · `routers/pedidos.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/pedidos` | Tasty + admin | Lista, incluidos los cancelados; filtros `fecha`, `empresa_id`, `estado` |
| `PUT /api/fechas/{fecha_id}/pedidos/{empleado_id}` | Tasty | Crea o cambia el pedido de un empleado, aun cerrado |
| `POST /api/pedidos/{pedido_id}/cancelar` | Tasty | Cancela un pedido confirmado, aun cerrado |
| `POST /api/pedidos/{pedido_id}/entregar` | Tasty | Lo marca entregado (no se puede deshacer) |

## Salidas · `routers/salidas.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/salidas/comanda` | Tasty | Texto para la cocina, sin nombres. `fecha`; opcionales `empresa_id`, `por_empresa` |
| `GET /api/salidas/comanda.docx` | Tasty | La misma comanda en Word |
| `GET /api/salidas/etiquetas` | Tasty | Word con una etiqueta por vianda. `fecha`; opcionales `empresa_id`, `elaboracion` |
| `GET /api/salidas/pedidos.{formato}` | Tasty + admin | `xlsx` o `csv`. `desde`; opcionales `hasta`, `empresa_id`, `incluir_cancelados`. Un año como máximo. |
| `GET /api/salidas/reparto` | Tasty | Una parada por empresa con entrega esa `fecha` |

El consolidado "Para cocina" del panel no tiene endpoint: lo calcula `panel.js` (`consolidar`) a
partir de `GET /api/pedidos`.

## Copias de seguridad · `routers/backups.py`

| Endpoint | Quién | Qué hace |
|---|---|---|
| `GET /api/backups` | Tasty | Destino, cantidad, última copia y si está atrasada |
| `POST /api/backups` | Tasty | Hace una copia en el momento |
| `GET /api/backups/descargar` | Tasty | Descarga la base comprimida (`.db.gz`) |

Restaurar una copia solo se puede desde la consola (ver [despliegue.md](despliegue.md)).

## Páginas y sistema · `routers/paginas.py`, `main.py`

| Ruta | Qué devuelve |
|---|---|
| `GET /` | Semana del empleado |
| `GET /pedido/{empresa}/{token}` | Registro con el link de la empresa (el nombre de la empresa en la URL es decorativo) |
| `GET /acceso/{token}` | Entrada con el link personal |
| `GET /panel` | Panel de Tasty y admins |
| `GET /health` | `{"estado": "ok"}` si la app y la base responden |
| `/static/...` | CSS, JavaScript, tipografías y logo |
