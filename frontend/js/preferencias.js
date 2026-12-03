// =====================================================================
//  Preferencias de vista: modo oscuro y tamaño (zoom).
//  Se guardan en el navegador de cada computadora (localStorage),
//  así se quedan aunque se cierre la pestaña o se salga de la sesión.
// =====================================================================

const CLAVE_PREFERENCIAS = "mobility_preferencias";
const ZOOM_MINIMO = 0.8;
const ZOOM_MAXIMO = 1.5;
const ZOOM_PASO = 0.1;

// Lee lo guardado; si no hay nada (o falla), usa claro y 100 %.
function leerPreferencias() {
  try {
    return { tema: "claro", zoom: 1, ...JSON.parse(localStorage.getItem(CLAVE_PREFERENCIAS)) };
  } catch {
    return { tema: "claro", zoom: 1 };
  }
}

function guardarPreferencias(preferencias) {
  try {
    localStorage.setItem(CLAVE_PREFERENCIAS, JSON.stringify(preferencias));
  } catch {
    // Si el navegador no deja guardar, la preferencia dura solo mientras la página esté abierta.
  }
}

// Pone el tema en <html data-tema="..."> (el CSS cambia los colores con eso)
// y el zoom en <main> (solo el contenido crece; el encabezado se queda igual).
function aplicarPreferencias(preferencias) {
  document.documentElement.dataset.tema = preferencias.tema;
  const contenido = document.querySelector("main");
  if (contenido) contenido.style.zoom = preferencias.zoom;
  if (typeof ajustarAltoTablas === "function") ajustarAltoTablas();   // la caja de la tabla cambia de alto
  // Con letra grande ya no caben dos tablas lado a lado: se ponen una arriba de otra.
  document.documentElement.classList.toggle("zoom-grande", preferencias.zoom > 1.05);

  const botonTema = document.getElementById("boton-tema");
  if (botonTema) botonTema.textContent = (preferencias.tema === "oscuro") ? "Modo claro" : "Modo oscuro";
  const nivel = document.getElementById("nivel-zoom");
  if (nivel) nivel.textContent = Math.round(preferencias.zoom * 100) + "%";
}

let preferencias = leerPreferencias();

// El tema se aplica de inmediato (este archivo va en <head>), para que la página
// no "parpadee" en claro antes de ponerse oscura.
document.documentElement.dataset.tema = preferencias.tema;

function cambiarPreferencia(cambio) {
  preferencias = { ...preferencias, ...cambio };
  guardarPreferencias(preferencias);
  aplicarPreferencias(preferencias);
}

// Redondea a un decimal y no deja pasar de los límites.
function zoomPermitido(valor) {
  return Math.min(ZOOM_MAXIMO, Math.max(ZOOM_MINIMO, Math.round(valor * 10) / 10));
}

// Cuando ya existe toda la página: aplicar zoom y conectar los botones.
document.addEventListener("DOMContentLoaded", () => {
  aplicarPreferencias(preferencias);
  document.getElementById("boton-tema")?.addEventListener("click", () =>
    cambiarPreferencia({ tema: (preferencias.tema === "oscuro") ? "claro" : "oscuro" }));
  document.getElementById("boton-zoom-menos")?.addEventListener("click", () =>
    cambiarPreferencia({ zoom: zoomPermitido(preferencias.zoom - ZOOM_PASO) }));
  document.getElementById("boton-zoom-mas")?.addEventListener("click", () =>
    cambiarPreferencia({ zoom: zoomPermitido(preferencias.zoom + ZOOM_PASO) }));
});