# Tasty Lunch · Portal de pedidos

App FastAPI con SQLite y frontend sin compilación. Código, mensajes y documentación en español
rioplatense, con palabras simples.

Antes de cambiar algo, leer lo que corresponda: `docs/requerimientos.md` (reglas RF y RN),
`docs/arquitectura.md` (cómo se conecta todo), `docs/api.md` (endpoints), `docs/servicios.md`
(funciones) y `docs/agentes.md` (reparto del trabajo y pendientes).

## Reparto del trabajo

La sesión principal coordina. Los especialistas están en `.claude/agents/`: `nucleo`, `salidas`,
`frontend`, `operaciones`, `revisor` y `seguridad` (los dos últimos no editan).

- Un cambio que cruza áreas va en orden: `nucleo` define reglas y API; después `salidas` y
  `frontend`, que pueden ir en paralelo; al final `revisor`. Si es de una sola área, va directo a
  su agente y después a `revisor`. Un arreglo mínimo lo puede hacer la sesión principal.
- Al delegar, pasar el pedido completo: el agente no ve la conversación.
- Cada agente edita solo sus archivos. Si necesita otro, no lo toca: lo informa al terminar.
- Solo la sesión principal edita `CLAUDE.md`, `.claude/`, `README.md` y `docs/`, salvo
  `docs/despliegue.md` (`operaciones`) y `docs/mockup/` (`frontend`). Actualiza la documentación
  en el mismo cambio.

## Reglas

- El repositorio es público. Antes de proponer un commit pasa `seguridad`. Nada de claves, bases,
  copias, planillas ni datos de personas. Las debilidades sin corregir se anotan en `docs/privado/`
  (git lo ignora), no en la documentación.
- No hacer commit sin que Rocío lo pida, ni push a `main` sin su OK explícito: un push que pasa
  los tests se despliega solo a producción si está cargado `FLY_API_TOKEN`.
- No tocar producción (`fly`, R2) ni restaurar copias sin su OK. No leer ni mostrar claves o `.env`.
- Una sola migración en curso a la vez.
- Todo endpoint nuevo define quién lo usa y tiene un test de que los demás no pueden. Si acepta
  admins de empresa, llama a `verificar_acceso_empresa`.
- La comanda de cocina nunca lleva nombres de personas.
- En el frontend, todo dato de la API pasa por `esc` antes de ir a HTML.
- La hora actual entra por la dependencia `Ahora`. En la base, `cierre_at` va en UTC sin zona.

## Comprobar antes de terminar

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

Mientras se trabaja alcanza con los tests del área (`-m pytest tests/test_salidas.py --no-cov`);
al cerrar el cambio se corre todo. El JavaScript no tiene tests: se prueba en el navegador.
