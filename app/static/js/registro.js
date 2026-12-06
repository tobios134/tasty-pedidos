// Entrada del empleado: registro con el link de la empresa (/pedido/<empresa>/<token>)
// o ingreso con su link personal (/acceso/<token>). En los dos casos queda recordado.
import { api } from "./comun.js";

const $ = (id) => document.getElementById(id);
const partes = location.pathname.split("/").filter(Boolean);
const token = decodeURIComponent(partes[partes.length - 1] ?? "");

function invalido(mensaje) {
  $("cargando").hidden = true;
  $("form-registro").hidden = true;
  $("invalido-txt").textContent = mensaje;
  $("invalido").hidden = false;
}

async function entrarConLinkPersonal() {
  try {
    await api(`/api/acceso/${encodeURIComponent(token)}`, { metodo: "POST" });
    location.replace("/");
  } catch (e) {
    invalido(e.message);
  }
}

async function mostrarRegistro() {
  let invitacion;
  try {
    invitacion = await api(`/api/invitacion/${encodeURIComponent(token)}`);
  } catch (e) {
    return invalido(e.message);
  }
  // Si este navegador ya está registrado en esta empresa, directo a su semana.
  try {
    const yo = await api(`/api/mi/semana`);
    if (yo.empresa === invitacion.empresa) return location.replace("/");
  } catch {
    // No registrado todavía: sigue el formulario.
  }
  $("empresa").textContent = invitacion.empresa;
  $("cargando").hidden = true;
  $("form-registro").hidden = false;
  $("nombre").focus();
}

$("form-registro").addEventListener("submit", async (e) => {
  e.preventDefault();
  const nombre = $("nombre").value.trim().replace(/\s+/g, " ");
  const error = $("error-registro");
  if (nombre.length < 2) {
    error.textContent = "Escribí tu nombre (y si podés, tu apellido).";
    return $("nombre").focus();
  }
  $("empezar").disabled = true;
  try {
    await api(`/api/invitacion/${encodeURIComponent(token)}`, { metodo: "POST", cuerpo: { nombre } });
    location.replace("/");
  } catch (err) {
    error.textContent = err.message;
    $("empezar").disabled = false;
  }
});

if (partes[0] === "acceso") entrarConLinkPersonal();
else mostrarRegistro();
