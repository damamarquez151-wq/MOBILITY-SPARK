// =====================================================================
//  Pestaña "Ruta": Estado de la ruta, dibujada como línea del metro.
//    GET /api/tramos?jornada_id=   → los dos sentidos; cada tramo trae "ahora" y "proxima_hora"
//  Guía: "Estado de la ruta — guía para el frontend" (Jesús). Solo consulta, no cambia nada.
//  Usa cosas de sesion.js, jornada.js y checadas.js (pedirConSesion, leerError, modo…).
// =====================================================================

let vistaRuta = "ahora";       // "ahora" o "proxima_hora": de qué campo se lee todo
let ultimaRuta = null;         // la última respuesta buena, para cambiar de vista sin pedir otra vez

const LEYENDA_RUTA = [
  { estado: "libre", texto: "Libre (como lo programado o mejor)" },
  { estado: "normal", texto: "Normal (+2 a +4 min)" },
  { estado: "trafico", texto: "Tráfico (+5 min o más)" },
  { estado: "sin_datos", texto: "Sin datos" },
];

const DE_DONDE_SALE = {
  ahora: "Sale de las horas capturadas: cuánto tardaron las últimas 3 unidades en cada tramo " +
    "(últimos 45 minutos), contra lo programado. \"Tráfico\" significa más lento de lo programado.",
  proxima_hora: "La IA pronostica cuándo pasará cada unidad en camino por los puntos que le faltan. " +
    "Cada tramo compara esos pronósticos con lo programado para la próxima hora. " +
    "Error promedio del modelo: unos 3 minutos.",
};

// ---------- Textos de cada tramo (tabla "Textos de cada tramo" de la guía) ----------
function etiquetaTramo(vista) {
  if (vista.estado === "sin_datos") return "sin datos";
  if (vista.extra_min > 0) return "+" + vista.extra_min + " min";
  if (vista.extra_min < 0) return vista.extra_min + " min";
  return "a tiempo";
}

function detalleTramo(vista, programados) {
  const prog = programados === null ? "" : "prog " + programados;
  if (vista.estado === "sin_datos") return programados === null ? "" : prog + " min";
  return vista.minutos + " min" + (prog ? " · " + prog : "");
}

// sentido_id 1 = ida, 2 = regreso.  "Huixquilucan→Toreo" → "Ida · Huixquilucan → Toreo"
function tituloSentido(sentido) {
  return (sentido.sentido_id === 1 ? "Ida · " : "Regreso · ") + sentido.sentido.replace("→", " → ");
}

// ---------- Pedir los datos ----------
async function cargarRuta() {
  const aviso = document.getElementById("ruta-aviso");
  try {
    const respuesta = SIN_SERVIDOR
      ? await fetch("demo/tramos_demo.json")
      : await pedirConSesion("/api/tramos?jornada_id=" + jornadaActual.id);
    if (respuesta.status === 503) {
      ultimaRuta = null;
      document.getElementById("ruta-contenido").innerHTML = "";
      aviso.textContent = "El estado de la ruta no está disponible por ahora.";
      return;
    }
    if (!respuesta.ok) throw new Error(await leerError(respuesta));
    ultimaRuta = await respuesta.json();
    aviso.textContent = "";
    dibujarRuta();
  } catch (error) {
    if (ultimaRuta && error instanceof TypeError) {
      // Falló la red: dejamos lo último que se vio y avisamos en pequeño.
      aviso.textContent = "Sin conexión: datos de las " + ultimaRuta.generado_a_las + ".";
    } else {
      aviso.textContent = "No se pudo cargar el estado de la ruta: " + error.message;
    }
  }
}

// ---------- Dibujar ----------
// Un tramo = etiqueta arriba, la barra de color con el círculo del punto donde empieza,
// y abajo el nombre del punto y el detalle.
function crearTramo(tramo) {
  const vista = tramo[vistaRuta];
  const caja = document.createElement("div");
  caja.className = "tramo-ruta ruta-" + vista.estado;

  const etiqueta = document.createElement("span");
  etiqueta.className = "etiqueta-tramo";
  etiqueta.textContent = etiquetaTramo(vista);

  const barra = document.createElement("div");
  barra.className = "barra-tramo";
  const punto = document.createElement("span");
  punto.className = "punto-ruta";
  barra.appendChild(punto);

  const nombre = document.createElement("span");
  nombre.className = "nombre-punto";
  nombre.textContent = tramo.desde;

  const detalle = document.createElement("span");
  detalle.className = "detalle-tramo";
  detalle.textContent = detalleTramo(vista, tramo.minutos_programados);

  caja.append(etiqueta, barra, nombre, detalle);
  return caja;
}

// El último punto (CANOA o ARCOS): solo el círculo y su nombre.
function crearPuntoFinal(nombrePunto) {
  const caja = document.createElement("div");
  caja.className = "tramo-ruta final";
  const espacio = document.createElement("span");   // ocupa el lugar de la etiqueta, para que el círculo quede en la línea
  espacio.className = "etiqueta-tramo";
  const barra = document.createElement("div");
  barra.className = "barra-tramo";
  const punto = document.createElement("span");
  punto.className = "punto-ruta";
  barra.appendChild(punto);
  const nombre = document.createElement("span");
  nombre.className = "nombre-punto";
  nombre.textContent = nombrePunto;
  caja.append(espacio, barra, nombre);
  return caja;
}

function crearTarjetaRuta(sentido, datos) {
  const tarjeta = document.createElement("section");
  tarjeta.className = "tarjeta-ruta";

  const encabezado = document.createElement("div");
  encabezado.className = "encabezado-ruta";
  const titulo = document.createElement("h3");
  titulo.textContent = tituloSentido(sentido);
  const nota = document.createElement("span");
  nota.className = "nota-ruta";
  nota.textContent = vistaRuta === "ahora"
    ? "Últimas " + datos.unidades_ahora + " unidades por tramo, últimos " + datos.ventana_ahora_min + " min"
    : "Unidades en camino, próximos " + datos.horizonte_min + " min";
  encabezado.append(titulo, nota);

  const linea = document.createElement("div");
  linea.className = "linea-ruta";
  for (const tramo of sentido.tramos) linea.appendChild(crearTramo(tramo));
  linea.appendChild(crearPuntoFinal(sentido.puntos[sentido.puntos.length - 1]));

  // Para lectores de pantalla: un resumen de los tramos con tráfico.
  const conTrafico = sentido.tramos.filter((t) => t[vistaRuta].estado === "trafico");
  linea.setAttribute("role", "img");
  linea.setAttribute("aria-label", (sentido.sentido_id === 1 ? "Ida: " : "Regreso: ") +
    (conTrafico.length
      ? conTrafico.map((t) => "tráfico entre " + t.desde + " y " + t.hasta + ", " + etiquetaTramo(t[vistaRuta])).join("; ")
      : "sin tramos con tráfico"));

  tarjeta.append(encabezado, linea);
  return tarjeta;
}

// Lista de abajo: en Ahora, los tramos en tráfico; en Próxima hora, además los que empeoran 2+ min.
function tramosParaLista(datos) {
  const lista = [];
  for (const sentido of datos.sentidos) {
    for (const tramo of sentido.tramos) {
      const vista = tramo[vistaRuta];
      let empeora = false;
      if (vistaRuta === "proxima_hora" && vista.extra_min !== null && tramo.ahora.extra_min !== null) {
        empeora = vista.extra_min - tramo.ahora.extra_min >= 2;
      }
      if (vista.estado === "trafico" || empeora) {
        lista.push({
          texto: (sentido.sentido_id === 1 ? "Ida" : "Regreso") + " · " + tramo.desde + " → " + tramo.hasta +
            (empeora ? " (empeora)" : ""),
          extra: vista.extra_min,
        });
      }
    }
  }
  return lista.sort((a, b) => b.extra - a.extra);
}

function crearRecuadros(datos) {
  const recuadros = document.createElement("div");
  recuadros.className = "recuadros-ruta";

  const lista = document.createElement("section");
  lista.className = "recuadro-ruta";
  const tituloLista = document.createElement("h3");
  tituloLista.textContent = vistaRuta === "ahora" ? "Tramos con tráfico ahora" : "Tramos que se van a cargar";
  lista.appendChild(tituloLista);
  const tramos = tramosParaLista(datos);
  if (tramos.length === 0) {
    const vacio = document.createElement("p");
    vacio.className = "vacio";
    vacio.textContent = "Sin tramos con tráfico";
    lista.appendChild(vacio);
  }
  for (const t of tramos) {
    const renglon = document.createElement("p");
    renglon.className = "renglon-ruta";
    const nombre = document.createElement("span");
    nombre.textContent = t.texto;
    const extra = document.createElement("strong");
    extra.textContent = (t.extra > 0 ? "+" : "") + t.extra + " min";
    renglon.append(nombre, extra);
    lista.appendChild(renglon);
  }

  const explicacion = document.createElement("section");
  explicacion.className = "recuadro-ruta";
  const tituloExp = document.createElement("h3");
  tituloExp.textContent = "¿De dónde sale?";
  const texto = document.createElement("p");
  texto.textContent = DE_DONDE_SALE[vistaRuta];
  explicacion.append(tituloExp, texto);

  recuadros.append(lista, explicacion);
  return recuadros;
}

function dibujarRuta() {
  const datos = ultimaRuta;
  if (!datos) return;

  // Subtítulo y botones según la vista
  document.getElementById("ruta-subtitulo").textContent = (vistaRuta === "ahora"
    ? "Con las horas capturadas · actualizado a las "
    : "Pronóstico de la IA para la próxima hora · actualizado a las ") + datos.generado_a_las;
  for (const boton of document.querySelectorAll(".vista-ruta button")) {
    boton.setAttribute("aria-pressed", String(boton.dataset.vista === vistaRuta));
  }

  const zona = document.getElementById("ruta-contenido");
  zona.innerHTML = "";

  // Todo en gris: normal al empezar el turno o si nadie ha capturado en un rato.
  const todoGris = datos.sentidos.every((s) => s.tramos.every((t) => t[vistaRuta].estado === "sin_datos"));
  if (todoGris) {
    const aviso = document.createElement("p");
    aviso.className = "ayuda";
    aviso.textContent = "Todavía no hay suficientes horas capturadas para calcular el estado de la ruta.";
    zona.appendChild(aviso);
  }

  for (const sentido of datos.sentidos) zona.appendChild(crearTarjetaRuta(sentido, datos));
  zona.appendChild(crearRecuadros(datos));
}

function cambiarVistaRuta(nuevaVista) {
  vistaRuta = nuevaVista;
  dibujarRuta();            // no se vuelve a pedir: las dos vistas vienen en la misma respuesta
}

// La leyenda se arma una sola vez.
function dibujarLeyendaRuta() {
  const leyenda = document.getElementById("ruta-leyenda");
  for (const { estado, texto } of LEYENDA_RUTA) {
    const elemento = document.createElement("span");
    elemento.className = "leyenda-ruta ruta-" + estado;
    elemento.textContent = texto;
    leyenda.appendChild(elemento);
  }
}

// ---------- Conectar ----------
dibujarLeyendaRuta();
for (const boton of document.querySelectorAll(".vista-ruta button")) {
  boton.addEventListener("click", () => cambiarVistaRuta(boton.dataset.vista));
}
// Se refresca sola cada 60 s, solo mientras la pestaña Ruta está abierta
// (no más seguido: el pronóstico de la IA se calcula en cada llamada).
setInterval(() => {
  if (modo === "ruta" && jornadaActual && !SIN_SERVIDOR) cargarRuta();
}, 60000);