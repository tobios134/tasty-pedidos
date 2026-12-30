# Cómo se divide el trabajo en agentes

Los agentes están configurados en `.claude/agents/` y las reglas comunes, en `CLAUDE.md`.

## Qué muestra el historial

En los 10 cambios de funcionalidad posteriores a la Etapa 6:

- `docs/requerimientos.md` cambió en 9 y `panel.js` en 6. Son los archivos donde más se chocaría.
- Casi todos cruzan capas. La aclaración para la cocina, por ejemplo, tocó la base, las reglas, la
  API, las etiquetas, las dos pantallas y los tests.

Por eso no conviene tener agentes sueltos que trabajen a la vez sobre lo mismo. Funciona mejor
**una sesión que coordina** y le pasa a cada especialista su parte, en orden.

## Los agentes

| Agente | Se ocupa de | Archivos propios |
|---|---|---|
| **nucleo** | Pedidos, menú, entregas, cierres, empresas, accesos y permisos | `servicios.py`, `cierre.py`, `errores.py`, `models.py`, `schemas.py`, `deps.py`, `seguridad.py`, `intentos.py`, `alembic/`, y los routers `mi`, `pedidos`, `menu`, `fechas`, `catalogo`, `empresas`, `usuarios`, `auth`, `acceso` |
| **salidas** | Comanda, etiquetas, reparto, Excel y CSV | `salidas.py`, `routers/salidas.py` |
| **frontend** | Panel y páginas del empleado | `app/paginas/`, `app/static/`, `routers/paginas.py`, `docs/mockup/` |
| **operaciones** | Copias, consola, configuración y despliegue | `backups.py`, `routers/backups.py`, `cli.py`, `config.py`, `db.py`, `main.py`, Docker, `fly.toml`, CI, `pyproject.toml`, `docs/despliegue.md` |
| **revisor** | Revisa sin editar: reglas RN/RF, permisos, tests y documentación | Ninguno (solo lectura) |
| **seguridad** | Revisa sin editar: que no se publique nada sensible, accesos, datos personales y configuración | Ninguno (solo lectura) |

Cada agente mantiene los tests de su área; `tests/conftest.py` es de **nucleo**. La sesión que
coordina es la única que edita `README.md` y `docs/`, salvo lo que la tabla asigna a un agente.

Accesos y permisos quedan en **nucleo** porque comparten modelos y esquemas con el resto y desde la
Etapa 6 cambiaron una sola vez. Si crecen, se
pueden separar.

## Cómo se trabaja un cambio

1. **Coordinación:** define el cambio y lo anota en los requerimientos.
2. **nucleo:** modelo, migración, regla, endpoint y tests. Deja fijo qué recibe y devuelve la API.
3. **salidas** y **frontend:** con eso definido, pueden trabajar en paralelo.
4. **revisor:** contrasta el resultado con los requerimientos y corre tests y lint.
5. **Coordinación:** actualiza la documentación y prueba en el navegador.
6. **seguridad:** mira todo lo que se va a subir. Recién después se propone el commit.

Un cambio de una sola área va directo a su agente y después al revisor.

## Cómo se usan

En una sesión de Claude Code abierta en este proyecto, se pide el cambio normalmente y la sesión
decide a quién delegar. También se puede nombrar al agente: "que `salidas` agregue el horario a las
etiquetas" o "pasale esto a `revisor`".

- `CLAUDE.md`: reglas para todos (permisos, push, migraciones, comprobaciones).
- `.claude/agents/<nombre>.md`: archivos, criterios e informe final de cada agente.

Los límites entre áreas son instrucciones, no un bloqueo técnico. `revisor` y `seguridad` no tienen
herramientas de edición, pero sí consola, para consultar y correr los tests. Si cambia el reparto de archivos, hay que
actualizar el agente y la tabla de arriba.

Para dos trabajos realmente independientes (por ejemplo, una mejora de copias y un cambio visual)
sirven sesiones separadas, cada una en su propia copia de trabajo y su rama.

Más adelante, si `panel.js` (más de 1.200 líneas) sigue siendo el cuello de botella, conviene partirlo en
un archivo por pantalla. No hace falta para empezar.

## Pendientes detectados

Salieron de leer el código y se comprobaron con pruebas temporales contra la API, salvo donde se
aclara. El 1 (plato pausado con pedidos) y el 11 (el
buscador del menú perdía platos) ya se corrigieron. Los de seguridad no van acá, porque el
repositorio es público: están en `docs/privado/`, que git ignora.

| # | Qué pasa | Área | Prioridad |
|---|---|---|---|
| 2 | Mirar una semana futura la deja armada: si después se cambian los fijos de una anterior, la futura conserva los viejos. En el panel pasa también al elegir una fecha lejana en Pedidos. | nucleo | Alta |
| 3 | "Entregado" no se puede deshacer y se puede marcar en días que no llegaron. Un clic equivocado deja esos pedidos bloqueados. | nucleo + frontend | Media |
| 4 | Tasty o el admin pueden agregar un empleado con el nombre de otro activo; el registro por link sí lo impide. | nucleo | Media |
| 5 | Cambiar los fijos solo revisa pedidos de esa semana, no los de semanas siguientes que los heredan. No debería pasar desde el panel, que arma la semana al abrirla; sí usando la API. | nucleo | Baja |
| 6 | Enviar `null` en un campo obligatorio por `PATCH` da un mensaje de duplicado equivocado, o un error 500 en empleados. | nucleo | Baja |
| 9 | Los requerimientos mencionan una importación inicial desde `menu_tasty.xlsx`, pero no hay código para eso en el repositorio. | coordinación | A confirmar |
| 10 | El JavaScript no tiene tests automáticos. | frontend | Media |
