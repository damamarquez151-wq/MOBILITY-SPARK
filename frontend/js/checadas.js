// De dónde salen los datos.
// Hoy: el archivo de ejemplo. Cuando Jesús termine: su servidor (solo cambia esta línea).
const URL_DATOS = "demo/checadas_demo.json";

// Qué se ve en las celdas:
//   "horas"       = la hora real (como la hoja CHECADAS del Excel)
//   "diferencias" = minutos tarde (+) o adelantado (−) (como la hoja TIEMPOS)
let modo = "horas";

// Guardamos los últimos datos para poder redibujar sin volver a pedirlos.
let ultimosDatos = null;

// Colores que puede traer una celda (los mismos que usa el Excel de Damaris).
const COLORES_VALIDOS = ["amarillo", "verde", "gris"];

// 1) Ir por los datos y, cuando lleguen, dibujar la tabla.
async function cargarChecadas() {
  const estado = document.getElementById("estado");
  try {
    const respuesta = await fetch(URL_DATOS);
    if (!respuesta.ok) {
      throw new Error("el servidor respondió " + respuesta.status);
    }
    const datos = await respuesta.json();
    ultimosDatos = datos;
    dibujarTabla(datos, "tabla-ida", "titulo-ida");
    estado.textContent = "Datos del " + datos.fecha;
  } catch (error) {
    estado.textContent = "No se pudieron cargar los datos: " + error.message;
  }
}

// Convierte 5 → "+5", -1 → "-1", 0 → "0", null → "".
function textoDiferencia(delta) {
  if (delta === null || delta === undefined) return "";
  if (delta > 0) return "+" + delta;
  return String(delta);
}

// 2) Armar la tabla: encabezado + una fila por viaje.
function dibujarTabla(datos, idTabla, idTitulo) {
  document.getElementById(idTitulo).textContent = datos.sentido;

  const tabla = document.getElementById(idTabla);
  tabla.innerHTML = "";

  // Encabezado
  const encabezado = tabla.createTHead().insertRow();
  for (const nombre of ["ECO", "ORIGEN", "SALIDA", ...datos.puntos]) {
    const celda = document.createElement("th");
    celda.textContent = nombre;
    encabezado.appendChild(celda);
  }

  // Cuerpo
  const cuerpo = tabla.createTBody();
  for (const fila of datos.filas) {
    const tr = cuerpo.insertRow();

    // Viaje completo en gris (corrida perdida o unidad descompuesta, aprobada por el jefe)
    if (fila.color_viaje === "gris") tr.classList.add("gris");
    // Viaje con una solicitud de gris esperando al jefe
    if (fila.solicitud_pendiente) tr.classList.add("pendiente-viaje");

    tr.insertCell().textContent = fila.eco;
    tr.insertCell().textContent = fila.origen;
    tr.insertCell().textContent = fila.salida;

    for (const punto of datos.puntos) {
      const checada = fila.checadas[punto];
      const celda = tr.insertCell();
      if (!checada) continue; // este origen no pasa por este punto

      // ¿Qué texto se ve?
      if (modo === "horas") {
        celda.textContent = checada.hora_real ?? "";
      } else {
        celda.textContent = textoDiferencia(checada.delta_min);
        if (checada.delta_min > 0) celda.classList.add("tarde");
        if (checada.delta_min < 0) celda.classList.add("adelantado");
      }

      // ¿De qué color es la celda?
      if (COLORES_VALIDOS.includes(checada.color)) {
        celda.classList.add(checada.color);
      }
      // ¿Tiene un verde esperando aprobación del jefe?
      if (checada.solicitud_pendiente) {
        celda.classList.add("pendiente");
      }

      // Al pasar el mouse: todo el detalle de la celda
      celda.title = checada.hora_real
        ? "Programada " + checada.hora_programada + " · Real " + checada.hora_real +
          " · " + textoDiferencia(checada.delta_min) + " min"
        : "Programada " + checada.hora_programada + " · aún no pasa";
    }
  }
}

// 3) El botón cambia entre "horas" y "diferencias" y redibuja.
document.getElementById("boton-modo").addEventListener("click", () => {
  modo = (modo === "horas") ? "diferencias" : "horas";
  document.getElementById("boton-modo").textContent =
    (modo === "horas") ? "Ver diferencias" : "Ver horas";
  if (ultimosDatos) dibujarTabla(ultimosDatos, "tabla-ida", "titulo-ida");
});

// 4) Arrancar en cuanto cargue la página.
cargarChecadas();