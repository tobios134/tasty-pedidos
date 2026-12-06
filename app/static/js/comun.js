// Utilidades compartidas por las páginas del empleado y el panel.

export const WHATSAPP = "5491126768006";
const TZ = "America/Argentina/Buenos_Aires";
const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

/** Escapa texto para insertarlo en HTML. Todo dato que viene de la API pasa por acá. */
export function esc(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
export const normalizar = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// ---------------------------------------------------------------- fechas
// Las fechas "YYYY-MM-DD" se manejan como días de calendario (en UTC, sin corrimientos).

function aFecha(iso) {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

export function sumarDias(iso, n) {
  const d = aFecha(iso);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export const diaDeSemana = (iso) => aFecha(iso).getUTCDay(); // 0 = domingo
export const lunesDe = (iso) => sumarDias(iso, -((diaDeSemana(iso) + 6) % 7));
export const nombreDia = (iso) => DIAS[diaDeSemana(iso)];
export const numeroDia = (iso) => aFecha(iso).getUTCDate();

/** Hoy en Argentina, como "YYYY-MM-DD". */
export function hoyISO() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date());
}

/** El día hábil (lunes a viernes) más cercano desde `iso`, incluido. */
export function proximoHabil(iso) {
  let d = iso;
  while ([0, 6].includes(diaDeSemana(d))) d = sumarDias(d, 1);
  return d;
}

/** "miércoles 16" */
export const fechaCorta = (iso) => `${nombreDia(iso)} ${numeroDia(iso)}`;

/** "miércoles 16 de diciembre" */
export function fechaLarga(iso) {
  return `${fechaCorta(iso)} de ${MESES[aFecha(iso).getUTCMonth()]}`;
}

/** "Del 14 al 18 de diciembre" o "Del 28 de diciembre al 1 de enero" */
export function rangoSemana(lunes) {
  const viernes = sumarDias(lunes, 4);
  const m1 = MESES[aFecha(lunes).getUTCMonth()];
  const m2 = MESES[aFecha(viernes).getUTCMonth()];
  return m1 === m2
    ? `Del ${numeroDia(lunes)} al ${numeroDia(viernes)} de ${m2}`
    : `Del ${numeroDia(lunes)} de ${m1} al ${numeroDia(viernes)} de ${m2}`;
}

/** Fecha y hora de Argentina de un momento ISO con zona: {fecha: "YYYY-MM-DD", hora: "17:00"}. */
function partes(momento) {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(new Date(momento)).map((x) => [x.type, x.value]),
  );
  return { fecha: `${p.year}-${p.month}-${p.day}`, hora: `${p.hour}:${p.minute}` };
}

export const yaPaso = (momento) => new Date(momento).getTime() <= Date.now();
export const faltaPoco = (momento) => new Date(momento).getTime() - Date.now() < 24 * 3600 * 1000;

function cuando(fecha) {
  const hoy = hoyISO();
  if (fecha === hoy) return "hoy";
  if (fecha === sumarDias(hoy, 1)) return "mañana";
  if (fecha === sumarDias(hoy, -1)) return "ayer";
  return `el ${fechaCorta(fecha)}`;
}

/** "Cierra hoy a las 17:00" / "Cerró el viernes 11 a las 17:00" */
export function textoCierre(momento) {
  const { fecha, hora } = partes(momento);
  return `${yaPaso(momento) ? "Cerró" : "Cierra"} ${cuando(fecha)} a las ${hora}`;
}

/** "Vie 11, 17:00" */
export function cierreCorto(momento) {
  const { fecha, hora } = partes(momento);
  return `${cap(nombreDia(fecha).slice(0, 3))} ${numeroDia(fecha)}, ${hora}`;
}

export const hora = (valor) => (valor ? valor.slice(0, 5) : "");

// ---------------------------------------------------------------- API

function mensajeDeError(datos, status) {
  if (typeof datos?.detail === "string") return datos.detail;
  if (Array.isArray(datos?.detail)) return "Revisá los datos: falta completar algo o hay un valor que no es válido.";
  if (status >= 500) return "Algo falló del lado del servidor. Probá de nuevo en un rato.";
  return "No se pudo completar. Probá de nuevo.";
}

/** Llama a la API y devuelve el JSON. Si falla, lanza un Error con el mensaje para mostrar y `status`. */
export async function api(url, { metodo = "GET", cuerpo, token } = {}) {
  const headers = {};
  if (cuerpo !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  let r;
  try {
    r = await fetch(url, {
      method: metodo,
      headers,
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
      credentials: "same-origin",
    });
  } catch {
    const e = new Error("No hay conexión. Revisá internet y probá de nuevo.");
    e.status = 0;
    throw e;
  }
  if (r.status === 204) return null;
  const datos = await r.json().catch(() => null);
  if (!r.ok) {
    const e = new Error(mensajeDeError(datos, r.status));
    e.status = r.status;
    throw e;
  }
  return datos;
}

/** Descarga un archivo de la API (con la sesión) y lo guarda con el nombre que manda el servidor. */
export async function descargar(url, token) {
  let r;
  try {
    r = await fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  } catch {
    const e = new Error("No hay conexión. Revisá internet y probá de nuevo.");
    e.status = 0;
    throw e;
  }
  if (!r.ok) {
    const e = new Error(mensajeDeError(await r.json().catch(() => null), r.status));
    e.status = r.status;
    throw e;
  }
  const nombre = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? "descarga";
  const enlace = document.createElement("a");
  enlace.href = URL.createObjectURL(await r.blob());
  enlace.download = nombre;
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 10000);
  return nombre;
}

// ---------------------------------------------------------------- avisos

let temporizador;
export function avisar(texto) {
  let a = document.getElementById("aviso");
  if (!a) {
    a = document.createElement("div");
    a.id = "aviso";
    a.className = "aviso";
    a.setAttribute("role", "status");
    a.setAttribute("aria-live", "polite");
    document.body.append(a);
  }
  a.textContent = texto;
  a.classList.add("visible");
  clearTimeout(temporizador);
  temporizador = setTimeout(() => a.classList.remove("visible"), 3200);
}

export async function copiar(texto, mensaje = "Link copiado.") {
  try {
    await navigator.clipboard.writeText(texto);
    avisar(mensaje);
  } catch {
    window.prompt("Copiá el link:", texto);
  }
}

export const linkWhatsapp = (mensaje) =>
  `https://wa.me/${WHATSAPP}?text=${encodeURIComponent(mensaje)}`;
