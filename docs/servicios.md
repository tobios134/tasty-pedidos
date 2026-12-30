# Módulos y funciones

Qué hace cada función del backend. Los endpoints están en [api.md](api.md) y la vista general en
[arquitectura.md](arquitectura.md). Las que empiezan con `_` son internas de su módulo.

## `servicios.py` · reglas de negocio

Es el corazón del sistema. Salvo donde se aclara, las funciones que modifican datos hacen su propio
`commit`. Los errores de negocio se lanzan como `NoEncontrado`, `Conflicto` o `ReglaNegocio`.

### Utilidades

| Función | Qué hace |
|---|---|
| `nuevo_token` | Token aleatorio para links de empresa y de empleado |
| `obtener` | Busca por id o lanza `NoEncontrado` |
| `confirmar` | Hace `commit`; traduce **cualquier** error de integridad al mensaje de duplicado que recibe |
| `hoy_local` | Fecha de hoy en Argentina a partir de una hora UTC |
| `dia_txt` | Fecha para mensajes: `7/12` |
| `lunes_de`, `dias_de_semana` | Lunes de una fecha; los cinco días desde un lunes |

### Cierre y feriados

| Función | Qué hace |
|---|---|
| `feriados` | Conjunto de fechas feriadas |
| `cierre_por_regla` | Cierre automático de una fecha, en UTC, con la hora y los días configurados |
| `cierre_manual_a_utc` | Convierte un cierre fijado a mano; sin zona, lo toma como hora argentina |
| `recalcular_cierres` | Actualiza las entregas de hoy en adelante sin cierre manual. Devuelve cuántas cambió. **No hace `commit`.** |
| `agregar_feriado` | Carga un feriado y recalcula. Rechaza duplicados y días con entregas. |
| `quitar_feriado` | Lo borra y recalcula |

### Catálogo

| Función | Qué hace |
|---|---|
| `aplicar_datos_plato` | Copia los datos en un plato nuevo o existente. Si no lleva guarnición, vacía la que tenía por defecto. **No hace `commit`.** |

### Menú semanal

| Función | Qué hace |
|---|---|
| `_platos_para_menu` | Convierte ids en platos, sin repetidos; rechaza inexistentes, y pausados salvo que ya estuvieran en ese menú |
| `_semana_anterior` | Última semana armada antes de un lunes |
| `fijos_vigentes` | Fijos de la semana o, si no está armada, los heredados. Solo lee. |
| `obtener_o_crear_semana` | Devuelve la semana; si falta, la **crea** copiando los fijos heredados |
| `especiales_de` | Especiales de una fecha |
| `guarniciones_activas` | Guarniciones disponibles |
| `menu_del_dia` | Lo que se puede pedir (`MenuDia`): especiales + fijos, sin repetir ni pausados |
| `_platos_por_dia` | Platos que se ofrecen en cada fecha; se usa para comparar antes y después |
| `_verificar_sin_pedidos_afectados` | Rechaza un cambio que saque del menú un plato que se ofrecía y tiene pedidos. Los pausados no cuentan. |
| `definir_fijos` | Reemplaza los fijos y verifica los pedidos de esa semana |
| `definir_especiales` | Reemplaza los especiales de un día hábil y verifica sus pedidos |
| `semana_panel` | Arma la semana para el panel (`DiaPanel`, `EntregaDia`). Usa `obtener_o_crear_semana`, así que puede escribir. |

### Entregas por empresa

| Función | Qué hace |
|---|---|
| `crear_fecha` | Abre una entrega. Pide empresa activa, día hábil y que no exista. Calcula el cierre o usa el manual. |
| `actualizar_fecha` | Cambia horario o cierre; `cierre_manual=None` vuelve a la regla |
| `eliminar_fecha` | La quita si no tiene pedidos activos, junto con sus cancelados |

### Pedidos

| Función | Qué hace |
|---|---|
| `pedido_activo` | Pedido no cancelado de un empleado para una entrega |
| `_eleccion` | Valida plato y guarnición contra el menú, o acepta los que ya tenía el pedido; resuelve la guarnición por defecto; rechaza guarnición en platos que no llevan |
| `guardar_pedido` | Crea o modifica. `autor` decide si se respeta el cierre. Devuelve el pedido y si es nuevo. |
| `cancelar_pedido` | Pasa a cancelado, solo desde confirmado |
| `entregar_pedido` | Pasa a entregado, solo desde confirmado |
| `entregar_fecha` | Entrega todos los confirmados de una fecha. Devuelve cuántos. |
| `semana` | Vista del empleado (`DiaSemana`): cinco días con entrega, menú, pedido y feriado |

## `cierre.py` · regla de cierre

Funciones puras, sin base de datos: reciben los feriados por parámetro.

| Función | Qué hace |
|---|---|
| `es_dia_habil` | Lunes a viernes y no feriado |
| `calcular_cierre` | Retrocede `dias_antes` y, si cae en no hábil, sigue hasta el hábil anterior |
| `a_utc_naive` | Pasa a UTC sin zona, el formato de la base |
| `esta_abierto` | Verdadero si todavía no llegó el cierre |

## `salidas.py` · archivos e informes

Solo lee la base. Las canceladas quedan afuera salvo que se pidan en la exportación, y ahí aparecen
solo en el detalle, nunca en los totales.

| Función | Qué hace |
|---|---|
| `pedidos_para_salida` | Consulta común: rango de hasta un año, ordenada por fecha, empresa y empleado |
| `texto_vianda`, `_vianda` | Une plato y guarnición: "Bife con papas asadas" |
| `etiquetas_docx` | Word A4, 2 columnas, Calibri 16, un párrafo por etiqueta |
| `_cantidad`, `_notas`, `_grupo_comanda`, `_bloque_comanda` | Piezas del texto de la comanda |
| `comanda_texto` | Comanda completa, sin nombres; opcionalmente con un bloque por empresa |
| `comanda_docx` | Pasa ese texto a Word |
| `_fila` | Columnas de un pedido para Excel y CSV. "No lleva" si el plato no lleva guarnición; "Sin guarnición" si se pidió sin ella. |
| `_agregar`, `_ajustar_columnas`, `_activos` | Auxiliares del Excel. `_agregar` evita que un texto se tome como fórmula. |
| `_hoja_consolidado`, `_hoja_por_persona`, `_hoja_por_dia` | Las tres hojas |
| `pedidos_xlsx` | Arma el Excel |
| `pedidos_csv` | CSV con `;` y BOM, protegido contra fórmulas |
| `reparto` | Paradas (`ParadaReparto`, `Vianda`) ordenadas por horario |

## `deps.py` · identidad y permisos

| Función | Qué hace |
|---|---|
| `get_ahora` | Hora actual en UTC (`Ahora`); los tests la reemplazan |
| `usuario_actual` | Usuario del JWT (`UsuarioActual`). Consulta la base en cada llamada, así que una baja o un cambio de contraseña cortan el acceso al instante. |
| `conexion_actual` | Dirección del visitante (`Conexion`), para limitar intentos. En producción sale de `Fly-Client-IP`; las IPv6 se agrupan por /64. |
| `solo_tasty` | Exige rol Tasty (`SoloTasty`) |
| `verificar_acceso_empresa` | Impide que un admin toque otra empresa (RN-07). **Hay que llamarla a mano en cada endpoint nuevo.** |
| `empleado_actual` | Empleado del token personal (`EmpleadoActual`) |

## `seguridad.py` · contraseñas y sesiones

| Función | Qué hace |
|---|---|
| `hashear_password` | Hash Argon2 |
| `_de_a_una`, `ServidorOcupado` | Las contraseñas se procesan de a una para cuidar la memoria; si la cola se llena o tarda, `503` |
| `verificar_password` | Compara; tarda parecido si el usuario no existe, para no delatarlo |
| `cambiar_password` | Pone la contraseña y suma 1 a `sesion_version`, lo que cierra las sesiones abiertas. No hace commit. |
| `crear_token` | JWT con id, rol, versión de sesión y vencimiento |
| `leer_token` | Id del usuario y versión de sesión, o `None` si es inválido o venció. El rol se toma de la base, no del token. |

## `intentos.py` · límite de contraseñas mal puestas

Los contadores viven en la memoria de la app.

| Función | Qué hace |
|---|---|
| `empezar_login` | Cuenta el intento antes de verificar la contraseña, o corta con `429` |
| `login_correcto` | Borra los errores del usuario en esa conexión; a la conexión solo le descuenta ese intento |
| `empezar_cambio_password`, `cambio_password_correcto` | Lo mismo para la contraseña actual, por usuario y conexión |
| `devolver_login`, `devolver_cambio_password` | Descuentan un intento que terminó en `503` sin verificarse |
| `Contador` | Errores recientes por clave, con caducidad y tope de memoria |
| `DemasiadosIntentos` | El `429`, con los minutos que faltan y `Retry-After` |
| `reiniciar` | Vacía los contadores (para los tests) |

## `backups.py` · copias de seguridad

`Almacen` es la interfaz (`subir`, `listar`, `bajar`, `borrar`) con dos implementaciones:
`AlmacenLocal` (carpeta) y `AlmacenR2` (Cloudflare; se crea con `desde_settings`).

| Función | Qué hace |
|---|---|
| `almacen_desde_settings` | R2 si están sus cuatro variables; si no, carpeta local |
| `ruta_de_la_base` | Archivo de la base; falla si no es SQLite en archivo |
| `nombre_de_backup`, `fecha_de_backup`, `es_nombre_de_backup` | Arman, leen y validan `tasty-AAAAMMDD-HHMMSS.db.gz` (UTC) |
| `copiar_base` | Copia consistente aunque la app esté escribiendo |
| `verificar_base` | Chequeo de integridad de SQLite |
| `copia_comprimida` | Copia, verifica y comprime |
| `hacer_backup` | Sube una copia y aplica la retención; una por vez |
| `aplicar_retencion` | Deja las últimas N |
| `ultimo_backup` | Fecha de la más nueva |
| `backup_si_hace_falta` | Copia solo si pasaron las horas configuradas |
| `restaurar` | Verifica la copia, resguarda la base actual y la reemplaza |
| `estado` | Resumen para el panel (`EstadoBackups`) |
| `ahora_utc` | Hora actual en UTC |
| `ciclo_automatico` | Revisa cada hora; un error se registra y no corta el ciclo |

## `cli.py` · consola

En el servidor, `tasty <comando>`; en local, `python -m app.cli <comando>`.

| Comando | Función | Qué hace |
|---|---|---|
| `crear-usuario-tasty` | `crear_usuario_tasty`, `_pedir_password` | Alta de un usuario de Tasty |
| `backup`, `listar-backups`, `restaurar-backup` | `_backups` | Copias; restaurar pide confirmación, salvo con `--si` |
| `recalcular-cierres` | `servicios.recalcular_cierres` | Aplica la regla vigente. Corre en cada arranque del contenedor. |

`main` interpreta los argumentos.

## Base de la aplicación

| Módulo | Contenido |
|---|---|
| `config.py` | `Settings` (variables `TASTY_*`), `validar_configuracion` (corta el arranque inseguro), `get_settings` (en caché: un cambio pide reiniciar) |
| `db.py` | `crear_engine`, `get_db` (sesión por pedido), `_configurar_sqlite` (claves foráneas y WAL) |
| `errores.py` | `ErrorDominio` y sus tres tipos: `NoEncontrado` 404, `Conflicto` 409, `ReglaNegocio` 422 |
| `main.py` | Une los routers. `lifespan` y `_revisar_backup` manejan la copia automática; `cabeceras_de_seguridad`, las cabeceras; `_error_dominio` convierte errores en JSON; `health` |
| `models.py` | Tablas, roles y estados. `_enum` guarda roles y estados como texto. |
| `schemas.py` | Entrada y salida de la API. `PedidoOut.de` arma la respuesta de un pedido; `_hora_local` pasa los cierres a hora argentina. |

## Auxiliares de los routers

Las funciones de cada endpoint están en [api.md](api.md). Las de apoyo son:

| Router | Función | Qué hace |
|---|---|---|
| `acceso` | `_empresa_por_invitacion` | Empresa activa de un token, o `404` |
| `acceso` | `_recordar` | Deja la cookie del empleado |
| `empresas` | `_empresa`, `_empleado` | Buscan y verifican el permiso del admin |
| `menu` | `_semana_out` | Arma la respuesta de la semana |
| `mi` | `_fecha_de_mi_empresa` | Trata una entrega ajena como inexistente |
| `salidas` | `_descarga`, `_rango_txt`, `_comanda` | Respuesta de archivo, nombre y texto de la comanda |
| `backups` | `get_respaldo`, `_almacen`, `_estado`, `_con_zona`, `_borrar_carpeta` | Almacén en uso, estado y limpieza de temporales |
| `paginas` | `_pagina` | Sirve un HTML sin caché |

## Frontend

| Archivo | Contenido |
|---|---|
| `comun.js` | Fechas y textos de cierre, `esc` (escapa todo dato antes de mostrarlo), `api` y `descargar` (llamadas), `avisar`, `copiar`, `linkWhatsapp` |
| `empleado.js` | Semana del empleado y la hoja para elegir: `cargar`, `render`, `abrir`, `pintarGuarni`, `guardar`, `cancelar` |
| `registro.js` | `mostrarRegistro` (link de empresa) y `entrarConLinkPersonal` |
| `panel.js` | Todo el panel. `pedir` agrega la sesión; `hacer` ejecuta, avisa y redibuja; `mostrarVista` elige la pantalla según el `#` de la URL |

| Pantalla del panel | Función | Ventanas asociadas |
|---|---|---|
| Pedidos | `vistaPedidos` | `formularioPedido`, `formularioCierre`, `formularioComanda`, `formularioEtiquetas`, `formularioExportar` |
| Hoja de reparto | `vistaReparto` | |
| Menú de la semana | `vistaMenu` | `buscadorDePlatos` |
| Platos y guarniciones | `vistaCatalogo` | |
| Empresas; Empleados (admin) | `vistaEmpresas`, `vistaEmpresa` | |
| Feriados | `vistaFeriados` | |
| Usuarios | `vistaUsuarios` | |
| Copias de seguridad | `vistaCopias` | |
