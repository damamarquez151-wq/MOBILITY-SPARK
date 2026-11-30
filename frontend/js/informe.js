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

// ---------- Textos de cada renglón ----------
// Están aparte porque los usan dos cosas: la pantalla y la imagen para WhatsApp.
// Así, si cambia un texto, cambia en las dos.
function textoAmarillo(u) {
  return "Eco " + u.eco + " · sale " + u.salida + " · " + u.puntos.join(", ");
}
function textoQuitado(q) {
  return "Eco " + q.eco + " · sale " + q.salida + " · " + q.punto + diferencia(q.delta_min) +
    " · lo quitó " + q.por + " a las " + q.hora;
}
function textoVerde(s) {
  return "Eco " + s.eco + " · sale " + s.salida + " · " + s.punto + " — " + s.motivo + " (" + s.estado + ")";
}
function textoGris(s) {
  return "Eco " + s.eco + " · sale " + s.salida + " — " + s.motivo + " (" + s.estado + ")";
}

// "2026-11-30" → "lunes 30 de noviembre de 2026"
function fechaLarga(fecha) {
  return new Date(fecha + "T12:00:00").toLocaleDateString("es-MX",
    { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

// Amarillos de un sentido: HXQ = salen de Huixquilucan (ida), Toreo = salen de Toreo (regreso).
function amarillosDe(informe, inicioSentido) {
  return informe.amarillo.filter((u) => u.sentido.startsWith(inicioSentido));
}

// Encabezado como en el Excel de Damaris: turno con su horario y quién hizo el informe.
function crearEncabezadoInforme(informe) {
  const caja = document.createElement("div");
  caja.className = "informe-titulo";
  const turno = document.createElement("p");
  turno.className = "informe-turno";
  turno.textContent = "Turno " + informe.turno.nombre.toLowerCase() + " " +
    informe.turno.inicio + "–" + informe.turno.fin + " hrs";
  const persona = document.createElement("p");
  persona.className = "informe-persona";
  persona.textContent = informe.usuario?.nombre ?? sesion.nombre;
  const fecha = document.createElement("p");
  fecha.className = "informe-fecha";
  fecha.textContent = fechaLarga(informe.fecha);
  caja.append(turno, persona, fecha);
  return caja;
}

// Una columna (HXQ o Toreo) con su lista de unidades.
function crearColumna(titulo, unidades) {
  const columna = document.createElement("div");
  columna.className = "columna-informe";
  const encabezado = document.createElement("h4");
  encabezado.textContent = titulo;
  columna.appendChild(encabezado);
  if (unidades.length === 0) {
    const vacio = document.createElement("p");
    vacio.className = "vacio";
    vacio.textContent = "Ninguna";
    columna.appendChild(vacio);
    return columna;
  }
  const lista = document.createElement("ul");
  lista.className = "lista-informe";
  for (const unidad of unidades) {
    const renglon = document.createElement("li");
    renglon.textContent = textoAmarillo(unidad);
    lista.appendChild(renglon);
  }
  columna.appendChild(lista);
  return columna;
}

// "Se marcaron por tiempo de más las sig. unidades:" en dos columnas.
function crearSeccionAmarillo(informe) {
  const seccion = document.createElement("section");
  seccion.className = "informe-seccion amarillo";
  const encabezado = document.createElement("h3");
  encabezado.textContent = "Se marcaron por tiempo de más las sig. unidades: ";
  const cuenta = document.createElement("span");
  cuenta.className = "cuenta";
  cuenta.textContent = informe.amarillo.length;
  encabezado.appendChild(cuenta);
  const columnas = document.createElement("div");
  columnas.className = "columnas-informe";
  columnas.append(
    crearColumna("HXQ", amarillosDe(informe, "Huix")),
    crearColumna("Toreo", amarillosDe(informe, "Toreo")));
  seccion.append(encabezado, columnas);
  return seccion;
}

function dibujarInforme(informe) {
  const zona = document.getElementById("informe-contenido");
  zona.innerHTML = "";
  zona.appendChild(crearEncabezadoInforme(informe));
  zona.appendChild(crearSeccionAmarillo(informe));
  zona.appendChild(crearSeccion("Amarillo quitado a mano", informe.amarillo_quitado, textoQuitado));
  zona.appendChild(crearSeccion("Verde (tráfico)", informe.verde, textoVerde, "verde"));
  zona.appendChild(crearSeccion("Gris (descompuesta o corrida perdida)", informe.gris, textoGris, "gris"));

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

// ---------- Compartir como imagen ----------
// Dibujamos el informe "a mano" en un <canvas> (una hoja en blanco donde se pinta con código).
// Siempre sale en fondo blanco y del mismo tamaño, aunque la pantalla tenga zoom o modo oscuro.
const IMAGEN = {
  ancho: 1080,                 // pixeles: buen tamaño para WhatsApp
  margen: 60,
  letra: '"Segoe UI", system-ui, -apple-system, Arial, sans-serif',
  texto: "#1F1F1F",
  suave: "#6B6B6B",
  amarillo: "#FFF34D",
  verde: "#92D050",
  gris: "#BFBFBF",
};

// Parte un texto en renglones que quepan en "ancho" pixeles.
function partirTexto(ctx, texto, ancho) {
  const palabras = String(texto).split(" ");
  const renglones = [];
  let actual = "";
  for (const palabra of palabras) {
    const prueba = actual ? actual + " " + palabra : palabra;
    if (ctx.measureText(prueba).width > ancho && actual) {
      renglones.push(actual);
      actual = palabra;
    } else {
      actual = prueba;
    }
  }
  if (actual) renglones.push(actual);
  return renglones;
}

// Escribe un texto (partido en renglones) y regresa la "y" donde quedó.
function escribir(ctx, texto, x, y, ancho, tamano, opciones = {}) {
  ctx.font = (opciones.negritas ? "bold " : "") + tamano + "px " + IMAGEN.letra;
  ctx.fillStyle = opciones.color || IMAGEN.texto;
  ctx.textAlign = opciones.centro ? "center" : "left";
  const alto = Math.round(tamano * 1.35);
  for (const renglon of partirTexto(ctx, texto, ancho)) {
    ctx.fillText(renglon, opciones.centro ? x + ancho / 2 : x, y + tamano);
    y += alto;
  }
  return y;
}

// Una lista con viñetas; si está vacía escribe "Ninguna".
function escribirLista(ctx, elementos, textoDe, x, y, ancho) {
  if (elementos.length === 0) return escribir(ctx, "Ninguna", x, y, ancho, 26, { color: IMAGEN.suave });
  for (const elemento of elementos) {
    escribir(ctx, "•", x, y, 30, 26);
    y = escribir(ctx, textoDe(elemento), x + 30, y, ancho - 30, 26) + 6;
  }
  return y;
}

// Título de sección con una rayita de color a la izquierda (como en la pantalla).
function escribirTitulo(ctx, titulo, color, y) {
  const { margen, ancho } = IMAGEN;
  y += 30;
  ctx.fillStyle = color;
  ctx.fillRect(margen, y, 8, 38);
  return escribir(ctx, titulo, margen + 22, y, ancho - 2 * margen - 22, 30, { negritas: true }) + 10;
}

// Dibuja todo el informe y regresa hasta qué altura llegó.
function pintarInforme(ctx, informe) {
  const { ancho, margen } = IMAGEN;
  const util = ancho - 2 * margen;          // ancho donde sí se escribe
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, ancho, ctx.canvas.height);
  ctx.fillStyle = IMAGEN.amarillo;          // franja amarilla como en el Excel
  ctx.fillRect(0, 0, ancho, 28);

  // Encabezado
  let y = 60;
  y = escribir(ctx, "Turno " + informe.turno.nombre.toLowerCase() + " " +
    informe.turno.inicio + "–" + informe.turno.fin + " hrs", margen, y, util, 40, { negritas: true, centro: true });
  y = escribir(ctx, informe.usuario?.nombre ?? sesion.nombre, margen, y + 4, util, 32, { centro: true });
  y = escribir(ctx, fechaLarga(informe.fecha), margen, y + 2, util, 26, { centro: true, color: IMAGEN.suave });

  // Amarillos en dos columnas
  y = escribirTitulo(ctx, "Se marcaron por tiempo de más las sig. unidades:", IMAGEN.amarillo, y + 10);
  const columna = (util - 40) / 2;
  const xToreo = margen + columna + 40;
  escribir(ctx, "HXQ", margen, y, columna, 28, { negritas: true });
  escribir(ctx, "Toreo", xToreo, y, columna, 28, { negritas: true });
  y += 44;
  const finHxq = escribirLista(ctx, amarillosDe(informe, "Huix"), textoAmarillo, margen, y, columna);
  const finToreo = escribirLista(ctx, amarillosDe(informe, "Toreo"), textoAmarillo, xToreo, y, columna);
  y = Math.max(finHxq, finToreo);            // seguimos debajo de la columna más larga

  // Lo demás, una sección debajo de otra
  y = escribirTitulo(ctx, "Amarillo quitado a mano", IMAGEN.gris, y);
  y = escribirLista(ctx, informe.amarillo_quitado, textoQuitado, margen, y, util);
  y = escribirTitulo(ctx, "Verde (tráfico)", IMAGEN.verde, y);
  y = escribirLista(ctx, informe.verde, textoVerde, margen, y, util);
  y = escribirTitulo(ctx, "Gris (descompuesta o corrida perdida)", IMAGEN.gris, y);
  y = escribirLista(ctx, informe.gris, textoGris, margen, y, util);
  y = escribirTitulo(ctx, "Unidades fuera de ruta", IMAGEN.gris, y);
  y = escribirLista(ctx, informe.notas, (nota) => nota.texto, margen, y, util);

  y += 30;
  y = escribir(ctx, "Mobility Spark · Ruta 04 Huixquilucan ↔ Toreo", margen, y, util, 22,
    { centro: true, color: IMAGEN.suave });
  return y + 40;
}

// Crea la imagen: primero en una hoja muy alta, luego la recorta al tamaño justo.
function crearImagenInforme(informe) {
  const borrador = document.createElement("canvas");
  borrador.width = IMAGEN.ancho;
  borrador.height = 6000;
  const alto = pintarInforme(borrador.getContext("2d"), informe);

  const final = document.createElement("canvas");
  final.width = IMAGEN.ancho;
  final.height = alto;
  final.getContext("2d").drawImage(borrador, 0, 0);
  return final;
}

// Celular: abre "Compartir" (ahí se elige WhatsApp). Computadora: descarga el PNG.
async function compartirImagen() {
  if (!ultimoInforme) {
    avisar("Primero carga el informe.");
    return;
  }
  const lienzo = crearImagenInforme(ultimoInforme);
  const blob = await new Promise((listo) => lienzo.toBlob(listo, "image/png"));
  const nombre = "informe-" + ultimoInforme.fecha + "-" + ultimoInforme.turno.clave + ".png";
  const archivo = new File([blob], nombre, { type: "image/png" });

  const esCelular = window.matchMedia("(pointer: coarse)").matches;   // pantalla táctil
  if (esCelular && navigator.canShare && navigator.canShare({ files: [archivo] })) {
    try {
      await navigator.share({ files: [archivo], title: "Informe de turno" });
    } catch (error) {
      if (error.name !== "AbortError") avisar("No se pudo compartir: " + error.message);
      // AbortError = la persona cerró el menú de Compartir; no es un error.
    }
    return;
  }
  const enlace = document.createElement("a");     // descarga en la computadora
  enlace.href = URL.createObjectURL(blob);
  enlace.download = nombre;
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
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
document.getElementById("boton-imagen").addEventListener("click", compartirImagen);
document.getElementById("boton-cerrar-dia").addEventListener("click", pedirCerrarDia);
