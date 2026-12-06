# Puesta en marcha: Fly.io + Cloudflare R2

Guía para dejar el portal andando en internet, con copia diaria de la base fuera del servidor.
Las cuentas, las tarjetas y las claves las carga la persona responsable; nada de eso va al
repositorio.

## Qué se arma y cuánto cuesta

| Pieza | Qué es | Costo estimado |
|---|---|---|
| Máquina en Fly.io | `shared-cpu-1x` con 256 MB, siempre prendida, en São Paulo (`gru`) | ~USD 2,2/mes |
| Volumen en Fly.io | Disco de 1 GB donde vive `tasty.db` | ~USD 0,15/mes |
| Bucket en Cloudflare R2 | 30 copias comprimidas de la base (pocos MB) | USD 0 (plan gratuito de 10 GB) |
| **Total** | | **~USD 2,5/mes** de uso, lejos del tope de USD 10 |

Precios vistos en diciembre de 2026 en las páginas de [Fly.io](https://fly.io/pricing/) y
[Cloudflare R2](https://developers.cloudflare.com/r2/pricing/).

**Plan de Fly:** se eligió **Free**, que incluye USD 5 de uso por mes, así que el uso de arriba
debería quedar cubierto. Si un mes se pasa de USD 5, Fly cambia solo a Pay As You Go y la app
sigue andando; solo se paga el excedente. El plan Free permite una sola persona administradora
y soporte solo por el foro: si hace falta sumar a alguien de Tasty o tener soporte por mail,
pasar a Pay As You Go. Revisar la factura del primer mes.

## 1. Cloudflare R2 (destino de las copias)

1. Crear la cuenta en [cloudflare.com](https://dash.cloudflare.com/sign-up). Para activar R2
   Cloudflare puede pedir un medio de pago aunque el uso quede dentro del plan gratuito.
2. En **R2 Object Storage → Create bucket**, crear un bucket llamado, por ejemplo,
   `tasty-backups`. Dejarlo privado (es el valor por defecto).
3. En **R2 → Manage API tokens → Create API token**:
   - Permisos: **Object Read & Write**.
   - Alcance: **solo el bucket `tasty-backups`**.
4. Anotar en un lugar seguro (se muestran una sola vez):
   - **Access Key ID** y **Secret Access Key** del token.
   - **Account ID** (aparece en la portada de R2).

## 2. Fly.io (el servidor)

1. Crear la cuenta en [fly.io](https://fly.io/app/sign-up) y elegir el plan Free (ver arriba).
2. Instalar la herramienta `fly` en Windows (PowerShell):

   ```powershell
   iwr https://fly.io/install.ps1 -useb | iex
   ```

3. Entrar y crear la app (desde la carpeta `pagina-pedidos`). Si `tasty-pedidos` ya está
   tomado, elegir otro nombre y cambiarlo también en la línea `app =` de `fly.toml`:

   ```powershell
   fly auth login
   ```

   ```powershell
   fly apps create tasty-pedidos
   ```

4. Crear el volumen de 1 GB en São Paulo (Fly avisa que un solo volumen no tiene réplica: está
   bien, para eso están las copias en R2):

   ```powershell
   fly volumes create tasty_datos --region gru --size 1
   ```

5. Cargar los secretos de a uno, en una ventana de PowerShell aparte. Generar la clave de
   sesión con `.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"` y
   reemplazar cada valor:

   ```powershell
   fly secrets set -a tasty-pedidos --stage TASTY_SECRET_KEY=<clave generada>
   fly secrets set -a tasty-pedidos --stage TASTY_R2_ACCOUNT_ID=<account id>
   fly secrets set -a tasty-pedidos --stage TASTY_R2_ACCESS_KEY_ID=<access key id>
   fly secrets set -a tasty-pedidos --stage TASTY_R2_SECRET_ACCESS_KEY=<secret access key>
   fly secrets set -a tasty-pedidos --stage TASTY_R2_BUCKET=tasty-backups
   fly secrets list -a tasty-pedidos
   ```

   Al final, borrar el historial de PowerShell para que las claves no queden guardadas:
   `Remove-Item (Get-PSReadLineOption).HistorySavePath`. El Account ID de Cloudflare es la tira
   de 32 caracteres que aparece en la dirección del panel (`dash.cloudflare.com/<account id>/...`).

   Si falta alguna variable de R2 la app no arranca en producción, a propósito: sin ellas no
   habría copias fuera del servidor.

6. Desplegar:

   ```powershell
   fly deploy
   ```

   Al terminar, la app queda en `https://tasty-pedidos.fly.dev` (o el nombre elegido). Al
   arrancar aplica las migraciones y, como todavía no hay copias, hace la primera.

7. Crear el primer usuario de Tasty (pide la contraseña dos veces):

   ```powershell
   fly ssh console
   ```

   y adentro de la consola (donde dice `root@...:/srv#`, no en PowerShell):

   ```sh
   tasty crear-usuario-tasty rocio
   exit
   ```

   Usar siempre el comando `tasty` (y no `python -m app.cli`) dentro del servidor: corre con el
   usuario de la app y los archivos que cree en `/data` no quedan a nombre de root.

## 3. Despliegue automático desde GitHub

Con esto, cada push a `main` que pasa los tests se despliega solo.

1. Crear un token que solo sirva para desplegar esta app:

   ```powershell
   fly tokens create deploy --expiry 8760h
   ```

2. En GitHub: **Settings → Secrets and variables → Actions → New repository secret**, con
   nombre `FLY_API_TOKEN` y el token como valor. Vence en un año: anotar la fecha para
   renovarlo.

Sin ese secreto el workflow corre igual y saltea el despliegue con un aviso.

## 4. Copias de seguridad

- **Automáticas:** la app revisa cada hora y, si la última copia tiene 24 h o más, hace una
  nueva con la API de backup de SQLite, la comprime y la sube a R2. Quedan las últimas 30.
- **Panel:** en **Copias de seguridad** se ve la fecha de la última copia, se puede hacer una en
  el momento y descargar la base comprimida. Si pasan más de 36 h sin copia, aparece un aviso.
- **Desde la consola** (`fly ssh console`):

  ```sh
  tasty listar-backups
  tasty backup
  tasty restaurar-backup tasty-20261206-030000.db.gz
  ```

  `restaurar-backup` pide escribir `restaurar` para confirmar, guarda la base actual en
  `/data/resguardos/` y reemplaza los datos. Después reiniciar la app con
  `fly apps restart tasty-pedidos` para que aplique las migraciones si la copia era de una
  versión anterior.

Fly además guarda instantáneas diarias del volumen (`fly volumes snapshots list <id>`), que sirven
como segunda red si algo falla con R2.

## 5. Antes del piloto: simulacro de restauración

Probar que una copia de R2 se puede recuperar, sin tocar producción, en la computadora:

1. Hacer una copia desde el panel (**Hacer una copia ahora**).
2. En `pagina-pedidos`, crear `.env` con las mismas variables `TASTY_R2_*` y una base de prueba:

   ```
   TASTY_DATABASE_URL=sqlite:///./data/simulacro.db
   TASTY_R2_ACCOUNT_ID=...
   TASTY_R2_ACCESS_KEY_ID=...
   TASTY_R2_SECRET_ACCESS_KEY=...
   TASTY_R2_BUCKET=tasty-backups
   ```

3. Crear la base vacía, listar las copias y restaurar la última:

   ```powershell
   .venv\Scripts\alembic upgrade head
   ```

   ```powershell
   .venv\Scripts\python -m app.cli listar-backups
   ```

   ```powershell
   .venv\Scripts\python -m app.cli restaurar-backup <nombre de la última copia>
   ```

4. Levantar la app local (`.venv\Scripts\uvicorn app.main:app`), entrar al panel y comprobar que
   están las empresas, los menús y los pedidos.
5. Borrar `data/simulacro.db` y sacar las claves de R2 del `.env` local.

## 6. Piloto con la primera empresa

1. En el panel: cargar los feriados del año, los platos y guarniciones, y el menú de las
   próximas semanas.
2. Crear la empresa con su dirección y horario, y abrir sus fechas de entrega.
3. Si la empresa va a tener un admin, crearle el usuario en **Usuarios** y pasarle la
   contraseña por un canal privado.
4. Copiar el link de la empresa y mandarlo por el grupo de la empresa. Cada empleado entra,
   pone su nombre y elige.
5. Durante la primera semana, mirar todos los días **Pedidos** después del cierre de las 17:00
   y **Copias de seguridad** para confirmar que la copia diaria se hace.

## Problemas comunes

- **La app no arranca:** `fly logs` muestra el motivo. Los más comunes son la falta de
  `TASTY_SECRET_KEY` (o que tenga menos de 32 caracteres) o de alguna variable `TASTY_R2_*`.
- **El aviso de copia atrasada no se va:** buscar `Falló el backup automático` en `fly logs`.
  Suele ser un token de R2 vencido o sin permiso sobre el bucket.
- **Se llenó el disco:** `fly volumes extend <id> --size 2` agranda el volumen sin perder datos.
