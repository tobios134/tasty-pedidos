# Tasty Lunch · Portal de pedidos para empresas clientas

Documento de requerimientos (versión 0.2, 2026-12-06). Surge de la entrevista inicial con Rocío Rivera.

## 1. Idea general

Aplicación web privada (no pública, sin datos personales sensibles) para que los empleados de las empresas clientas de Tasty Lunch carguen su vianda para cada día de la semana, y para que el equipo de Tasty consulte, consolide y exporte esos pedidos. Hoy los pedidos se manejan en Excel y WhatsApp; este sistema los reemplaza para el canal "empresa". Se empieza con **una sola empresa clienta**.

## 2. Alcance

**Dentro:** empresas, empleados, menú semanal común (fijos y especiales), pedido semanal (lunes a viernes), cierre automático, panel Tasty, consolidados, etiquetas, exportación, despliegue con tests y CI.

**Fuera (por ahora):** precios, totales y cobros; emails y notificaciones; restricciones alimentarias y notas por vianda; migración de los Excel actuales (se empieza de cero); dominio propio; pago online.

## 3. Actores

| Actor | Descripción | Acceso |
|---|---|---|
| Empleado | Persona de una empresa clienta. | Link de invitación de su empresa. Se identifica con su nombre. |
| Admin de empresa | Contacto de la empresa clienta. | Usuario y contraseña. |
| Equipo Tasty | Cualquier integrante de Tasty. Un único rol con todos los permisos. | Usuario y contraseña. |

## 4. Requerimientos funcionales

**Empresas y acceso**
- RF-01. Tasty crea y edita empresas (nombre, dirección y horario de entrega por defecto).
- RF-02. Cada empresa tiene un link de invitación con token (`/pedido/<empresa>/<token>`). Tasty o el admin pueden regenerarlo (el anterior deja de funcionar).
- RF-03. El empleado entra por el link, escribe su nombre la primera vez y el sistema lo recuerda en ese navegador.
- RF-04. Si el empleado cambia de dispositivo o pierde el acceso, el admin de empresa o Tasty le restablece el acceso (regenera su vínculo).
- RF-05. Tasty y los admins de empresa se autentican con usuario y contraseña (JWT). Tasty crea los admins y puede restablecer contraseñas a mano.
- RF-06. El admin de empresa y Tasty pueden agregar empleados (cada uno recibe su link personal) y darlos de baja.

**Menú y fechas de entrega**
- RF-07. Tasty mantiene desde el panel un catálogo de platos (nombre, descripción corta, tipo, proteína, si lleva guarnición, guarnición por defecto, disponible o pausado) y de guarniciones (activas o pausadas).
- RF-08. Hay **un solo menú para todas las empresas**, armado por semana: **fijos de la semana** (se pueden pedir de lunes a viernes) y **especiales de cada día** (se suman a los fijos solo esa fecha). Una semana nueva arranca con los fijos de la última semana armada.
- RF-08b. Todas las guarniciones activas se ofrecen todos los días.
- RF-09. Tasty define qué días recibe entrega cada empresa (una tabla empresas × días de la semana). Una entrega sin pedidos se puede quitar.

**Pedidos**
- RF-10. El empleado ve la semana de lunes a viernes y, para cada día abierto, elige **un plato y una guarnición**.
- RF-11. Una vianda por empleado por día.
- RF-11c. El pedido puede llevar una **aclaración para la cocina** opcional (por ejemplo "sin aceto"), de hasta 200 caracteres. Se imprime en la etiqueta y sale en el panel, la hoja de reparto y el Excel. Tasty también la puede cargar o cambiar.
- RF-11b. Cada plato puede tener una **guarnición por defecto**, que se propone al pedirlo y siempre se ofrece en el menú del día. El empleado puede cambiarla por otra del menú o pedir sin guarnición.
- RF-11d. Tasty puede marcar que un plato **no lleva guarnición** (por ejemplo, pastel de papa). Al pedirlo no se ofrecen guarniciones y la API no las acepta. Un plato así no tiene guarnición por defecto. Si ya había pedidos con guarnición, se respetan. En la comanda y las etiquetas sale solo el plato; en el Excel y el CSV, "No lleva". Un pedido anterior que conserva su guarnición la sigue mostrando, y en ese caso la comanda cuenta los demás como "Solo el plato".
- RF-12. El empleado puede modificar o cancelar su pedido de un día hasta el cierre.
- RF-13. Pasado el cierre, el empleado solo ve su pedido; los cambios los pide a Tasty por WhatsApp.
- RF-13b. Tasty puede abrir entregas en días que ya pasaron y cargarles pedidos, para completar el mes (el menú de esa semana tiene que estar cargado).
- RF-14. Tasty puede crear, modificar y cancelar pedidos de cualquier empleado en cualquier momento, incluso cerrado el día.
- RF-15. Estados del pedido: **Confirmado → Entregado**, o **Cancelado**. Tasty marca entregado, individual o masivamente por fecha y empresa.
- RF-16. El admin de empresa ve el consolidado de los pedidos de su empresa.

**Salidas para Tasty**
- RF-17. Consolidado de cocina por fecha: unidades de cada plato y guarnición.
- RF-17b. **Comanda** para la cocina: cuántas viandas de cada plato, con sus guarniciones y las aclaraciones agrupadas, **nunca con nombres**. Todas juntas o separada por empresa; se copia como texto o se baja en Word. Solo Tasty.
- RF-18. Etiquetas nominales (una por vianda, con empleado y empresa) en Word A4 de 2 columnas, como el formato actual.
- RF-19. Listado de reparto por empresa y fecha, con dirección y horario.
- RF-20. Exportación a Excel/CSV de pedidos, filtrable por fecha y empresa.

## 5. Reglas de negocio

- RN-01. El cierre de cada día es a las **17:00 del día anterior** a la entrega. Si ese día es fin de semana o feriado, el cierre se corre al **día hábil anterior a las 17:00**. Ejemplos: martes cierra el lunes 17:00; miércoles, el martes 17:00; jueves, el miércoles 17:00; viernes, el jueves 17:00; lunes cierra el viernes anterior a las 17:00. La hora y los días de anticipación son configurables (`TASTY_CIERRE_HORA`, `TASTY_CIERRE_DIAS_ANTES`); al arrancar, la app recalcula con la regla vigente el cierre de las fechas futuras que no tienen cierre manual. Hasta diciembre de 2026 la regla era dos días antes.
- RN-09. Los feriados los carga Tasty en una tabla de feriados (sembrada una vez por año). No se puede abrir una fecha de entrega en feriado y los cierres se calculan según RN-01. Tasty puede ajustar a mano el cierre de una fecha puntual, para una o varias empresas, con "Cambiar cierre" en Pedidos, y volver al automático.
- RN-02. Un empleado tiene como máximo un pedido activo por fecha de entrega.
- RN-03. Solo se pide sobre fechas abiertas por Tasty para la empresa del empleado.
- RN-04. Solo se pueden elegir los platos del menú de ese día (especiales del día y fijos de la semana, disponibles) y guarniciones activas; ninguna si el plato no lleva (RF-11d). No se puede sacar del menú un plato que ya tiene pedidos activos ese día. Pausar un plato o una guarnición deja de ofrecerlos, pero **respeta los pedidos ya hechos**: ese pedido puede conservar su elección y cambiar lo demás, y no traba los cambios del menú. En pantalla, la guarnición pausada se conserva mientras se mantenga el plato; al cambiarlo se propone la del plato nuevo. Un plato pausado puede quedar en el menú donde ya estaba (sin ofrecerse, hasta reactivarlo), pero no sumarse a otro.
- RN-05. Cancelar no borra el pedido: pasa a estado Cancelado y queda en el historial.
- RN-06. Un empleado dado de baja no puede crear ni modificar pedidos, pero sus pedidos anteriores se conservan.
- RN-07. Un admin de empresa solo ve datos de su empresa.
- RN-08. La hora de cierre se evalúa en el servidor, en zona horaria `America/Argentina/Buenos_Aires`.

## 6. Requerimientos no funcionales

- RNF-01. **Costo:** infraestructura de hasta USD 10 por mes.
- RNF-02. **Simplicidad:** interfaz usable desde el celular, sin instalación, en español.
- RNF-03. **Seguridad:** HTTPS, contraseñas con Argon2, tokens largos y aleatorios, sin datos personales más allá del nombre.
- RNF-04. **Persistencia y backups:** base SQLite en disco persistente. Backup automático **diario** (como máximo 36 h entre copias), hecho con la API de backup de SQLite (no copiando el archivo en uso), a un almacenamiento externo S3-compatible, con retención de 30 copias y descarga manual desde el panel de Tasty. Se prueba una restauración antes del piloto.
- RNF-05. **Calidad:** tests automáticos (unitarios y de API) con pytest en cada push, mediante GitHub Actions. Lint con ruff.
- RNF-06. **Despliegue:** contenedor Docker, despliegue automático desde la rama principal cuando los tests pasan.
- RNF-07. **Evolución:** acceso a datos con SQLAlchemy y migraciones con Alembic, para pasar a Postgres sin reescribir.
- RNF-08. **Disponibilidad:** aceptable para un uso de baja carga (pocas decenas de usuarios).

## 7. Casos de uso principales

1. **Empleado carga su semana:** abre el link, se identifica, ve lunes a viernes, elige plato y guarnición en los días abiertos y confirma.
2. **Empleado modifica o cancela:** antes del cierre cambia su elección o la cancela.
3. **Tasty arma la semana:** revisa los fijos (que vienen de la semana anterior), suma los especiales de cada día y marca qué días recibe cada empresa.
4. **Tasty prepara la cocina:** al cierre, descarga el consolidado, las etiquetas y el listado de reparto.
5. **Tasty corrige fuera de plazo:** carga o cambia un pedido a pedido de un empleado por WhatsApp.
6. **Tasty marca entregas:** pasa los pedidos del día a Entregado.
7. **Admin de empresa gestiona su gente:** regenera el link, da de baja empleados y ve el consolidado.

## 8. Modelo de datos preliminar

- `empresa` (id, nombre, direccion, horario_entrega, token_invitacion, activa)
- `usuario_interno` (id, usuario, password_hash, rol: `tasty` | `admin_empresa`, empresa_id nullable, sesion_version)
- `empleado` (id, empresa_id, nombre, token_acceso, activo)
- `plato` (id, nombre, tipo, proteina, descripcion, lleva_guarnicion, guarnicion_default_id nullable, activo)
- `guarnicion` (id, nombre, tipo, activa)
- `fecha_entrega` (id, empresa_id, fecha, hora_entrega, cierre_at, cierre_manual): si `cierre_manual` es falso, el cierre se recalcula al cargar o quitar feriados
- `feriado` (fecha, descripcion)
- `menu_semana` (lunes) y `menu_fijos` (lunes, plato_id): fijos de cada semana, comunes a todas las empresas
- `especial` (fecha, plato_id): platos que se suman al menú solo esa fecha
- `pedido` (id, empleado_id, fecha_entrega_id, plato_id, guarnicion_id nullable, estado, creado_at, actualizado_at, creado_por)
  - Índice único parcial `(empleado_id, fecha_entrega_id)` donde `estado != 'cancelado'`.
  - `guarnicion_id` es opcional: por defecto se usa la del plato, y el empleado puede cambiarla o pedir sin guarnición.

*Implementado en `app/models.py` y las migraciones de `alembic/versions/`.*

Parte del catálogo sale de `menu_tasty.xlsx` (hojas *Platos completos* y *Guarniciones*), que se importa una vez como carga inicial del catálogo.

## 9. Arquitectura y despliegue

- **Backend:** FastAPI, SQLAlchemy, Alembic, pydantic-settings, PyJWT, pwdlib (Argon2), mismo stack que el TP.
- **Base de datos:** SQLite (un archivo) en disco persistente.
- **Frontend:** páginas HTML, CSS y JavaScript servidas por la misma app, sin paso de compilación. Empleados: celular primero, línea "viandas" de la guía de estilo. Panel de Tasty: computadora primero, línea "marca".
- **Hosting:** contenedor en Fly.io con un volumen persistente (ver 10e). URL del propio servicio, sin dominio propio.
- **CI/CD:** GitHub Actions (ruff, pytest con cobertura, build de Docker) y despliegue automático.
- **Documentación de la API:** Swagger en `/docs`, restringido o desactivado en producción.

## 10. Preguntas abiertas

- ~~Q-1~~ Resuelta: cierre 17:00 del día anterior (antes eran dos días), corrido al día hábil anterior si cae en fin de semana o feriado (RN-01).
- **Q-2.** Feriados: propuesta incorporada en RN-09, pendiente de confirmar.
- ~~Q-3~~ Resuelta: Fly.io (ver 10e).
- ~~Q-4~~ Resuelta: copia diaria a Cloudflare R2.

## 10b. Decisiones de la Etapa 3 (acceso)

- El empleado se registra con el link de la empresa escribiendo su nombre. Si ya hay un empleado **activo** con el mismo nombre (sin distinguir mayúsculas), se rechaza y se le indica pedir su link personal: así nadie se registra "encima" de un compañero.
- El navegador recuerda al empleado con una cookie `HttpOnly` y `SameSite=Lax` (y `Secure` en producción) durante 365 días.
- Tasty y los admins de empresa usan JWT con vencimiento de 12 h. Las contraseñas se guardan con Argon2.
- El primer usuario de Tasty se crea por consola (`python -m app.cli crear-usuario-tasty`).
- Límite de intentos: 5 contraseñas mal seguidas con el mismo usuario desde la misma conexión, o 20 desde la misma conexión con cualquier usuario, obligan a esperar 15 minutos desde el último error. Los errores dejan de contar a los 15 minutos. Se limita la conexión y no el usuario, para que nadie pueda dejar afuera a otra persona desde otro lado escribiendo mal su contraseña. Restablecer la contraseña no acorta la espera. "Cambiar mi contraseña" también se frena después de 5 errores en la contraseña actual, con una cuenta aparte.
- Las contraseñas se verifican de a una, porque Argon2 usa mucha memoria a propósito. Si se juntan muchos ingresos, algunos reciben "Probá de nuevo en unos segundos", que no cuenta como error.
- Cambiar o restablecer una contraseña cierra las sesiones abiertas de ese usuario. Quien usa "Cambiar mi contraseña" sigue adentro en ese navegador; si Tasty restablece la propia desde Usuarios, tiene que volver a entrar.

## 10c. Decisiones de la Etapa 4 (frontend)

- Diseño a partir de un mockup aprobado (`docs/mockup/index.html`) con la paleta y tipografías de la guía de estilo (Now para títulos y datos, Helvetica World para texto, solo peso Regular). Sin fotos de platos por ahora.
- La vianda elegida se muestra como una etiqueta marrón; el día sin elegir, como un recuadro celeste punteado. El tag de cierre es verde pantano. Sin rojo en la línea viandas.
- Pasado el cierre, el empleado ve un botón de WhatsApp (5491126768006) con el mensaje armado: nombre, empresa y día.
- El panel guarda la sesión (JWT) en el navegador. El admin de empresa solo ve Pedidos y Empleados.
- Seguridad de las páginas: solo recursos propios (Content-Security-Policy), `Referrer-Policy: no-referrer` para que los tokens de los links no viajen a otros sitios, y todo dato de la API se escapa antes de mostrarse.
- En la semana del empleado, un feriado sin entrega se muestra con la marca "Feriado" y su descripción (resuelto en la Etapa 6).

## 10d. Decisiones de la Etapa 5 (salidas)

- Etiquetas: mismo formato que el Word modelo de Tasty (A4, márgenes de 0,5", 2 columnas, Calibri 16, una etiqueta por párrafo que no se parte). Cada una lleva nombre y empresa, "F. Elab.: DD/MM/AAAA" y la vianda ("Plato con guarnición"; si el plato ya dice "con" o "relleno", la guarnición va después de una coma). Ordenadas por empresa y nombre; las canceladas no salen. La fecha de elaboración se elige al descargar (por defecto, la de entrega).
- Hoja de reparto: página imprimible del panel, una hoja por empresa, ordenadas por horario de entrega.
- Exportación: Excel con hojas "Consolidado por día" (cantidad de viandas de cada día), "Por persona" (cantidad de cada empleado en el rango) y "Por día" (el detalle de cada vianda); CSV con `;` y BOM para que Excel en español lo abra bien. Rango máximo de un año. El admin de empresa también puede exportar, solo su empresa.

## 10e. Decisiones de la Etapa 6 (despliegue y backups)

- Hosting en Fly.io: una máquina `shared-cpu-1x` de 256 MB siempre prendida en São Paulo y un volumen de 1 GB, unos USD 2,5 por mes de uso, cubiertos por el plan Free de Fly (USD 5 de uso por mes). Es para uso real, no solo para el piloto. Render quedaba en USD 7,25 o más (plan Starter más disco), porque su plan gratis no admite disco.
- Una sola máquina, porque SQLite no se comparte entre máquinas. El volumen tiene además instantáneas diarias de Fly.
- Copias: la app revisa cada hora y copia si la última tiene 24 h o más (API de backup de SQLite, gzip, R2, 30 copias). El panel avisa si pasan más de 36 h. En producción la app no arranca con copias automáticas y sin credenciales de R2.
- Restauración por consola (`tasty restaurar-backup`): pide confirmación y guarda la base anterior en `/data/resguardos/`.
- Despliegue automático desde `main` con un token de Fly limitado a esta app.

## 11. Etapas propuestas

1. **Base:** proyecto, estructura, modelos, migraciones, CI con tests, Docker.
2. **Núcleo:** empresas, catálogo, fechas y menú, pedidos con reglas de cierre.
3. **Acceso:** links de empleados, login de Tasty y admins.
4. **Frontend:** grilla semanal del empleado y panel Tasty.
5. **Salidas:** consolidado, etiquetas, reparto, exportación.
6. **Despliegue y cierre:** hosting, backups, prueba piloto con la primera empresa.
