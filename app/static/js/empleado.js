// Página del empleado: su semana de lunes a viernes y la hoja para elegir la vianda.
import {
  api, avisar, cap, esc, faltaPoco, fechaCorta, hoyISO, linkWhatsapp,
  nombreDia, numeroDia, rangoSemana, sumarDias, textoCierre,
} from "./comun.js";

const $ = (id) => document.getElementById(id);
const ICONO_WA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.8 11.9 11.9 0 0 0 4.6 4c1.7.7 2.4.8 3.2.7a2.8 2.8 0 0 0 1.8-1.3 2.3 2.3 0 0 0 .2-1.3c-.1-.1-.2-.2-.5-.3Z"/></svg>';
const YA_NO_SE_OFRECE = "Tu elección actual. Ya no se ofrece para nuevos pedidos.";
const GRUPOS = [["Clásico", "Clásicos"], ["Light", "Light"], ["Tarta", "Tartas"]];

let semana = null; // respuesta de /api/mi/semana
let diaActual = null; // índice del día abierto en la hoja

// ---------------------------------------------------------------- carga

function mostrarSolo(id) {
  for (const s of ["cargando", "sin-acceso", "error", "semana"]) $(s).hidden = s !== id;
}

async function traer(dia) {
  return api(`/api/mi/semana?dia=${dia}`);
}

async function cargar(dia, { buscarAbierta = false } = {}) {
  try {
    semana = await traer(dia);
    // Al entrar: si esta semana ya no tiene días abiertos, mostrar la próxima.
    if (buscarAbierta && !semana.dias.some((d) => d.abierto)) {
      const proxima = await traer(sumarDias(semana.dias[0].fecha, 7));
      if (proxima.dias.some((d) => d.abierto)) semana = proxima;
    }
  } catch (e) {
    if (e.status === 401) return mostrarSolo("sin-acceso");
    $("error-txt").textContent = e.message;
    return mostrarSolo("error");
  }
  render();
  mostrarSolo("semana");
}

// ---------------------------------------------------------------- semana

/** "con puré", "sin guarnición" o nada, si el plato no lleva. */
function textoGuarni(p) {
  if (p.guarnicion) return `con ${p.guarnicion.toLowerCase()}`;
  return p.lleva_guarnicion ? "sin guarnición" : "";
}

function mensajeWhatsapp(d) {
  return `Hola Tasty, soy ${semana.empleado} de ${semana.empresa}. ` +
    `Quiero hacer un cambio en mi vianda del ${fechaCorta(d.fecha)}.`;
}

function cuerpoDia(d, i) {
  const fe = d.fecha_entrega;
  if (!fe && d.feriado) {
    const motivo = d.feriado === "Feriado" ? "" : `${esc(d.feriado)}. `;
    return `<p class="feriado-txt"><span class="feriado-tag">Feriado</span> ${motivo}No hay entrega.</p>`;
  }
  if (!fe) return '<p class="sin-entrega-txt">No hay entrega este día.</p>';
  const nombre = fechaCorta(d.fecha);
  // Una vianda ya entregada no se cambia, aunque el día siga abierto.
  const editable = d.abierto && d.pedido?.estado !== "entregado";
  let cuerpo;
  if (d.pedido) {
    const p = d.pedido;
    const guarni = textoGuarni(p);
    const etiqueta = guarni ? `${p.plato} ${guarni}` : p.plato;
    cuerpo = `<button class="etiqueta" data-i="${i}" ${editable ? "" : "disabled"}
        aria-label="${editable ? "Cambiar vianda" : "Vianda"} del ${esc(nombre)}: ${esc(etiqueta)}">
        <span class="plato">${esc(p.plato)}</span>${guarni ? `<span class="guarni">${esc(guarni)}</span>` : ""}
        ${p.comentario ? `<span class="nota-pedido">${esc(p.comentario)}</span>` : ""}</button>`;
  } else if (d.abierto) {
    cuerpo = `<button class="vacio" data-i="${i}"><span class="t">Elegí tu vianda</span>
      <span class="s">Todavía no pediste para este día</span></button>`;
  } else {
    cuerpo = '<p class="sin-entrega-txt">No pediste vianda para este día.</p>';
  }
  let pie;
  if (d.abierto) {
    const urgente = faltaPoco(fe.cierre_at);
    pie = `<div class="dia-pie"><span class="cierre ${urgente ? "" : "lejos"}">${esc(textoCierre(fe.cierre_at))}</span>
      ${d.pedido && editable ? `<button class="link" data-i="${i}">Cambiar</button>` : ""}</div>`;
  } else {
    pie = `<div class="dia-pie">${esc(textoCierre(fe.cierre_at))}.</div>
      <a class="btn-wa" href="${esc(linkWhatsapp(mensajeWhatsapp(d)))}" target="_blank" rel="noopener noreferrer">${ICONO_WA}¿Necesitás un cambio? Escribinos</a>`;
  }
  return cuerpo + pie;
}

function resumen() {
  const conEntrega = semana.dias.filter((d) => d.fecha_entrega);
  const faltan = semana.dias.filter((d) => d.abierto && !d.pedido).length;
  if (!conEntrega.length) return "Todavía no hay entregas cargadas para esta semana.";
  if (faltan) return faltan === 1 ? "Te falta elegir 1 día de esta semana." : `Te faltan elegir ${faltan} días de esta semana.`;
  if (semana.dias.some((d) => d.abierto)) return "Ya elegiste todas tus viandas de esta semana.";
  return "Los pedidos de esta semana ya cerraron.";
}

function render() {
  $("quien").innerHTML = `<b>Hola, ${esc(semana.empleado.split(" ")[0])}</b>${esc(semana.empresa)}`;
  $("rango").textContent = rangoSemana(semana.dias[0].fecha);
  $("resumen").textContent = resumen();
  $("salir").textContent = `¿No sos ${semana.empleado}? Salir`;

  const ol = $("dias");
  ol.innerHTML = semana.dias.map((d, i) => {
    const clases = ["dia"];
    if (!d.fecha_entrega) clases.push("sin-entrega");
    else if (!d.abierto) clases.push("cerrado");
    return `<li class="${clases.join(" ")}">
      <div class="dia-fecha"><div class="nombre">${cap(nombreDia(d.fecha).slice(0, 3))}</div>
      <div class="num">${numeroDia(d.fecha)}</div></div>
      <div>${cuerpoDia(d, i)}</div></li>`;
  }).join("");
  ol.querySelectorAll("button[data-i]").forEach((b) => b.addEventListener("click", () => abrir(+b.dataset.i)));
}

// ---------------------------------------------------------------- hoja para elegir

const hoja = $("hoja");
const velo = $("velo");
let quienAbrio = null;

function opcionPlato(p, especial, elegido) {
  return `<label class="opcion"><input type="radio" name="plato" value="${p.id}" ${p.id === elegido ? "checked" : ""}>
    <span>${esc(p.nombre)}${especial ? '<span class="especial">Solo hoy</span>' : ""}
    ${p.descripcion ? `<span class="det">${esc(p.descripcion)}</span>` : ""}</span></label>`;
}

function abrir(i) {
  diaActual = i;
  const d = semana.dias[i];
  const menu = d.menu;
  const elegido = d.pedido?.plato_id ?? null;
  $("hoja-titulo").textContent = cap(fechaCorta(d.fecha));
  $("hoja-cierre").textContent = textoCierre(d.fecha_entrega.cierre_at)
    .replace("Cierra", d.pedido ? "Podés cambiarla hasta" : "Podés elegirla hasta");

  let html = "";
  const pausado = platoPausado();
  if (pausado) html += '<p class="subgrupo">Lo que ya pediste</p>' + opcionPlato(pausado, false, elegido);
  if (menu.especiales.length) {
    html += '<p class="subgrupo">Especiales del día</p>' +
      menu.especiales.map((p) => opcionPlato(p, true, elegido)).join("");
  }
  const conocidos = GRUPOS.map(([t]) => t);
  const grupos = [...GRUPOS, [null, "Otros"]];
  for (const [tipo, titulo] of grupos) {
    const delTipo = menu.fijos.filter((p) => (tipo ? p.tipo === tipo : !conocidos.includes(p.tipo)));
    if (delTipo.length) {
      html += `<p class="subgrupo">${titulo}</p>` + delTipo.map((p) => opcionPlato(p, false, elegido)).join("");
    }
  }
  if (!html) html = '<p class="det">Todavía no hay platos cargados para este día.</p>';
  $("lista-platos").innerHTML = html;
  pintarGuarni(elegido, d.pedido ? d.pedido.guarnicion_id : undefined);
  document.querySelectorAll("input[name=plato]").forEach((r) =>
    r.addEventListener("change", () => pintarGuarni(+r.value)));
  $("comentario").value = d.pedido?.comentario ?? "";
  $("cancelar-vianda").hidden = !d.pedido;

  quienAbrio = document.activeElement;
  velo.classList.add("abierto");
  hoja.classList.add("abierta");
  $("cerrar").focus();
}

function platoDelMenu(id) {
  const menu = semana.dias[diaActual].menu;
  return [...menu.especiales, ...menu.fijos].find((p) => p.id === id) ?? null;
}

/** El plato del pedido, si Tasty lo pausó después: ya no viene en el menú, pero se puede conservar. */
function platoPausado() {
  const { pedido } = semana.dias[diaActual];
  if (!pedido || platoDelMenu(pedido.plato_id)) return null;
  return {
    id: pedido.plato_id, nombre: pedido.plato, descripcion: YA_NO_SE_OFRECE, lleva_guarnicion: pedido.lleva_guarnicion,
  };
}

/** Lo mismo con la guarnición (pausada, o de un plato que ya no lleva), solo mientras siga con el plato que pidió. */
function guarniPausada(p) {
  const { pedido, menu } = semana.dias[diaActual];
  if (!p || !pedido?.guarnicion_id || pedido.plato_id !== p.id) return null;
  if (p.lleva_guarnicion && menu.guarniciones.some((g) => g.id === pedido.guarnicion_id)) return null;
  return { id: pedido.guarnicion_id, nombre: pedido.guarnicion };
}

function pintarGuarni(platoId, elegida) {
  const { menu, pedido } = semana.dias[diaActual];
  const delMenu = platoId ? platoDelMenu(platoId) : null;
  const p = delMenu ?? (platoId ? platoPausado() : null);
  const lleva = p?.lleva_guarnicion ?? true;
  const guarniciones = lleva ? menu.guarniciones : [];
  const pausada = guarniPausada(p);
  // Si vuelve a lo que ya pidió y algo está pausado, se propone la guarnición del pedido.
  const conservar = Boolean(p && (!delMenu || pausada));
  if (elegida === undefined && conservar) elegida = pedido.guarnicion_id;
  const def = guarniciones.find((g) => g.id === p?.guarnicion_default_id) ?? null;
  const sel = elegida !== undefined ? elegida : (def?.id ?? null);

  $("nota-guarni").textContent = !p
    ? "Primero elegí el plato."
    : !lleva ? (pausada
      ? "Este plato ya no lleva guarnición. Podés dejar la que pediste; si la quitás, no vas a poder volver a sumarla."
      : "Este plato no lleva guarnición.")
    : conservar ? "Podés dejarla como está, cambiarla o pedir sin guarnición."
    : def ? `Viene con ${def.nombre.toLowerCase()}. Si querés, cambiala.` : "Este plato no trae guarnición. Podés sumar una.";

  // La pausada del pedido, si hay; todas las activas, con la del plato primero, y al final "Sin guarnición".
  const activas = def ? [def, ...guarniciones.filter((g) => g.id !== def.id)] : guarniciones;
  const orden = pausada ? [pausada, ...activas] : activas;
  // Si el plato no lleva, no hay nada para elegir (salvo conservar o quitar la que ya pidió).
  const opciones = lleva || pausada ? [...orden.map((g) => [String(g.id), g.nombre]), ["", "Sin guarnición"]] : [];
  $("lista-guarni").innerHTML = opciones.map(([id, nombre]) => `
    <label class="opcion"><input type="radio" name="guarni" value="${id}"
      ${p && String(sel ?? "") === id ? "checked" : ""} ${p ? "" : "disabled"}>
      <span>${esc(nombre)}${def && id === String(def.id) ? '<span class="det">La que trae el plato</span>' : ""}
      ${pausada && id === String(pausada.id) ? `<span class="det">${YA_NO_SE_OFRECE}</span>` : ""}</span></label>`).join("");
}

function cerrarHoja() {
  velo.classList.remove("abierto");
  hoja.classList.remove("abierta");
  quienAbrio?.focus?.();
}

async function guardar() {
  const p = document.querySelector("input[name=plato]:checked");
  if (!p) return avisar("Elegí un plato para guardar.");
  const g = document.querySelector("input[name=guarni]:checked");
  const d = semana.dias[diaActual];
  const boton = $("guardar");
  boton.disabled = true;
  try {
    await api(`/api/mi/pedidos/${d.fecha_entrega.id}`, {
      metodo: "PUT",
      cuerpo: { plato_id: +p.value, guarnicion_id: g?.value ? +g.value : null, comentario: $("comentario").value },
    });
    cerrarHoja();
    avisar(`Vianda del ${nombreDia(d.fecha)} guardada.`);
    await cargar(d.fecha);
  } catch (e) {
    avisar(e.message);
  } finally {
    boton.disabled = false;
  }
}

async function cancelar() {
  const d = semana.dias[diaActual];
  try {
    await api(`/api/mi/pedidos/${d.fecha_entrega.id}`, { metodo: "DELETE" });
    cerrarHoja();
    avisar(`Ya no tenés vianda el ${nombreDia(d.fecha)}.`);
    await cargar(d.fecha);
  } catch (e) {
    avisar(e.message);
  }
}

// ---------------------------------------------------------------- eventos

$("cerrar").addEventListener("click", cerrarHoja);
velo.addEventListener("click", cerrarHoja);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && hoja.classList.contains("abierta")) cerrarHoja();
});
$("form-vianda").addEventListener("submit", (e) => e.preventDefault());
$("guardar").addEventListener("click", guardar);
$("cancelar-vianda").addEventListener("click", cancelar);
$("anterior").addEventListener("click", () => cargar(sumarDias(semana.dias[0].fecha, -7)));
$("siguiente").addEventListener("click", () => cargar(sumarDias(semana.dias[0].fecha, 7)));
$("reintentar").addEventListener("click", () => cargar(hoyISO(), { buscarAbierta: true }));
$("salir").addEventListener("click", async () => {
  if (!window.confirm("Este dispositivo va a dejar de recordarte. Para volver vas a necesitar tu link.")) return;
  await api("/api/mi/salir", { metodo: "POST" }).catch(() => {});
  mostrarSolo("sin-acceso");
});

cargar(hoyISO(), { buscarAbierta: true });
