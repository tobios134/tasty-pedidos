// Panel de Tasty (y de los admins de empresa). Una sola página con vistas por #hash.
import {
  api, avisar, cap, cierreCorto, copiar, descargar, esc, fechaCorta, fechaLarga, hora, hoyISO,
  lunesDe, nombreDia, normalizar, numeroDia, proximoHabil, rangoSemana, sumarDias,
  textoCierre, yaPaso, diaDeSemana,
} from "./comun.js";

const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];
const vista = $("#vista");

const TIPOS = ["Clásico", "Light", "Tarta"];
const PROTEINAS = ["Vegetariano", "Pollo", "Cerdo", "Carne", "Pescado"];
const CLAVE_TOKEN = "tasty_panel_token";

let token = localStorage.getItem(CLAVE_TOKEN);
let yo = null;
const esTasty = () => yo?.rol === "tasty";

// Lo que el panel recuerda mientras está abierto.
const estado = {
  fecha: null, // pedidos del día
  empresaId: "", // "" = todas
  lunesMenu: null,
  pestania: "platos",
  anioFeriados: Number(hoyISO().slice(0, 4)),
  nuevoPlato: null, // nombre sugerido al crear un plato desde el menú
};

// ---------------------------------------------------------------- API y sesión

async function pedir(url, opciones = {}) {
  const usado = token;
  try {
    return await api(url, { ...opciones, token });
  } catch (e) {
    if (e.status === 401) sesionVencida(usado);
    throw e;
  }
}

/** Ejecuta una acción del panel, avisa el resultado y vuelve a dibujar la vista. */
async function hacer(fn, mensajeOk, { redibujar = true } = {}) {
  try {
    await fn();
    if (mensajeOk) avisar(mensajeOk);
    if (redibujar) await mostrarVista();
    return true;
  } catch (e) {
    if (e.status !== 401) avisar(e.message);
    return false;
  }
}

/** La API rechazó el token. Si otra pestaña ya guardó uno nuevo, se recarga para seguir con ese. */
function sesionVencida(usado) {
  if (usado !== token) return; // respuesta atrasada de una sesión que ya se renovó en esta pestaña
  const guardado = localStorage.getItem(CLAVE_TOKEN);
  if (guardado && guardado !== token) location.reload();
  else cerrarSesion("Tu sesión venció. Volvé a entrar.");
}

function cerrarSesion(mensaje = "") {
  token = null;
  yo = null;
  localStorage.removeItem(CLAVE_TOKEN);
  cerrarModal();
  $("#app").hidden = true;
  $("#login").hidden = false;
  $("#login-error").textContent = mensaje;
  $("#l-password").value = "";
  $("#l-usuario").focus();
}

$("#form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const sesion = await api("/api/auth/login", {
      metodo: "POST",
      cuerpo: { usuario: $("#l-usuario").value.trim(), password: $("#l-password").value },
    });
    token = sesion.access_token;
    localStorage.setItem(CLAVE_TOKEN, token);
    await iniciar();
  } catch (err) {
    $("#login-error").textContent = err.message;
  }
});

$("#salir").addEventListener("click", () => cerrarSesion());

async function iniciar() {
  if (!token) return cerrarSesion();
  try {
    yo = await pedir("/api/auth/yo");
  } catch {
    return;
  }
  $("#login").hidden = true;
  $("#app").hidden = false;
  $("#yo-usuario").textContent = yo.usuario;
  if (esTasty()) {
    $("#yo-rol").textContent = "Equipo Tasty";
  } else {
    const empresa = await pedir(`/api/empresas/${yo.empresa_id}`).catch(() => null);
    $("#yo-rol").textContent = `Admin de ${empresa?.nombre ?? "tu empresa"}`;
  }
  pintarNav();
  await mostrarVista();
}

// ---------------------------------------------------------------- navegación

const SECCIONES_TASTY = [
  ["pedidos", "Pedidos"], ["menu", "Menú de la semana"], ["platos", "Platos y guarniciones"],
  ["empresas", "Empresas"], ["feriados", "Feriados"], ["usuarios", "Usuarios"],
  ["copias", "Copias de seguridad"],
];
const SECCIONES_ADMIN = [["pedidos", "Pedidos"], ["empleados", "Empleados"]];

const secciones = () => (esTasty() ? SECCIONES_TASTY : SECCIONES_ADMIN);
const ruta = () => location.hash.replace(/^#/, "").split("/");

function pintarNav() {
  $("#nav").innerHTML = secciones()
    .map(([id, titulo]) => `<a href="#${id}" data-seccion="${id}">${titulo}</a>`).join("");
}

const VISTAS = {
  pedidos: vistaPedidos, menu: vistaMenu, platos: vistaCatalogo, empresas: vistaEmpresas,
  feriados: vistaFeriados, usuarios: vistaUsuarios, empleados: () => vistaEmpresa(yo.empresa_id),
  reparto: vistaReparto, copias: vistaCopias,
};
// Vistas que no están en el menú lateral, y la sección que se marca al verlas.
const VISTAS_INTERNAS_TASTY = { reparto: "pedidos" };

async function mostrarVista() {
  if (!yo) return;
  let [seccion, id] = ruta();
  const interna = esTasty() ? VISTAS_INTERNAS_TASTY[seccion] : undefined;
  if (!interna && !secciones().some(([s]) => s === seccion)) seccion = "pedidos";
  const marcada = interna ?? seccion;
  $$("#nav a").forEach((a) => {
    if (a.dataset.seccion === marcada) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const desplazamiento = window.scrollY;
  try {
    if (seccion === "empresas" && id) await vistaEmpresa(Number(id));
    else await VISTAS[seccion]();
    window.scrollTo(0, desplazamiento);
  } catch (e) {
    if (e.status !== 401) {
      vista.innerHTML = `<div class="cab-pag"><h1>No se pudo cargar</h1></div><p class="error-txt">${esc(e.message)}</p>`;
    }
  }
}

window.addEventListener("hashchange", () => {
  window.scrollTo(0, 0);
  mostrarVista();
});

// ---------------------------------------------------------------- ventana modal

let alCerrarModal = null;
let focoPrevio = null;

function abrirModal(titulo, html, { alCerrar } = {}) {
  focoPrevio = document.activeElement;
  $("#modal-titulo").textContent = titulo;
  $("#modal-cuerpo").innerHTML = html;
  $("#velo").classList.add("abierto");
  $("#modal").classList.add("abierto");
  alCerrarModal = alCerrar ?? null;
  const primero = $("#modal-cuerpo input, #modal-cuerpo select, #modal-cuerpo button");
  (primero ?? $("#cerrar-modal")).focus();
  return $("#modal-cuerpo");
}

function cerrarModal() {
  if (!$("#modal").classList.contains("abierto")) return;
  $("#velo").classList.remove("abierto");
  $("#modal").classList.remove("abierto");
  const fn = alCerrarModal;
  alCerrarModal = null;
  focoPrevio?.focus?.();
  fn?.();
}

$("#cerrar-modal").addEventListener("click", cerrarModal);
$("#velo").addEventListener("click", cerrarModal);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") cerrarModal();
});

$("#mi-password").addEventListener("click", () => {
  const cuerpo = abrirModal("Cambiar mi contraseña", `
    <form class="form-modal" id="form-pass">
      <div class="campo"><label for="pa-actual">Contraseña actual</label>
        <input id="pa-actual" type="password" autocomplete="current-password" required></div>
      <div class="campo"><label for="pa-nueva">Contraseña nueva</label>
        <input id="pa-nueva" type="password" autocomplete="new-password" minlength="8" required>
        <small>Al menos 8 caracteres.</small></div>
      <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Cambiar contraseña</button></div>
    </form>`);
  $("#form-pass", cuerpo).addEventListener("submit", async (e) => {
    e.preventDefault();
    const ok = await hacer(async () => {
      // El cambio cierra todas las sesiones; esta sigue con el token nuevo que devuelve la API.
      const sesion = await pedir("/api/auth/cambiar-password", {
        metodo: "POST",
        cuerpo: { actual: $("#pa-actual").value, nueva: $("#pa-nueva").value },
      });
      token = sesion.access_token;
      localStorage.setItem(CLAVE_TOKEN, token);
    }, "Contraseña cambiada. Se cerraron tus otras sesiones.", { redibujar: false });
    if (ok) cerrarModal();
  });
});

// ---------------------------------------------------------------- datos de apoyo

const traerEmpresas = () => pedir("/api/empresas");
const traerPlatos = () => pedir("/api/platos");
const traerGuarniciones = () => pedir("/api/guarniciones");

function opcionesSelect(lista, elegido, { vacio } = {}) {
  const ops = lista.map(([valor, texto]) =>
    `<option value="${esc(valor)}" ${String(valor) === String(elegido ?? "") ? "selected" : ""}>${esc(texto)}</option>`);
  if (vacio !== undefined) ops.unshift(`<option value="">${esc(vacio)}</option>`);
  return ops.join("");
}

const linkEmpresa = (e) =>
  `${location.origin}/pedido/${encodeURIComponent(normalizar(e.nombre).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "empresa")}/${e.token_invitacion}`;
const linkPersonal = (empleado) => `${location.origin}/acceso/${empleado.token_acceso}`;

// =====================================================================
// PEDIDOS DEL DÍA
// =====================================================================

/** La guarnición de un pedido para mostrar; vacío si no tiene y el plato no lleva. */
const textoGuarni = (p) => p.guarnicion ?? (p.lleva_guarnicion ? "Sin guarnición" : "");

function consolidar(activos) {
  const porPlato = new Map();
  for (const p of activos) {
    const fila = porPlato.get(p.plato) ?? { plato: p.plato, total: 0, guarniciones: new Map() };
    fila.total += 1;
    const g = textoGuarni(p);
    if (g) fila.guarniciones.set(g, (fila.guarniciones.get(g) ?? 0) + 1);
    porPlato.set(p.plato, fila);
  }
  // Un plato que no lleva guarnición con algún pedido viejo que la conserva: igual que en la comanda.
  for (const { total, guarniciones } of porPlato.values()) {
    const conDetalle = [...guarniciones.values()].reduce((a, b) => a + b, 0);
    if (conDetalle && conDetalle < total) guarniciones.set("Solo el plato", total - conDetalle);
  }
  return [...porPlato.values()].sort((a, b) => b.total - a.total || a.plato.localeCompare(b.plato));
}

async function vistaPedidos() {
  estado.fecha ??= proximoHabil(hoyISO());
  const fecha = estado.fecha;
  if (!esTasty()) estado.empresaId = String(yo.empresa_id);

  const consulta = new URLSearchParams({ fecha });
  if (estado.empresaId) consulta.set("empresa_id", estado.empresaId);
  const [pedidos, empresas, semana] = await Promise.all([
    pedir(`/api/pedidos?${consulta}`),
    esTasty() ? traerEmpresas() : pedir(`/api/empresas/${yo.empresa_id}`).then((e) => [e]),
    esTasty() ? pedir(`/api/menu/semanas/${fecha}`) : null,
  ]);
  const nombreEmpresa = Object.fromEntries(empresas.map((e) => [e.id, e.nombre]));
  const dia = semana?.dias.find((d) => d.fecha === fecha);
  const entregas = (dia?.entregas ?? []).filter((e) => !estado.empresaId || String(e.empresa_id) === estado.empresaId);
  const activos = pedidos.filter((p) => p.estado !== "cancelado");
  const cancelados = pedidos.length - activos.length;
  const confirmados = pedidos.filter((p) => p.estado === "confirmado").length;
  const empresaSel = empresas.find((e) => String(e.id) === estado.empresaId);

  let sub;
  if (empresaSel) {
    const e = entregas[0];
    const horaEntrega = hora(e?.hora_entrega ?? empresaSel.horario_entrega);
    sub = [
      `Entrega en ${empresaSel.nombre}`,
      horaEntrega ? `a las ${horaEntrega}` : "",
      empresaSel.direccion ? `, ${empresaSel.direccion}` : "",
    ].join(" ").replace(" ,", ",");
    if (esTasty() && !e) sub = `${empresaSel.nombre} no tiene entrega este día.`;
  } else {
    sub = entregas.length
      ? `Entregas en ${entregas.map((e) => e.empresa).join(", ")}`
      : "No hay entregas este día.";
  }
  const mismoCierre = new Set(entregas.map((e) => e.cierre_at)).size === 1;
  const textoCierres = mismoCierre
    ? `${textoCierre(entregas[0].cierre_at)}. `
    : entregas.map((e) => `${e.empresa}: ${textoCierre(e.cierre_at).toLowerCase()}. `).join("");
  const estadoCierre = `${esc(textoCierres)}<b>${activos.length} ${activos.length === 1 ? "vianda" : "viandas"}</b>`;

  const filasConsolidado = consolidar(activos).map((f) => `
    <tr><td>${esc(f.plato)}</td><td class="n">${f.total}</td></tr>
    ${f.guarniciones.size ? `<tr class="sub"><td>${esc([...f.guarniciones].sort((a, b) => b[1] - a[1]).map(([g, n]) => `${g} ${n}`).join(", "))}</td><td></td></tr>` : ""}`).join("");

  const mostrarEmpresa = !estado.empresaId;
  const filasPedidos = pedidos.map((p) => `
    <tr>
      <td>${esc(p.empleado)}${mostrarEmpresa ? `<span class="guarni-celda">${esc(nombreEmpresa[p.empresa_id] ?? "")}</span>` : ""}</td>
      <td>${esc(p.plato)}${textoGuarni(p) ? `<span class="guarni-celda">${esc(textoGuarni(p))}</span>` : ""}${p.comentario ? `<span class="nota-celda">Nota: ${esc(p.comentario)}</span>` : ""}</td>
      <td><span class="chip ${p.estado}">${cap(p.estado)}</span>${p.creado_por === "tasty" ? '<span class="chip tasty" title="Cargado por Tasty">Tasty</span>' : ""}</td>
      <td>${esTasty() && p.estado === "confirmado" ? `<div class="acciones-fila">
        <button class="link" data-cambiar="${p.id}">Cambiar</button>
        <button class="link" data-entregar="${p.id}">Entregado</button>
        <button class="link" data-cancelar="${p.id}">Cancelar</button></div>` : ""}</td>
    </tr>`).join("");

  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>${esc(cap(fechaLarga(fecha)))}</h1><p class="sub">${esc(sub)}</p></div>
      <div class="filtros">
        ${esTasty() ? `<label class="solo-lectores" for="f-empresa">Empresa</label>
          <select id="f-empresa">${opcionesSelect(empresas.map((e) => [e.id, e.nombre]), estado.empresaId, { vacio: "Todas las empresas" })}</select>` : ""}
        <button class="btn btn-suave btn-chico" id="dia-anterior" aria-label="Día anterior">‹</button>
        <label class="solo-lectores" for="f-fecha">Fecha</label>
        <input id="f-fecha" type="date" value="${fecha}">
        <button class="btn btn-suave btn-chico" id="dia-siguiente" aria-label="Día siguiente">›</button>
      </div>
    </div>
    <div class="acciones">
      ${esTasty() && confirmados ? '<button class="btn btn-marca btn-chico" id="entregar-todo">Marcar todo entregado</button>' : ""}
      ${esTasty() && entregas.length ? '<button class="btn btn-suave btn-chico" id="cargar-pedido">Cargar un pedido</button>' : ""}
      ${esTasty() && entregas.length ? '<button class="btn btn-suave btn-chico" id="cambiar-cierre">Cambiar cierre</button>' : ""}
      ${esTasty() && activos.length ? `<button class="btn btn-suave btn-chico" id="comanda">Comanda</button>
        <button class="btn btn-suave btn-chico" id="etiquetas">Etiquetas (Word)</button>
        <a class="btn btn-suave btn-chico" href="#reparto">Hoja de reparto</a>` : ""}
      <button class="btn btn-suave btn-chico" id="exportar">Exportar Excel</button>
      <p class="estado-cierre">${estadoCierre}</p>
    </div>
    ${pedidos.length ? `<div class="columnas">
      <div class="bloque">
        <h2>Para cocina</h2>
        <table class="consolidado">
          <thead><tr><th>Plato</th><th class="n">Cant.</th></tr></thead>
          <tbody>${filasConsolidado || '<tr><td colspan="2" class="det">No quedan viandas activas.</td></tr>'}</tbody>
          <tfoot><tr><td>Total</td><td class="n">${activos.length}</td></tr></tfoot>
        </table>
      </div>
      <div class="bloque">
        <h2>Por persona <small>${pedidos.length} ${pedidos.length === 1 ? "pedido" : "pedidos"}${cancelados ? `, ${cancelados} ${cancelados === 1 ? "cancelado" : "cancelados"}` : ""}</small></h2>
        <table>
          <thead><tr><th>Empleado</th><th>Vianda</th><th>Estado</th><th><span class="solo-lectores">Acciones</span></th></tr></thead>
          <tbody>${filasPedidos}</tbody>
        </table>
      </div>
    </div>` : `<p class="estado-vacio">${entregas.length || !esTasty() ? "Todavía no hay pedidos para este día." : "Ese día no hay entregas. Las abrís desde Menú de la semana."}</p>`}`;

  const irA = (nueva) => { estado.fecha = nueva; mostrarVista(); };
  $("#f-fecha").addEventListener("change", (e) => e.target.value && irA(e.target.value));
  $("#dia-anterior").addEventListener("click", () => {
    let d = sumarDias(fecha, -1);
    while ([0, 6].includes(diaDeSemana(d))) d = sumarDias(d, -1);
    irA(d);
  });
  $("#dia-siguiente").addEventListener("click", () => irA(proximoHabil(sumarDias(fecha, 1))));
  $("#f-empresa")?.addEventListener("change", (e) => { estado.empresaId = e.target.value; mostrarVista(); });

  $("#entregar-todo")?.addEventListener("click", () => {
    if (!window.confirm(`¿Marcar como entregadas las ${confirmados} viandas confirmadas?`)) return;
    hacer(() => Promise.all(entregas.map((e) => pedir(`/api/fechas/${e.fecha_entrega_id}/entregar`, { metodo: "POST" }))),
      "Viandas marcadas como entregadas.");
  });
  $("#cargar-pedido")?.addEventListener("click", () => formularioPedido({ fecha, entregas, pedidos }));
  $("#cambiar-cierre")?.addEventListener("click", () => formularioCierre({ fecha, entregas, automatico: dia.cierre }));
  $("#comanda")?.addEventListener("click", () => formularioComanda(fecha));
  $("#etiquetas")?.addEventListener("click", () => formularioEtiquetas(fecha, activos.length));
  $("#exportar").addEventListener("click", () => formularioExportar(fecha));

  const porId = Object.fromEntries(pedidos.map((p) => [p.id, p]));
  $$("[data-entregar]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => pedir(`/api/pedidos/${b.dataset.entregar}/entregar`, { metodo: "POST" }),
      `Vianda de ${porId[b.dataset.entregar].empleado} entregada.`)));
  $$("[data-cancelar]").forEach((b) => b.addEventListener("click", () => {
    const p = porId[b.dataset.cancelar];
    if (!window.confirm(`¿Cancelar la vianda de ${p.empleado}?`)) return;
    hacer(() => pedir(`/api/pedidos/${p.id}/cancelar`, { metodo: "POST" }), `Vianda de ${p.empleado} cancelada.`);
  }));
  $$("[data-cambiar]").forEach((b) => b.addEventListener("click", () =>
    formularioPedido({ fecha, entregas, pedidos, pedido: porId[b.dataset.cambiar] })));
}

/** Mueve hasta cuándo se puede pedir para un día puntual, o lo devuelve a la regla de siempre. */
function formularioCierre({ fecha, entregas, automatico }) {
  // Llega en hora de Argentina: "2026-12-28T09:30:00-03:00".
  const actual = entregas[0].cierre_at;
  const varias = entregas.length > 1;
  const cuerpo = abrirModal(`Cierre del ${fechaCorta(fecha)}`, `
    <form class="form-modal" id="form-cierre">
      <p class="det">Hasta cuándo pueden pedir los empleados para este día. Los demás días no cambian.</p>
      ${varias ? `<fieldset class="grupo"><legend>Empresas</legend>${entregas.map((e) => `
        <label class="check"><input type="checkbox" name="ci-entrega" value="${e.fecha_entrega_id}" checked>
          ${esc(e.empresa)} <span class="det">(${esc(textoCierre(e.cierre_at).toLowerCase())})</span></label>`).join("")}</fieldset>` : ""}
      <div class="dos">
        <div class="campo"><label for="ci-dia">Día</label><input id="ci-dia" type="date" value="${actual.slice(0, 10)}" max="${fecha}" required></div>
        <div class="campo"><label for="ci-hora">Hora</label><input id="ci-hora" type="time" value="${actual.slice(11, 16)}" required></div>
      </div>
      <div class="ficha-botones">
        <button class="btn btn-marca btn-chico" type="submit">Guardar cierre</button>
        ${entregas.some((e) => e.cierre_manual) ? '<button class="btn btn-suave btn-chico" id="ci-automatico" type="button">Volver al de siempre</button>' : ""}
      </div>
      <p class="det">El de siempre para este día: ${esc(cierreCorto(automatico))}.</p>
    </form>`);

  const guardar = async (cierre, mensaje) => {
    const ids = varias
      ? $$("input[name=ci-entrega]:checked", cuerpo).map((c) => c.value)
      : [entregas[0].fecha_entrega_id];
    if (!ids.length) return avisar("Elegí al menos una empresa.");
    const ok = await hacer(() => Promise.all(ids.map((id) =>
      pedir(`/api/fechas/${id}`, { metodo: "PATCH", cuerpo: { cierre_manual: cierre } }))), mensaje);
    if (ok) cerrarModal();
  };
  $("#form-cierre", cuerpo).addEventListener("submit", (e) => {
    e.preventDefault();
    // Sin zona horaria: el servidor lo toma como hora de Argentina.
    const cierre = `${$("#ci-dia", cuerpo).value}T${$("#ci-hora", cuerpo).value}:00`;
    if (yaPaso(`${cierre}-03:00`) && !window.confirm("Esa hora ya pasó: los empleados no van a poder pedir. ¿Guardar igual?")) return;
    guardar(cierre, `Cambiaste el cierre del ${fechaCorta(fecha)}.`);
  });
  $("#ci-automatico", cuerpo)?.addEventListener("click", () =>
    guardar(null, `El ${fechaCorta(fecha)} vuelve al cierre de siempre.`));
}

/** Carga o cambia el pedido de un empleado (Tasty puede hacerlo aunque el día esté cerrado). */
async function formularioPedido({ fecha, entregas, pedidos, pedido = null }) {
  const menu = await pedir(`/api/menu/dias/${fecha}`);
  let opcionesEmpleado = "";
  if (!pedido) {
    const listas = await Promise.all(entregas.map((e) =>
      pedir(`/api/empresas/${e.empresa_id}/empleados?solo_activos=true`).then((l) => l.map((x) => ({ ...x, entrega: e })))));
    const conPedido = new Set(pedidos.filter((p) => p.estado !== "cancelado").map((p) => p.empleado_id));
    const empleados = listas.flat().filter((x) => !conPedido.has(x.id));
    if (!empleados.length) return avisar("Todos los empleados de las empresas con entrega ya tienen su vianda.");
    opcionesEmpleado = empleados.map((x) =>
      `<option value="${x.id}" data-fe="${x.entrega.fecha_entrega_id}">${esc(x.nombre)}${entregas.length > 1 ? ` (${esc(x.entrega.empresa)})` : ""}</option>`).join("");
  }
  const platos = [...menu.especiales, ...menu.fijos];
  // Lo que ya pidió esta persona y Tasty pausó después: no viene en el menú, pero se puede conservar.
  const platoPausado = pedido && !platos.some((p) => p.id === pedido.plato_id)
    ? [{ id: pedido.plato_id, nombre: pedido.plato, lleva_guarnicion: pedido.lleva_guarnicion }] : [];
  const llevaGuarni = (platoId) =>
    [...platoPausado, ...platos].find((p) => String(p.id) === String(platoId))?.lleva_guarnicion ?? true;
  // La guarnición que ya pidió y no se ofrece más: la pausaron, o su plato ya no lleva.
  const guarniPausada = pedido?.guarnicion_id
    && !(llevaGuarni(pedido.plato_id) && menu.guarniciones.some((g) => g.id === pedido.guarnicion_id))
    ? [[pedido.guarnicion_id, `${pedido.guarnicion} (la que ya pidió, no se ofrece más)`]] : [];
  if (!platos.length && !platoPausado.length) return avisar("Ese día no tiene platos en el menú.");
  // La guarnición que no se ofrece más solo aparece con el plato que ya había pedido.
  const pintarGuarni = (raiz, platoId, elegida) => {
    const lleva = llevaGuarni(platoId);
    const conservable = String(platoId) === String(pedido?.plato_id) ? guarniPausada : [];
    const sinOpciones = !lleva && !conservable.length;
    const select = $("#fp-guarni", raiz);
    select.innerHTML = opcionesSelect([
      ...conservable,
      ...(lleva ? menu.guarniciones.map((g) => [g.id, g.nombre]) : []),
    ], elegida, { vacio: sinOpciones ? "No lleva guarnición" : "Sin guarnición" });
    select.disabled = sinOpciones;
  };
  const grupoPlatos = (titulo, lista) => (lista.length
    ? `<optgroup label="${titulo}">${opcionesSelect(lista.map((p) => [p.id, p.nombre]), pedido?.plato_id)}</optgroup>` : "");

  const cuerpo = abrirModal(pedido ? `Cambiar la vianda de ${pedido.empleado}` : `Cargar un pedido del ${fechaCorta(fecha)}`, `
    <form class="form-modal" id="form-pedido">
      ${pedido ? "" : `<div class="campo"><label for="fp-empleado">Empleado</label><select id="fp-empleado">${opcionesEmpleado}</select></div>`}
      <div class="campo"><label for="fp-plato">Plato</label>
        <select id="fp-plato">${pedido ? "" : '<option value="">Elegí un plato</option>'}${grupoPlatos("Lo que ya pidió (no se ofrece más)", platoPausado)}${grupoPlatos("Especiales del día", menu.especiales)}${grupoPlatos("Fijos de la semana", menu.fijos)}</select></div>
      <div class="campo"><label for="fp-guarni">Guarnición</label>
        <select id="fp-guarni"></select></div>
      <div class="campo"><label for="fp-comentario">Aclaración para la cocina</label>
        <input id="fp-comentario" maxlength="200" placeholder="Opcional. Por ejemplo: sin aceto" value="${esc(pedido?.comentario ?? "")}"></div>
      <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">${pedido ? "Guardar cambios" : "Cargar pedido"}</button></div>
    </form>`);
  pintarGuarni(cuerpo, pedido?.plato_id, pedido?.guarnicion_id);
  $("#fp-plato", cuerpo).addEventListener("change", (e) => {
    const p = platos.find((x) => String(x.id) === e.target.value);
    const def = menu.guarniciones.some((g) => g.id === p?.guarnicion_default_id) ? p.guarnicion_default_id : "";
    // Si vuelve a lo que ya había pedido y algo está pausado, se propone la guarnición del pedido.
    const conservar = String(pedido?.plato_id) === e.target.value && (platoPausado.length || guarniPausada.length);
    pintarGuarni(cuerpo, e.target.value, conservar ? pedido.guarnicion_id : def);
  });
  $("#form-pedido", cuerpo).addEventListener("submit", async (e) => {
    e.preventDefault();
    const platoId = $("#fp-plato", cuerpo).value;
    if (!platoId) return avisar("Elegí un plato.");
    const guarni = $("#fp-guarni", cuerpo).value;
    let empleadoId = pedido?.empleado_id;
    let feId = pedido?.fecha_entrega_id;
    if (!pedido) {
      const opcion = $("#fp-empleado", cuerpo).selectedOptions[0];
      empleadoId = opcion.value;
      feId = opcion.dataset.fe;
    }
    const ok = await hacer(() => pedir(`/api/fechas/${feId}/pedidos/${empleadoId}`, {
      metodo: "PUT",
      cuerpo: { plato_id: Number(platoId), guarnicion_id: guarni ? Number(guarni) : null, comentario: $("#fp-comentario", cuerpo).value },
    }), pedido ? "Vianda cambiada." : "Pedido cargado.");
    if (ok) cerrarModal();
  });
}

// =====================================================================
// SALIDAS: ETIQUETAS, EXCEL Y HOJA DE REPARTO
// =====================================================================

async function bajar(url) {
  const usado = token;
  try {
    const nombre = await descargar(url, usado);
    avisar(`Descargaste ${nombre}.`);
    return true;
  } catch (e) {
    if (e.status === 401) sesionVencida(usado);
    else avisar(e.message);
    return false;
  }
}

/** Lo que hay que cocinar: cantidades por plato y guarnición, con las aclaraciones, sin nombres. */
function formularioComanda(fecha) {
  const empresa = estado.empresaId;
  const cuerpo = abrirModal(`Comanda del ${fechaCorta(fecha)}`, `
    <div class="form-modal">
      ${empresa ? '<p class="det">Solo la empresa elegida arriba.</p>' : `<div class="segmentos" role="radiogroup" aria-label="Cómo armar la comanda">
        <label><input type="radio" name="cm-modo" value="juntas" checked> Todas juntas</label>
        <label><input type="radio" name="cm-modo" value="empresa"> Separada por empresa</label>
      </div>`}
      <div class="ficha-botones">
        <button class="btn btn-marca btn-chico" id="cm-copiar" type="button">Copiar texto</button>
        <button class="btn btn-suave btn-chico" id="cm-word" type="button">Descargar Word</button>
      </div>
      <pre class="comanda" id="cm-texto" tabindex="0">Cargando…</pre>
    </div>`);
  const consulta = () => {
    const q = new URLSearchParams({ fecha });
    if (empresa) q.set("empresa_id", empresa);
    if ($("input[name=cm-modo]:checked", cuerpo)?.value === "empresa") q.set("por_empresa", "true");
    return q;
  };
  const mostrar = async () => {
    try {
      $("#cm-texto", cuerpo).textContent = (await pedir(`/api/salidas/comanda?${consulta()}`)).texto;
    } catch (e) {
      $("#cm-texto", cuerpo).textContent = "";
      avisar(e.message);
    }
  };
  $$("input[name=cm-modo]", cuerpo).forEach((r) => r.addEventListener("change", mostrar));
  $("#cm-copiar", cuerpo).addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("#cm-texto", cuerpo).textContent);
      avisar("Copiaste la comanda.");
    } catch {
      window.getSelection().selectAllChildren($("#cm-texto", cuerpo));
      avisar("No se pudo copiar sola. Quedó seleccionada: copiala con Ctrl + C.");
    }
  });
  $("#cm-word", cuerpo).addEventListener("click", () => bajar(`/api/salidas/comanda.docx?${consulta()}`));
  mostrar();
}

function formularioEtiquetas(fecha, cantidad) {
  const empresa = estado.empresaId;
  const cuerpo = abrirModal(`Etiquetas del ${fechaCorta(fecha)}`, `
    <form class="form-modal" id="form-etiquetas">
      <p class="det">${cantidad} ${cantidad === 1 ? "etiqueta" : "etiquetas"}, una por vianda, ordenadas por empresa y nombre.
        Word A4 en 2 columnas, como las de siempre.</p>
      <div class="campo"><label for="et-elab">Fecha de elaboración</label>
        <input id="et-elab" type="date" value="${fecha}" required>
        <small>Es la que va en "F. Elab." de cada etiqueta.</small></div>
      <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Descargar etiquetas</button></div>
    </form>`);
  $("#form-etiquetas", cuerpo).addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = new URLSearchParams({ fecha, elaboracion: $("#et-elab", cuerpo).value || fecha });
    if (empresa) q.set("empresa_id", empresa);
    if (await bajar(`/api/salidas/etiquetas?${q}`)) cerrarModal();
  });
}

function formularioExportar(fecha) {
  const lunes = lunesDe(fecha);
  const cuerpo = abrirModal("Exportar pedidos", `
    <form class="form-modal" id="form-exportar">
      <div class="dos">
        <div class="campo"><label for="ex-desde">Desde</label><input id="ex-desde" type="date" value="${lunes}" required></div>
        <div class="campo"><label for="ex-hasta">Hasta</label><input id="ex-hasta" type="date" value="${sumarDias(lunes, 4)}" required></div>
      </div>
      <div class="campo"><label for="ex-formato">Formato</label>
        <select id="ex-formato">${opcionesSelect([["xlsx", "Excel (consolidado, por persona y por día)"], ["csv", "CSV"]], "xlsx")}</select></div>
      <label class="check"><input type="checkbox" id="ex-cancelados"> Incluir los pedidos cancelados</label>
      <p class="det">${estado.empresaId ? "Solo los pedidos de la empresa elegida." : "Pedidos de todas las empresas."}</p>
      <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Descargar</button></div>
    </form>`);
  $("#form-exportar", cuerpo).addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = new URLSearchParams({ desde: $("#ex-desde", cuerpo).value, hasta: $("#ex-hasta", cuerpo).value });
    if (estado.empresaId) q.set("empresa_id", estado.empresaId);
    if ($("#ex-cancelados", cuerpo).checked) q.set("incluir_cancelados", "true");
    if (await bajar(`/api/salidas/pedidos.${$("#ex-formato", cuerpo).value}?${q}`)) cerrarModal();
  });
}

async function vistaReparto() {
  estado.fecha ??= proximoHabil(hoyISO());
  const fecha = estado.fecha;
  const paradas = (await pedir(`/api/salidas/reparto?fecha=${fecha}`))
    .filter((p) => !estado.empresaId || String(p.empresa_id) === estado.empresaId);
  const total = paradas.reduce((n, p) => n + p.viandas.length, 0);

  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>Reparto del ${esc(fechaLarga(fecha))}</h1>
        <p class="sub">${paradas.length} ${paradas.length === 1 ? "parada" : "paradas"}, ${total} ${total === 1 ? "vianda" : "viandas"}. Cada empresa sale en una hoja aparte.</p></div>
      <div class="filtros no-imprimir">
        <a class="btn btn-suave btn-chico" href="#pedidos">Volver a pedidos</a>
        <button class="btn btn-marca btn-chico" id="imprimir">Imprimir</button>
      </div>
    </div>
    ${paradas.map((p) => `
      <section class="parada">
        <div class="parada-cab">
          <h2>${esc(p.empresa)}</h2>
          <p>${esc([p.direccion, p.hora_entrega ? `${hora(p.hora_entrega)} h` : ""].filter(Boolean).join(", ") || "Sin dirección cargada")}</p>
          <p class="parada-total">${p.viandas.length} ${p.viandas.length === 1 ? "vianda" : "viandas"}</p>
        </div>
        ${p.viandas.length ? `<div class="columnas">
          <table class="consolidado">
            <thead><tr><th>Vianda</th><th class="n">Cant.</th></tr></thead>
            <tbody>${p.consolidado.map(([v, n]) => `<tr><td>${esc(v)}</td><td class="n">${n}</td></tr>`).join("")}</tbody>
          </table>
          <table>
            <thead><tr><th class="casilla"><span class="solo-lectores">Entregada</span></th><th>Empleado</th><th>Vianda</th></tr></thead>
            <tbody>${p.viandas.map((v) => `<tr><td class="casilla">${v.estado === "entregado" ? "✓" : "☐"}</td>
              <td>${esc(v.empleado)}</td><td>${esc(v.vianda)}${v.comentario ? `<span class="nota-celda">Nota: ${esc(v.comentario)}</span>` : ""}</td></tr>`).join("")}</tbody>
          </table>
        </div>` : '<p class="estado-vacio">Esta empresa no tiene viandas ese día.</p>'}
      </section>`).join("") || '<p class="estado-vacio">Ese día no hay entregas.</p>'}`;
  $("#imprimir").addEventListener("click", () => window.print());
}

// =====================================================================
// MENÚ DE LA SEMANA
// =====================================================================

function lunesPorDefecto() {
  const hoy = hoyISO();
  // De jueves en adelante, lo que se arma es la semana próxima.
  return [0, 4, 5, 6].includes(diaDeSemana(hoy)) ? lunesDe(sumarDias(hoy, 4)) : lunesDe(hoy);
}

function chipPlato(p, { quitar } = {}) {
  return `<li class="chip-plato"><span>${esc(p.nombre)} ${p.tipo ? `<span class="tipo">${esc(p.tipo)}</span>` : ""}${p.activo ? "" : ' <span class="tipo">Pausado</span>'}</span>
    ${quitar ? `<button type="button" data-quitar="${p.id}" data-de="${quitar}" aria-label="Quitar ${esc(p.nombre)}">×</button>` : ""}</li>`;
}

// Los cambios de menú se guardan de a uno: cada uno manda la lista completa y tiene que partir de la
// anterior. La vista espera a que terminen antes de volver a leer la semana.
let turnoMenu = Promise.resolve();

async function vistaMenu() {
  await turnoMenu;
  estado.lunesMenu ??= lunesPorDefecto();
  const lunes = estado.lunesMenu;
  const [semana, empresas] = await Promise.all([pedir(`/api/menu/semanas/${lunes}`), traerEmpresas()]);
  const activas = empresas.filter((e) => e.activa);

  const columnas = semana.dias.map((d) => {
    const cerrado = yaPaso(d.cierre);
    const clases = ["esp-dia", d.feriado ? "feriado" : "", cerrado ? "cerrado" : ""].join(" ");
    const detalle = d.feriado ? d.feriado : textoCierre(d.cierre);
    return `<div class="${clases}">
      <h3>${esc(cap(fechaCorta(d.fecha)))}</h3>
      <p class="c">${esc(detalle)}</p>
      <ul class="chips">${d.especiales.map((p) => chipPlato(p, { quitar: d.fecha })).join("") || '<li class="c">Sin especiales</li>'}</ul>
      ${d.feriado ? "" : `<button class="agregar" data-destino="${d.fecha}">Agregar especial</button>`}
    </div>`;
  }).join("");

  const filasEntregas = activas.map((e) => `<tr><td>${esc(e.nombre)}</td>${semana.dias.map((d) => {
    if (d.feriado) return '<td class="feriado-celda">Feriado</td>';
    const entrega = d.entregas.find((x) => x.empresa_id === e.id);
    const cerrado = yaPaso(entrega?.cierre_at ?? d.cierre);
    const texto = entrega ? `${entrega.pedidos} ${entrega.pedidos === 1 ? "pedido" : "pedidos"}` : "Sin entrega";
    return `<td><label class="toggle${cerrado ? " cerrado" : ""}"><input type="checkbox" data-empresa="${e.id}" data-fecha="${d.fecha}"
      ${entrega ? `data-entrega="${entrega.fecha_entrega_id}" checked` : ""}><span>${texto}</span></label>${entrega?.cierre_manual ? `<span class="nota-celda">Cierre: ${esc(cierreCorto(entrega.cierre_at))}</span>` : ""}</td>`;
  }).join("")}</tr>`).join("");

  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>Menú ${esc(rangoSemana(lunes).replace(/^Del/, "del"))}</h1>
        <p class="sub">Vale para todas las empresas. Una semana nueva arranca con los fijos de la anterior.</p></div>
      <div class="filtros navegar-semana">
        <button class="btn btn-suave btn-chico" id="semana-anterior" aria-label="Semana anterior">‹</button>
        <button class="btn btn-suave btn-chico" id="semana-hoy">Esta semana</button>
        <button class="btn btn-suave btn-chico" id="semana-siguiente" aria-label="Semana siguiente">›</button>
      </div>
    </div>

    <section class="menu-bloque" aria-labelledby="t-fijos">
      <div class="menu-bloque-cab"><h2 id="t-fijos">Fijos de la semana</h2><p>Se pueden pedir de lunes a viernes.</p></div>
      <ul class="chips">${semana.fijos.map((p) => chipPlato(p, { quitar: "fijos" })).join("") || '<li class="det">Todavía no hay fijos esta semana.</li>'}</ul>
      <button class="agregar" data-destino="fijos">Agregar plato</button>
    </section>

    <section class="menu-bloque" aria-labelledby="t-especiales">
      <div class="menu-bloque-cab"><h2 id="t-especiales">Especiales de cada día</h2><p>Se suman a los fijos solo ese día.</p></div>
      <div class="especiales">${columnas}</div>
    </section>

    <section class="menu-bloque" aria-labelledby="t-entregas">
      <div class="menu-bloque-cab"><h2 id="t-entregas">Entregas de esta semana</h2>
        <p>Qué días recibe cada empresa. Las guarniciones activas del catálogo se ofrecen todos los días.</p></div>
      ${activas.length ? `<table class="entregas">
        <thead><tr><th>Empresa</th>${semana.dias.map((d) => `<th>${cap(nombreDia(d.fecha).slice(0, 3))} ${numeroDia(d.fecha)}</th>`).join("")}</tr></thead>
        <tbody>${filasEntregas}</tbody>
        <tfoot><tr><td>Cierre</td>${semana.dias.map((d) => `<td>${d.feriado ? "" : esc(cierreCorto(d.cierre))}</td>`).join("")}</tr></tfoot>
      </table>` : '<p class="estado-vacio">Primero cargá una empresa en <a href="#empresas">Empresas</a>.</p>'}
    </section>`;

  const irA = (l) => { estado.lunesMenu = l; mostrarVista(); };
  $("#semana-anterior").addEventListener("click", () => irA(sumarDias(lunes, -7)));
  $("#semana-siguiente").addEventListener("click", () => irA(sumarDias(lunes, 7)));
  $("#semana-hoy").addEventListener("click", () => irA(lunesDe(hoyISO())));

  // Los platos de cada lista: "fijos" o una fecha (especiales).
  const ids = { fijos: semana.fijos.map((p) => p.id) };
  for (const d of semana.dias) ids[d.fecha] = d.especiales.map((p) => p.id);
  const cambiarLista = (destino, armar) => {
    const guardado = turnoMenu.then(async () => {
      const nuevos = armar(ids[destino]);
      const url = destino === "fijos" ? `/api/menu/semanas/${lunes}/fijos` : `/api/menu/dias/${destino}/especiales`;
      await pedir(url, { metodo: "PUT", cuerpo: { plato_ids: nuevos } });
      ids[destino] = nuevos;
    });
    turnoMenu = guardado.catch(() => {}); // si uno falla, los siguientes se guardan igual
    return guardado;
  };

  $$("[data-quitar]").forEach((b) => b.addEventListener("click", () => {
    const id = Number(b.dataset.quitar);
    const destino = b.dataset.de;
    const nombre = b.getAttribute("aria-label").replace(/^Quitar /, "");
    hacer(() => cambiarLista(destino, (lista) => lista.filter((x) => x !== id)),
      destino === "fijos" ? `Quitaste ${nombre} de los fijos.` : `Quitaste ${nombre} del ${fechaCorta(destino)}.`);
  }));

  $$("[data-destino]").forEach((b) => b.addEventListener("click", () => {
    const destino = b.dataset.destino;
    const titulo = destino === "fijos" ? "Agregar a los fijos" : `Especial del ${fechaCorta(destino)}`;
    buscadorDePlatos(titulo, ids[destino], (id) => cambiarLista(destino, (lista) => [...lista, id]));
  }));

  $$(".entregas input[type=checkbox]").forEach((c) => c.addEventListener("change", () => {
    const empresa = activas.find((e) => String(e.id) === c.dataset.empresa);
    const dia = fechaCorta(c.dataset.fecha);
    if (c.checked) {
      hacer(() => pedir(`/api/empresas/${empresa.id}/fechas`, { metodo: "POST", cuerpo: { fecha: c.dataset.fecha } }),
        `${empresa.nombre} recibe entrega el ${dia}.`).then((ok) => { if (!ok) c.checked = false; });
    } else {
      hacer(() => pedir(`/api/fechas/${c.dataset.entrega}`, { metodo: "DELETE" }),
        `Quitaste la entrega de ${empresa.nombre} del ${dia}.`).then((ok) => { if (!ok) c.checked = true; });
    }
  }));
}

/** Buscador del catálogo para sumar un plato al menú. */
async function buscadorDePlatos(titulo, yaEstan, agregar) {
  const platos = (await traerPlatos()).filter((p) => p.activo);
  const elegidos = new Set(yaEstan);
  const cuerpo = abrirModal(titulo, `
    <label class="solo-lectores" for="q">Buscar plato</label>
    <input id="q" class="buscar-input" placeholder="Buscar en el catálogo: pollo, tarta, light…" autocomplete="off">
    <ul class="resultados" id="resultados"></ul>
    <p class="buscador-pie">¿No está? <button class="link" id="crear-plato">Crear plato nuevo</button></p>`,
  { alCerrar: () => mostrarVista() });
  let huboCambios = false;
  const resultados = $("#resultados", cuerpo);

  const pintar = () => {
    if (!resultados.isConnected) return; // terminó un guardado y ya hay otra ventana abierta
    const t = normalizar($("#q", cuerpo).value.trim());
    const lista = platos.filter((p) => !t || normalizar(`${p.nombre} ${p.tipo ?? ""} ${p.proteina ?? ""}`).includes(t));
    resultados.innerHTML = lista.length
      ? lista.map((p) => {
        const ya = elegidos.has(p.id);
        return `<li><button data-agregar="${p.id}" ${ya ? "disabled" : ""}><span>${esc(p.nombre)}</span>
          <span class="${ya ? "ya" : "det"}">${ya ? "Ya está" : esc([p.tipo, p.proteina].filter(Boolean).join(", "))}</span></button></li>`;
      }).join("")
      : `<li class="buscador-pie">No hay platos disponibles que coincidan con "${esc($("#q", cuerpo).value)}".</li>`;
    $$("[data-agregar]", cuerpo).forEach((b) => b.addEventListener("click", async () => {
      const id = Number(b.dataset.agregar);
      const ok = await hacer(() => agregar(id), `Agregaste ${platos.find((p) => p.id === id).nombre}.`, { redibujar: false });
      if (ok) {
        elegidos.add(id);
        huboCambios = true;
        pintar();
        if (resultados.isConnected) $("#q", cuerpo).focus();
      }
    }));
  };
  $("#q", cuerpo).addEventListener("input", pintar);
  $("#crear-plato", cuerpo).addEventListener("click", () => {
    estado.nuevoPlato = $("#q", cuerpo).value.trim();
    estado.pestania = "platos";
    alCerrarModal = null;
    cerrarModal();
    location.hash = "#platos";
  });
  pintar();
  if (!huboCambios) $("#q", cuerpo).focus();
}

// =====================================================================
// PLATOS Y GUARNICIONES
// =====================================================================

async function vistaCatalogo() {
  const [platos, guarniciones] = await Promise.all([traerPlatos(), traerGuarniciones()]);
  const nombreGuarni = Object.fromEntries(guarniciones.map((g) => [g.id, g.nombre]));
  const esPlatos = estado.pestania === "platos";

  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>Platos y guarniciones</h1>
        <p class="sub">${esPlatos
    ? `${platos.length} platos, ${platos.filter((p) => p.activo).length} disponibles para armar menús.`
    : `${guarniciones.length} guarniciones. Las activas se ofrecen todos los días.`}</p></div>
      <div class="filtros"><div class="pestanias" role="tablist">
        <button role="tab" data-pestania="platos" aria-selected="${esPlatos}">Platos</button>
        <button role="tab" data-pestania="guarniciones" aria-selected="${!esPlatos}">Guarniciones</button>
      </div></div>
    </div>
    <div class="acciones">
      <button class="btn btn-marca btn-chico" id="nuevo">${esPlatos ? "Agregar plato" : "Agregar guarnición"}</button>
      <label class="solo-lectores" for="filtro">Buscar</label>
      <input id="filtro" class="buscar-chico" placeholder="${esPlatos ? "Buscar plato" : "Buscar guarnición"}">
      ${esPlatos ? `<select id="filtro-tipo" aria-label="Tipo">${opcionesSelect(TIPOS.map((t) => [t, t]), "", { vacio: "Todos los tipos" })}</select>` : ""}
    </div>
    <div class="catalogo-layout">
      <table class="catalogo">
        <thead><tr>${esPlatos
    ? "<th>Plato</th><th>Tipo</th><th>Proteína</th><th>Guarnición por defecto</th><th>Estado</th>"
    : "<th>Guarnición</th><th>Estado</th>"}<th><span class="solo-lectores">Acciones</span></th></tr></thead>
        <tbody id="tabla"></tbody>
      </table>
      <form class="ficha" id="ficha" hidden></form>
    </div>`;

  $$("[data-pestania]").forEach((b) => b.addEventListener("click", () => {
    estado.pestania = b.dataset.pestania;
    mostrarVista();
  }));

  const pintarTabla = () => {
    const t = normalizar($("#filtro").value.trim());
    const tipo = $("#filtro-tipo")?.value ?? "";
    if (esPlatos) {
      $("#tabla").innerHTML = platos
        .filter((p) => (!t || normalizar(p.nombre).includes(t)) && (!tipo || p.tipo === tipo))
        .map((p) => `<tr class="${p.activo ? "" : "pausado"}">
          <td>${esc(p.nombre)}${p.descripcion ? `<span class="det">${esc(p.descripcion)}</span>` : ""}</td>
          <td>${esc(p.tipo ?? "")}</td><td>${esc(p.proteina ?? "")}</td>
          <td>${p.lleva_guarnicion ? esc(nombreGuarni[p.guarnicion_default_id] ?? "Ninguna") : "No lleva"}</td>
          <td><span class="estado-plato">${p.activo ? "Disponible" : "Pausado"}</span></td>
          <td><button class="link" data-editar="${p.id}">Editar</button></td></tr>`).join("")
        || '<tr><td colspan="6" class="det">No hay platos que coincidan.</td></tr>';
    } else {
      $("#tabla").innerHTML = guarniciones
        .filter((g) => !t || normalizar(g.nombre).includes(t))
        .map((g) => `<tr class="${g.activa ? "" : "pausado"}"><td>${esc(g.nombre)}</td>
          <td><span class="estado-plato">${g.activa ? "Activa" : "Pausada"}</span></td>
          <td><button class="link" data-editar="${g.id}">Editar</button></td></tr>`).join("")
        || '<tr><td colspan="3" class="det">No hay guarniciones que coincidan.</td></tr>';
    }
    $$("[data-editar]").forEach((b) => b.addEventListener("click", () => abrirFicha(Number(b.dataset.editar))));
  };

  const ficha = $("#ficha");
  const abrirFicha = (id, nombreSugerido = "") => {
    if (esPlatos) {
      const p = platos.find((x) => x.id === id) ?? {
        nombre: nombreSugerido, descripcion: "", tipo: "Clásico", proteina: "",
        lleva_guarnicion: true, guarnicion_default_id: null, activo: true,
      };
      ficha.innerHTML = `
        <h2>${id ? "Editar plato" : "Plato nuevo"}</h2>
        <div class="campo"><label for="p-nombre">Nombre</label><input id="p-nombre" required maxlength="200" value="${esc(p.nombre)}" placeholder="Ej.: Pollo al verdeo"></div>
        <div class="campo"><label for="p-desc">Descripción corta</label><input id="p-desc" maxlength="300" value="${esc(p.descripcion ?? "")}" placeholder="Ej.: Pata y muslo, con salsa de verdeo"><small>La ve el empleado debajo del nombre.</small></div>
        <div class="dos">
          <div class="campo"><label for="p-tipo">Tipo</label><select id="p-tipo">${opcionesSelect(TIPOS.map((t) => [t, t]), p.tipo, { vacio: "Sin tipo" })}</select></div>
          <div class="campo"><label for="p-prot">Proteína</label><select id="p-prot">${opcionesSelect(PROTEINAS.map((t) => [t, t]), p.proteina, { vacio: "Sin indicar" })}</select></div>
        </div>
        <div class="campo"><label for="p-guarni">Guarnición por defecto</label><select id="p-guarni" ${p.lleva_guarnicion ? "" : "disabled"}>${opcionesSelect(guarniciones.filter((g) => g.activa || g.id === p.guarnicion_default_id).map((g) => [g.id, g.nombre]), p.guarnicion_default_id, { vacio: "Ninguna" })}</select></div>
        <label class="check"><input type="checkbox" id="p-sin-guarni" aria-describedby="p-sin-guarni-ayuda" ${p.lleva_guarnicion ? "" : "checked"}> No lleva guarnición</label>
        <small class="det" id="p-sin-guarni-ayuda">Por ejemplo, pastel de papa. Al pedirlo no se ofrecen guarniciones.</small>
        <label class="check"><input type="checkbox" id="p-activo" ${p.activo ? "checked" : ""}> Disponible para armar menús</label>
        <div class="ficha-botones">
          <button class="btn btn-marca btn-chico" type="submit">Guardar plato</button>
          <button class="btn btn-suave btn-chico" type="button" id="cerrar-ficha">Cancelar</button>
        </div>`;
      let anterior = $("#p-guarni").value; // para reponerla si marcó la casilla sin querer
      $("#p-sin-guarni").addEventListener("change", (e) => {
        const defecto = $("#p-guarni");
        if (e.target.checked) anterior = defecto.value;
        defecto.value = e.target.checked ? "" : anterior;
        defecto.disabled = e.target.checked;
      });
    } else {
      const g = guarniciones.find((x) => x.id === id) ?? { nombre: "", activa: true };
      ficha.innerHTML = `
        <h2>${id ? "Editar guarnición" : "Guarnición nueva"}</h2>
        <div class="campo"><label for="g-nombre">Nombre</label><input id="g-nombre" required maxlength="200" value="${esc(g.nombre)}" placeholder="Ej.: Papas asadas"></div>
        <label class="check"><input type="checkbox" id="g-activa" ${g.activa ? "checked" : ""}> Se ofrece en el menú</label>
        <div class="ficha-botones">
          <button class="btn btn-marca btn-chico" type="submit">Guardar guarnición</button>
          <button class="btn btn-suave btn-chico" type="button" id="cerrar-ficha">Cancelar</button>
        </div>`;
    }
    ficha.dataset.id = id ?? "";
    ficha.hidden = false;
    $("#cerrar-ficha").addEventListener("click", () => { ficha.hidden = true; });
    ficha.querySelector("input").focus();
  };

  ficha.addEventListener("submit", (e) => {
    e.preventDefault();
    const id = ficha.dataset.id;
    let url;
    let cuerpo;
    let nombre;
    if (esPlatos) {
      nombre = $("#p-nombre").value.trim();
      url = "/api/platos";
      cuerpo = {
        nombre,
        descripcion: $("#p-desc").value.trim() || null,
        tipo: $("#p-tipo").value || null,
        proteina: $("#p-prot").value || null,
        lleva_guarnicion: !$("#p-sin-guarni").checked,
        guarnicion_default_id: $("#p-guarni").value ? Number($("#p-guarni").value) : null,
        activo: $("#p-activo").checked,
      };
    } else {
      nombre = $("#g-nombre").value.trim();
      url = "/api/guarniciones";
      cuerpo = { nombre, activa: $("#g-activa").checked };
    }
    if (!nombre) return avisar("Escribí el nombre.");
    hacer(() => pedir(id ? `${url}/${id}` : url, { metodo: id ? "PATCH" : "POST", cuerpo }),
      id ? `Guardaste los cambios de ${nombre}.` : `Agregaste ${nombre} al catálogo.`);
  });

  $("#nuevo").addEventListener("click", () => abrirFicha(null));
  $("#filtro").addEventListener("input", pintarTabla);
  $("#filtro-tipo")?.addEventListener("change", pintarTabla);
  pintarTabla();
  if (esPlatos && estado.nuevoPlato !== null) {
    abrirFicha(null, estado.nuevoPlato);
    estado.nuevoPlato = null;
  }
}

// =====================================================================
// EMPRESAS Y EMPLEADOS
// =====================================================================

async function vistaEmpresas() {
  const empresas = await traerEmpresas();
  vista.innerHTML = `
    <div class="cab-pag"><div><h1>Empresas</h1><p class="sub">Clientas que piden por el portal.</p></div></div>
    <div class="acciones"><button class="btn btn-marca btn-chico" id="nueva-empresa">Agregar empresa</button></div>
    <div class="catalogo-layout">
      <table>
        <thead><tr><th>Empresa</th><th>Entrega</th><th>Dirección</th><th>Estado</th><th><span class="solo-lectores">Acciones</span></th></tr></thead>
        <tbody>${empresas.map((e) => `<tr class="${e.activa ? "" : "fila-baja"}">
          <td><a href="#empresas/${e.id}">${esc(e.nombre)}</a></td><td>${esc(hora(e.horario_entrega))}</td>
          <td>${esc(e.direccion ?? "")}</td><td>${e.activa ? "Activa" : "Inactiva"}</td>
          <td><a class="link" href="#empresas/${e.id}">Ver empleados y links</a></td></tr>`).join("")
          || '<tr><td colspan="5" class="det">Todavía no hay empresas.</td></tr>'}</tbody>
      </table>
      <form class="ficha" id="ficha" hidden>
        <h2>Empresa nueva</h2>
        ${camposEmpresa({})}
        <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Guardar empresa</button>
          <button class="btn btn-suave btn-chico" type="button" id="cerrar-ficha">Cancelar</button></div>
      </form>
    </div>`;
  const ficha = $("#ficha");
  $("#nueva-empresa").addEventListener("click", () => { ficha.hidden = false; $("#e-nombre").focus(); });
  $("#cerrar-ficha").addEventListener("click", () => { ficha.hidden = true; });
  ficha.addEventListener("submit", (e) => {
    e.preventDefault();
    const datos = datosEmpresa();
    hacer(async () => {
      const nueva = await pedir("/api/empresas", { metodo: "POST", cuerpo: datos });
      location.hash = `#empresas/${nueva.id}`;
    }, `Agregaste ${datos.nombre}.`, { redibujar: false });
  });
}

function camposEmpresa(e) {
  return `
    <div class="campo"><label for="e-nombre">Nombre</label><input id="e-nombre" required maxlength="120" value="${esc(e.nombre ?? "")}"></div>
    <div class="campo"><label for="e-dir">Dirección de entrega</label><input id="e-dir" maxlength="200" value="${esc(e.direccion ?? "")}"></div>
    <div class="campo"><label for="e-hora">Horario de entrega</label><input id="e-hora" type="time" value="${esc(hora(e.horario_entrega))}"></div>`;
}

function datosEmpresa() {
  return {
    nombre: $("#e-nombre").value.trim(),
    direccion: $("#e-dir").value.trim() || null,
    horario_entrega: $("#e-hora").value || null,
  };
}

async function vistaEmpresa(id) {
  const [empresa, empleados] = await Promise.all([
    pedir(`/api/empresas/${id}`),
    pedir(`/api/empresas/${id}/empleados`),
  ]);
  const activos = empleados.filter((x) => x.activo);
  const link = linkEmpresa(empresa);

  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>${esc(esTasty() ? empresa.nombre : "Empleados")}</h1>
        <p class="sub">${esc([empresa.direccion, empresa.horario_entrega ? `entrega a las ${hora(empresa.horario_entrega)}` : ""].filter(Boolean).join(", ") || (esTasty() ? "Sin dirección cargada" : empresa.nombre))}${empresa.activa ? "" : " · Inactiva"}</p></div>
      ${esTasty() ? '<div class="filtros"><a class="btn btn-suave btn-chico" href="#empresas">Volver a empresas</a><button class="btn btn-suave btn-chico" id="editar-empresa">Editar datos</button></div>' : ""}
    </div>

    ${esTasty() ? `<form class="ficha bloque" id="ficha-empresa" hidden>
      <h2>Datos de la empresa</h2>${camposEmpresa(empresa)}
      <label class="check"><input type="checkbox" id="e-activa" ${empresa.activa ? "checked" : ""}> Activa (sus empleados pueden pedir)</label>
      <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Guardar cambios</button>
        <button class="btn btn-suave btn-chico" type="button" id="cerrar-ficha">Cancelar</button></div>
    </form>` : ""}

    <section class="bloque">
      <h2>Link para los empleados</h2>
      <p>Con este link cada empleado se registra con su nombre la primera vez. Pasalo por el grupo de la empresa.</p>
      <div class="link-copiar">
        <label class="solo-lectores" for="link-empresa">Link de la empresa</label>
        <input id="link-empresa" readonly value="${esc(link)}">
        <button class="btn btn-marca btn-chico" id="copiar-link">Copiar link</button>
        <button class="btn btn-suave btn-chico" id="regenerar-link">Generar uno nuevo</button>
      </div>
    </section>

    <section class="bloque">
      <h2>Empleados <small>${activos.length} ${activos.length === 1 ? "activo" : "activos"}</small></h2>
      <p>El link personal sirve para entrar desde otro celular o computadora sin registrarse de nuevo.</p>
      <table>
        <thead><tr><th>Nombre</th><th>Estado</th><th><span class="solo-lectores">Acciones</span></th></tr></thead>
        <tbody>${empleados.map((x) => `<tr class="${x.activo ? "" : "fila-baja"}">
          <td>${esc(x.nombre)}</td><td>${x.activo ? "Activo" : "De baja"}</td>
          <td><div class="acciones-fila">${x.activo ? `
            <button class="link" data-copiar="${x.id}">Copiar link personal</button>
            <button class="link" data-regenerar="${x.id}">Nuevo link personal</button>
            <button class="link" data-baja="${x.id}">Dar de baja</button>` : `
            <button class="link" data-alta="${x.id}">Reactivar</button>`}</div></td></tr>`).join("")
          || '<tr><td colspan="3" class="det">Todavía no se registró nadie. Pasales el link de arriba.</td></tr>'}</tbody>
      </table>
      <form class="form-linea" id="form-empleado">
        <label class="solo-lectores" for="nuevo-empleado">Nombre del empleado</label>
        <input id="nuevo-empleado" placeholder="Nombre y apellido" maxlength="120" required>
        <button class="btn btn-suave btn-chico" type="submit">Agregar empleado</button>
      </form>
      <p class="det">Al agregar a alguien se copia su link personal, listo para mandárselo solo a esa persona.</p>
    </section>`;

  const porId = Object.fromEntries(empleados.map((x) => [x.id, x]));
  $("#copiar-link").addEventListener("click", () => copiar(link, "Link de la empresa copiado."));
  $("#regenerar-link").addEventListener("click", () => {
    if (!window.confirm("El link actual va a dejar de funcionar para registrarse. Los empleados ya registrados siguen entrando igual. ¿Generar uno nuevo?")) return;
    hacer(() => pedir(`/api/empresas/${id}/regenerar-token`, { metodo: "POST" }), "Listo: hay un link nuevo para compartir.");
  });
  $$("[data-copiar]").forEach((b) => b.addEventListener("click", () => {
    const x = porId[b.dataset.copiar];
    copiar(linkPersonal(x), `Link personal de ${x.nombre} copiado.`);
  }));
  $$("[data-regenerar]").forEach((b) => b.addEventListener("click", () => {
    const x = porId[b.dataset.regenerar];
    if (!window.confirm(`Los dispositivos donde ${x.nombre} ya entró van a dejar de reconocerlo. ¿Generar un link personal nuevo?`)) return;
    hacer(async () => {
      const nuevo = await pedir(`/api/empleados/${x.id}/regenerar-token`, { metodo: "POST" });
      await copiar(linkPersonal(nuevo), `Link nuevo de ${x.nombre} copiado.`);
    });
  }));
  $$("[data-baja]").forEach((b) => b.addEventListener("click", () => {
    const x = porId[b.dataset.baja];
    if (!window.confirm(`${x.nombre} no va a poder pedir más. Sus pedidos anteriores quedan guardados. ¿Dar de baja?`)) return;
    hacer(() => pedir(`/api/empleados/${x.id}`, { metodo: "PATCH", cuerpo: { activo: false } }), `${x.nombre} quedó de baja.`);
  }));
  $$("[data-alta]").forEach((b) => b.addEventListener("click", () => {
    const x = porId[b.dataset.alta];
    hacer(() => pedir(`/api/empleados/${x.id}`, { metodo: "PATCH", cuerpo: { activo: true } }), `${x.nombre} está activo de nuevo.`);
  }));

  $("#form-empleado").addEventListener("submit", (e) => {
    e.preventDefault();
    const nombre = $("#nuevo-empleado").value.trim();
    if (!nombre) return;
    hacer(async () => {
      const nuevo = await pedir(`/api/empresas/${id}/empleados`, { metodo: "POST", cuerpo: { nombre } });
      // La copia va aparte: si el navegador no deja copiar, la persona igual queda agregada.
      copiar(linkPersonal(nuevo), `Agregaste a ${nombre} y copiamos su link personal.`)
        .catch(() => avisar(`Agregaste a ${nombre}. Copiá su link personal desde la lista.`));
    });
  });

  if (!esTasty()) return;
  const ficha = $("#ficha-empresa");
  $("#editar-empresa").addEventListener("click", () => { ficha.hidden = false; $("#e-nombre").focus(); });
  $("#cerrar-ficha").addEventListener("click", () => { ficha.hidden = true; });
  ficha.addEventListener("submit", (e) => {
    e.preventDefault();
    hacer(() => pedir(`/api/empresas/${id}`, { metodo: "PATCH", cuerpo: { ...datosEmpresa(), activa: $("#e-activa").checked } }),
      "Datos de la empresa guardados.");
  });
}

// =====================================================================
// FERIADOS
// =====================================================================

async function vistaFeriados() {
  const anio = estado.anioFeriados;
  const feriados = await pedir(`/api/feriados?anio=${anio}`);
  vista.innerHTML = `
    <div class="cab-pag">
      <div><h1>Feriados ${anio}</h1><p class="sub">Ese día no hay entregas y los cierres se corren al día hábil anterior.</p></div>
      <div class="filtros navegar-semana">
        <button class="btn btn-suave btn-chico" id="anio-anterior" aria-label="Año anterior">‹</button>
        <button class="btn btn-suave btn-chico" id="anio-siguiente" aria-label="Año siguiente">›</button>
      </div>
    </div>
    <form class="form-linea" id="form-feriado">
      <label class="solo-lectores" for="f-dia">Fecha</label><input id="f-dia" type="date" required>
      <label class="solo-lectores" for="f-desc">Descripción</label><input id="f-desc" placeholder="Ej.: Navidad" maxlength="120">
      <button class="btn btn-marca btn-chico" type="submit">Agregar feriado</button>
    </form>
    <div class="bloque">
      <table>
        <thead><tr><th>Fecha</th><th>Descripción</th><th><span class="solo-lectores">Acciones</span></th></tr></thead>
        <tbody>${feriados.map((f) => `<tr><td>${esc(cap(fechaLarga(f.fecha)))}</td><td>${esc(f.descripcion ?? "")}</td>
          <td><button class="link" data-quitar="${f.fecha}">Quitar</button></td></tr>`).join("")
          || `<tr><td colspan="3" class="det">No hay feriados cargados para ${anio}.</td></tr>`}</tbody>
      </table>
    </div>`;
  $("#anio-anterior").addEventListener("click", () => { estado.anioFeriados -= 1; mostrarVista(); });
  $("#anio-siguiente").addEventListener("click", () => { estado.anioFeriados += 1; mostrarVista(); });
  $("#form-feriado").addEventListener("submit", (e) => {
    e.preventDefault();
    const fecha = $("#f-dia").value;
    if (!fecha) return;
    estado.anioFeriados = Number(fecha.slice(0, 4));
    hacer(() => pedir("/api/feriados", { metodo: "POST", cuerpo: { fecha, descripcion: $("#f-desc").value.trim() || null } }),
      `Agregaste el feriado del ${fechaCorta(fecha)}.`);
  });
  $$("[data-quitar]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => pedir(`/api/feriados/${b.dataset.quitar}`, { metodo: "DELETE" }), "Feriado quitado.")));
}

// =====================================================================
// USUARIOS
// =====================================================================

async function vistaUsuarios() {
  const [usuarios, empresas] = await Promise.all([pedir("/api/usuarios"), traerEmpresas()]);
  const nombreEmpresa = Object.fromEntries(empresas.map((e) => [e.id, e.nombre]));
  vista.innerHTML = `
    <div class="cab-pag"><div><h1>Usuarios</h1><p class="sub">Quiénes entran a este panel con usuario y contraseña.</p></div></div>
    <form class="form-linea" id="form-usuario" autocomplete="off">
      <label class="solo-lectores" for="u-usuario">Usuario</label><input id="u-usuario" placeholder="Usuario" minlength="3" maxlength="60" required autocapitalize="none">
      <label class="solo-lectores" for="u-pass">Contraseña</label><input id="u-pass" type="password" placeholder="Contraseña (8 o más)" minlength="8" required autocomplete="new-password">
      <label class="solo-lectores" for="u-rol">Rol</label>
      <select id="u-rol">${opcionesSelect([["tasty", "Equipo Tasty"], ["admin_empresa", "Admin de una empresa"]], "tasty")}</select>
      <label class="solo-lectores" for="u-empresa">Empresa</label>
      <select id="u-empresa" hidden>${opcionesSelect(empresas.map((e) => [e.id, e.nombre]), "")}</select>
      <button class="btn btn-marca btn-chico" type="submit">Agregar usuario</button>
    </form>
    <div class="bloque">
      <table>
        <thead><tr><th>Usuario</th><th>Rol</th><th>Estado</th><th><span class="solo-lectores">Acciones</span></th></tr></thead>
        <tbody>${usuarios.map((u) => `<tr class="${u.activo ? "" : "fila-baja"}">
          <td>${esc(u.usuario)}</td>
          <td>${u.rol === "tasty" ? "Equipo Tasty" : `Admin de ${esc(nombreEmpresa[u.empresa_id] ?? "")}`}</td>
          <td>${u.activo ? "Activo" : "De baja"}</td>
          <td><div class="acciones-fila">
            <button class="link" data-pass="${u.id}">Nueva contraseña</button>
            ${u.id === yo.id ? "" : `<button class="link" data-activo="${u.id}" data-valor="${!u.activo}">${u.activo ? "Dar de baja" : "Reactivar"}</button>`}
          </div></td></tr>`).join("")}</tbody>
      </table>
    </div>`;

  const porId = Object.fromEntries(usuarios.map((u) => [u.id, u]));
  $("#u-rol").addEventListener("change", (e) => { $("#u-empresa").hidden = e.target.value !== "admin_empresa"; });
  $("#form-usuario").addEventListener("submit", (e) => {
    e.preventDefault();
    const rol = $("#u-rol").value;
    const usuario = $("#u-usuario").value.trim();
    hacer(() => pedir("/api/usuarios", {
      metodo: "POST",
      cuerpo: {
        usuario, password: $("#u-pass").value, rol,
        empresa_id: rol === "admin_empresa" ? Number($("#u-empresa").value) : null,
      },
    }), `Agregaste el usuario ${usuario}.`);
  });
  $$("[data-activo]").forEach((b) => b.addEventListener("click", () => {
    const u = porId[b.dataset.activo];
    const activo = b.dataset.valor === "true";
    hacer(() => pedir(`/api/usuarios/${u.id}`, { metodo: "PATCH", cuerpo: { activo } }),
      activo ? `${u.usuario} está activo de nuevo.` : `${u.usuario} quedó de baja.`);
  }));
  $$("[data-pass]").forEach((b) => b.addEventListener("click", () => {
    const u = porId[b.dataset.pass];
    const cuerpo = abrirModal(`Nueva contraseña para ${u.usuario}`, `
      <form class="form-modal" id="form-reset">
        <div class="campo"><label for="r-pass">Contraseña nueva</label>
          <input id="r-pass" type="password" minlength="8" required autocomplete="new-password">
          <small>Pasásela por un canal privado. Puede cambiarla después desde el panel.</small></div>
        <div class="ficha-botones"><button class="btn btn-marca btn-chico" type="submit">Guardar contraseña</button></div>
      </form>`);
    $("#form-reset", cuerpo).addEventListener("submit", async (e) => {
      e.preventDefault();
      const ok = await hacer(() => pedir(`/api/usuarios/${u.id}`, { metodo: "PATCH", cuerpo: { password: $("#r-pass").value } }),
        `Contraseña de ${u.usuario} cambiada.`);
      if (ok) cerrarModal();
    });
  }));
}

// =====================================================================
// COPIAS DE SEGURIDAD
// =====================================================================

function haceCuanto(horas) {
  if (horas < 1) return "hace menos de una hora";
  if (horas < 48) return `hace ${Math.floor(horas)} h`;
  return `hace ${Math.floor(horas / 24)} días`;
}

async function vistaCopias() {
  const e = await pedir("/api/backups");
  const ultima = e.ultimo
    ? `La última copia es del ${esc(cierreCorto(e.ultimo))} (${haceCuanto(e.horas_desde_ultimo)}).`
    : "Todavía no hay ninguna copia guardada.";
  const atencion = e.atrasado
    ? `<p class="estado-copias atencion"><b>Revisar:</b> ${e.ultimo ? "pasaron más de 36 horas desde la última copia." : "no hay copias."}
        Hacé una ahora y, si vuelve a pasar, revisá los registros del servidor.</p>`
    : "";
  vista.innerHTML = `
    <div class="cab-pag"><div><h1>Copias de seguridad</h1><p class="sub">Una copia de toda la base por día, fuera del servidor.</p></div></div>
    ${atencion}
    <div class="bloque">
      <p class="estado-copias">${ultima}</p>
      <p>Se guardan en ${esc(e.destino)} y quedan las últimas 30. Ahora hay ${e.copias}.
        ${e.automatico ? "La copia diaria es automática." : "En este servidor la copia diaria automática está apagada."}</p>
      <div class="acciones">
        <button class="btn btn-marca btn-chico" id="copia-ahora">Hacer una copia ahora</button>
        <button class="btn btn-chico" id="copia-descargar">Descargar una copia</button>
      </div>
      <p>La descarga es un archivo <b>.db.gz</b> con todos los datos, incluidas las contraseñas cifradas: guardalo en un lugar privado.</p>
    </div>`;
  $("#copia-ahora").addEventListener("click", (ev) => {
    ev.target.disabled = true;
    hacer(() => pedir("/api/backups", { metodo: "POST" }), "Copia guardada.");
  });
  $("#copia-descargar").addEventListener("click", () => descargar("/api/backups/descargar", token));
}

iniciar();
