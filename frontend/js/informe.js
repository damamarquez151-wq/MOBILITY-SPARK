// =====================================================================
//  Pestaña Informe de turno (solo la monitorista: el suyo)
//    GET    /api/informe/turnos                  → {turnos: [...], actual}
//    GET    /api/informe?jornada_id=&turno=      → el informe de ESTA persona en ESE turno
//    POST   /api/notas {jornada_id, texto}       → agrega una nota (fuera de geocerca, etc.)
//    DELETE /api/notas/{id}                      → borra una nota propia
//    POST   /api/jornadas/{id}/cerrar            → cierra el día
//  Usa cosas de checadas.js y jornada.js (sesion, jornadaActual, pedirConSesion,
//  leerError, avisar…), que ya existen cuando estas funciones se ejecutan.
// =====================================================================

let turnosCargados = false;
let ultimoInforme = null;

// Llena la lista de turnos y elige el turno actual.
async function cargarTurnos() {
  const respuesta = await pedirConSesion("/api/informe/turnos");
  if (!respuesta.ok) throw new Error(await leerError(respuesta));
  const { turnos, actual } = await respuesta.json();
  const lista = document.getElementById("informe-turno");
  for (const turno of turnos) {
    const opcion = document.createElement("option");
    opcion.value = turno.clave;
    opcion.textContent = turno.nombre + " (" + turno.inicio + "–" + turno.fin + ")";
    lista.appendChild(opcion);
  }
  lista.value = actual;
  turnosCargados = true;
}

// Pide el informe del turno elegido y lo dibuja.
async function cargarInforme() {
  const zona = document.getElementById("informe-contenido");
  if (SIN_SERVIDOR) {
    zona.textContent = "El informe de turno necesita el servidor (ábrelo en Codespaces o en Render).";
    return;
  }
  zona.textContent = "Cargando informe…";
  try {
    if (!turnosCargados) await cargarTurnos();
    const turno = document.getElementById("informe-turno").value;
    const respuesta = await pedirConSesion(
      "/api/informe?jornada_id=" + jornadaActual.id + "&turno=" + encodeURIComponent(turno));
    if (!respuesta.ok) throw new Error(await leerError(respuesta));
    ultimoInforme = await respuesta.json();
    dibujarInforme(ultimoInforme);
  } catch (error) {
    zona.textContent = "No se pudo cargar el informe: " + error.message;
  }
}

// Una sección con título, cuántos hay y su lista (o "Ninguna").
function crearSeccion(titulo, elementos, textoDe, clase) {
  const seccion = document.createElement("section");
  seccion.className = "informe-seccion " + (clase || "");
  const encabezado = document.createElement("h3");
  encabezado.textContent = titulo + " ";
  const cuenta = document.createElement("span");
  cuenta.className = "cuenta";
  cuenta.textContent = elementos.length;
  encabezado.appendChild(cuenta);
  seccion.appendChild(encabezado);

  if (elementos.length === 0) {
    const vacio = document.createElement("p");
    vacio.className = "vacio";
    vacio.textContent = "Ninguna";
    seccion.appendChild(vacio);
    return seccion;
  }
  const lista = document.createElement("ul");
  lista.className = "lista-informe";
  for (const elemento of elementos) {
    const renglon = document.createElement("li");
    renglon.textContent = textoDe(elemento);
    lista.appendChild(renglon);
  }
  seccion.appendChild(lista);
  return seccion;
}

function diferencia(delta) {
  return (delta === null || delta === undefined) ? "" : " (" + textoDiferencia(delta) + ")";
}

function dibujarInforme(informe) {
  const zona = document.getElementById("informe-contenido");
  zona.innerHTML = "";

  const resumen = document.createElement("p");
  resumen.className = "informe-resumen";
  resumen.textContent = informe.turno.nombre + " " + informe.turno.inicio + "–" + informe.turno.fin +
    " · " + informe.fecha + " · " + (informe.usuario?.nombre ?? sesion.nombre);
  zona.appendChild(resumen);

  zona.appendChild(crearSeccion("Se marcaron por tiempo de más (amarillo)", informe.amarillo,
    (u) => "Eco " + u.eco + " · salida " + u.salida + " · " + u.sentido + " · " + u.puntos.join(", "), "amarillo"));
  zona.appendChild(crearSeccion("Amarillo quitado a mano", informe.amarillo_quitado,
    (q) => "Eco " + q.eco + " · salida " + q.salida + " · " + q.punto + diferencia(q.delta_min) +
      " · lo quitó " + q.por + " a las " + q.hora));
  zona.appendChild(crearSeccion("Verde (tráfico)", informe.verde,
    (s) => "Eco " + s.eco + " · salida " + s.salida + " · " + s.punto + " — " + s.motivo + " (" + s.estado + ")", "verde"));
  zona.appendChild(crearSeccion("Gris (descompuesta o corrida perdida)", informe.gris,
    (s) => "Eco " + s.eco + " · salida " + s.salida + " — " + s.motivo + " (" + s.estado + ")", "gris"));

  dibujarNotas(informe.notas);
  document.getElementById("texto-whatsapp").textContent = informe.texto_whatsapp;
}

// Notas: cada una con su botón Borrar (el servidor solo deja borrar las propias).
function dibujarNotas(notas) {
  const lista = document.getElementById("lista-notas");
  lista.innerHTML = "";
  if (notas.length === 0) {
    const vacio = document.createElement("li");
    vacio.className = "vacio";
    vacio.textContent = "Sin notas todavía.";
    lista.appendChild(vacio);
    return;
  }
  for (const nota of notas) {
    const renglon = document.createElement("li");
    const texto = document.createElement("span");
    texto.textContent = nota.hora + " · " + nota.texto + " (" + nota.autor + ")";
    const borrar = document.createElement("button");
    borrar.type = "button";
    borrar.className = "chico";
    borrar.textContent = "Borrar";
    borrar.addEventListener("click", () => borrarNota(nota.nota_id));
    renglon.append(texto, borrar);
    lista.appendChild(renglon);
  }
}

async function agregarNota(evento) {
  evento.preventDefault();
  const formulario = evento.target;
  const texto = formulario.texto.value.trim();
  if (!texto || SIN_SERVIDOR) return;
  const respuesta = await pedirConSesion("/api/notas", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jornada_id: jornadaActual.id, texto }),
  });
  if (!respuesta.ok) {
    avisar("No se guardó la nota: " + (await leerError(respuesta)));
    return;
  }
  formulario.texto.value = "";
  await cargarInforme(); // así el texto para WhatsApp ya la incluye
}

async function borrarNota(notaId) {
  const respuesta = await pedirConSesion("/api/notas/" + notaId, { method: "DELETE" });
  if (!respuesta.ok) {
    avisar("No se borró la nota: " + (await leerError(respuesta)));
    return;
  }
  await cargarInforme();
}

// Copiar el texto para pegarlo en WhatsApp (o donde sea).
async function copiarTextoWhatsapp() {
  const texto = document.getElementById("texto-whatsapp").textContent;
  try {
    await navigator.clipboard.writeText(texto);
    document.getElementById("boton-copiar").textContent = "¡Copiado!";
    setTimeout(() => { document.getElementById("boton-copiar").textContent = "Copiar"; }, 2000);
  } catch {
    avisar("No se pudo copiar. Selecciona el texto y usa Ctrl+C.");
  }
}

// Abre WhatsApp (web o la app) con el texto ya escrito; la monitorista elige el chat y da enviar.
function abrirWhatsapp() {
  const texto = document.getElementById("texto-whatsapp").textContent;
  window.open("https://wa.me/?text=" + encodeURIComponent(texto), "_blank", "noopener");
}

// ---------- Cerrar el día ----------
function pedirCerrarDia() {
  const dialogo = document.getElementById("dialogo-cerrar");
  dialogo.returnValue = "";
  dialogo.onclose = async () => {
    if (dialogo.returnValue !== "cerrar") return;
    if (SIN_SERVIDOR) {
      avisar("Sin servidor no se puede cerrar el día.");
      return;
    }
    const respuesta = await pedirConSesion("/api/jornadas/" + jornadaActual.id + "/cerrar", { method: "POST" });
    if (!respuesta.ok) {
      avisar("No se cerró el día: " + (await leerError(respuesta)));
      return;
    }
    jornadaActual = await respuesta.json();
    document.getElementById("contenido-dia").hidden = true;
    mostrarAvisoDia("El día " + jornadaActual.fecha_operacion + " quedó cerrado. ¡Gracias!");
  };
  dialogo.showModal();
}

// ---------- Conectar botones ----------
document.getElementById("informe-turno").addEventListener("change", cargarInforme);
document.getElementById("boton-actualizar-informe").addEventListener("click", cargarInforme);
document.getElementById("form-nota").addEventListener("submit", agregarNota);
document.getElementById("boton-copiar").addEventListener("click", copiarTextoWhatsapp);
document.getElementById("boton-whatsapp").addEventListener("click", abrirWhatsapp);
document.getElementById("boton-cerrar-dia").addEventListener("click", pedirCerrarDia);
