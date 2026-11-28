// De dónde salen los datos.
// Hoy: el archivo de ejemplo. Cuando Jesús termine: su servidor (solo cambia esta línea).
const URL_DATOS = "demo/checadas_demo.json";

// 1) Ir por los datos y, cuando lleguen, dibujar la tabla.
async function cargarChecadas() {
  const estado = document.getElementById("estado");
  try {
    const respuesta = await fetch(URL_DATOS);
    if (!respuesta.ok) {
      throw new Error("el servidor respondió " + respuesta.status);
    }
    const datos = await respuesta.json();
    dibujarTabla(datos, "tabla-ida", "titulo-ida");
    estado.textContent = "Datos del " + datos.fecha;
  } catch (error) {
    estado.textContent = "No se pudieron cargar los datos: " + error.message;
  }
}

// 2) Armar la tabla: encabezado + una fila por viaje.
function dibujarTabla(datos, idTabla, idTitulo) {
  document.getElementById(idTitulo).textContent = datos.sentido;

  const tabla = document.getElementById(idTabla);
  tabla.innerHTML = ""; // la vaciamos por si ya tenía algo

  // Encabezado: ECO, ORIGEN, SALIDA y los puntos de control
  const encabezado = tabla.createTHead().insertRow();
  for (const nombre of ["ECO", "ORIGEN", "SALIDA", ...datos.puntos]) {
    const celda = document.createElement("th");
    celda.textContent = nombre;
    encabezado.appendChild(celda);
  }

  // Cuerpo: una fila por cada viaje
  const cuerpo = tabla.createTBody();
  for (const fila of datos.filas) {
    const tr = cuerpo.insertRow();
    tr.insertCell().textContent = fila.eco;
    tr.insertCell().textContent = fila.origen;
    tr.insertCell().textContent = fila.salida;

    // Una celda por punto de control, con la hora real (o vacía si aún no pasa)
    for (const punto of datos.puntos) {
      const checada = fila.checadas[punto];
      const celda = tr.insertCell();
      celda.textContent = checada && checada.hora_real ? checada.hora_real : "";
    }
  }
}

// 3) Arrancar en cuanto cargue la página.
cargarChecadas();