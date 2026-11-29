// De dónde salen los datos.
// Hoy: el archivo de ejemplo. Cuando Jesús termine: su servidor (solo cambia esta línea).
const URL_DATOS = "demo/checadas_demo.json";

// Qué se ve en las celdas:
//   "horas"       = la hora real, y se puede CAPTURAR (como la hoja CHECADAS del Excel)
//   "diferencias" = minutos tarde (+) o adelantado (−), solo lectura (como la hoja TIEMPOS)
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

// ---------- Ayudantes ----------

// Convierte 5 → "+5", -1 → "-1", 0 → "0", null → "".
function textoDiferencia(delta) {
  if (delta === null || delta === undefined) return "";
  if (delta > 0) return "+" + delta;
  return String(delta);
}

// "14:32" → 872 (minutos desde medianoche)
function aMinutos(hhmm) {
  const [horas, minutos] = hhmm.split(":").map(Number);
  return horas * 60 + minutos;
}

// Lo que escribe Damaris → hora "HH:MM".
// "1506", "15:06", "906" → "15:06", "15:06", "09:06"
// "" → "" (borrar)      "1599", "abc", "2500" → null (inválido)
function convertirHora(texto) {
  const limpio = texto.trim().replace(":", "");
  if (limpio === "") return "";
  if (!/^\d{3,4}$/.test(limpio)) return null;
  const numero = Number(limpio);
  const horas = Math.floor(numero / 100);
  const minutos = numero % 100;
  if (horas > 23 || minutos > 59) return null;
  return String(horas).padStart(2, "0") + ":" + String(minutos).padStart(2, "0");
}

// El globito que aparece al dejar el mouse sobre una celda.
function textoDetalle(checada) {
  if (!checada.hora_programada) return "Sin hora programada (se calcula al conectar con el servidor)";
  if (!checada.hora_real) return "Programada " + checada.hora_programada + " · aún no pasa";
  return "Programada " + checada.hora_programada + " · Real " + checada.hora_real +
    " · " + textoDiferencia(checada.delta_min) + " min";
}

// ---------- Captura ----------

// HOY: guarda solo en la pantalla y calcula la diferencia aquí.
// MAÑANA: aquí va el PATCH /api/checadas/{id} de Jesús, y el servidor
// regresa la diferencia y el amarillo ya calculados.
function guardarHora(checada, hora) {
  checada.hora_real = hora;
  if (hora === null || !checada.hora_programada) {
    checada.delta_min = null;
    return;
  }
  let delta = aMinutos(hora) - aMinutos(checada.hora_programada);
  if (delta < -720) delta += 1440; // pasó la medianoche
  if (delta > 720) delta -= 1440;
  checada.delta_min = delta;
}

// Se ejecuta cuando Damaris termina de escribir en una celda (Tab, Enter o clic afuera).
function capturarHora(entrada, checada, celda) {
  const hora = convertirHora(entrada.value);
  if (hora === null) {
    celda.classList.add("error");
    celda.title = "Escribe la hora así: 1506 o 15:06";
    return; // no se guarda nada
  }
  celda.classList.remove("error");
  entrada.value = hora;
  guardarHora(checada, hora === "" ? null : hora);
  celda.title = textoDetalle(checada);
}

// Enter = bajar a la misma columna del siguiente viaje (como en Excel).
function bajarAlSiguiente(entrada) {
  const celda = entrada.parentElement;
  const filaSiguiente = celda.parentElement.nextElementSibling;
  if (!filaSiguiente) return;
  const destino = filaSiguiente.cells[celda.cellIndex].querySelector("input");
  if (destino) destino.focus();
}

// ---------- Dibujar ----------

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
    if (fila.color_viaje === "gris") tr.classList.add("gris");
    if (fila.solicitud_pendiente) tr.classList.add("pendiente-viaje");

    tr.insertCell().textContent = fila.eco;
    tr.insertCell().textContent = fila.origen;
    tr.insertCell().textContent = fila.salida;

    for (const punto of datos.puntos) {
      const checada = fila.checadas[punto];
      const celda = tr.insertCell();
      if (!checada) continue; // este origen no pasa por este punto

      if (modo === "horas") {
        // Una cajita para escribir la hora dentro de la celda
        const entrada = document.createElement("input");
        entrada.type = "text";
        entrada.inputMode = "numeric";        // en celular abre el teclado de números
        entrada.maxLength = 5;
        entrada.value = checada.hora_real ?? "";
        entrada.placeholder = checada.hora_programada ?? ""; // la programada, en gris clarito
        entrada.setAttribute("aria-label", "Hora real eco " + fila.eco + " en " + punto);
        entrada.addEventListener("change", () => capturarHora(entrada, checada, celda));
        entrada.addEventListener("keydown", (evento) => {
          if (evento.key === "Enter") {
            evento.preventDefault();
            bajarAlSiguiente(entrada);
          }
        });
        celda.appendChild(entrada);
      } else {
        celda.textContent = textoDiferencia(checada.delta_min);
        if (checada.delta_min > 0) celda.classList.add("tarde");
        if (checada.delta_min < 0) celda.classList.add("adelantado");
      }

      if (COLORES_VALIDOS.includes(checada.color)) celda.classList.add(checada.color);
      if (checada.solicitud_pendiente) celda.classList.add("pendiente");
      celda.title = textoDetalle(checada);
    }
  }
}

// ---------- Agregar viaje ----------

// TEMPORAL: solo mientras no está el servidor de Jesús.
// Minutos de origen C en la ida (CONTEXTO_IA.md). Los demás orígenes quedan sin hora programada.
// MAÑANA se borra este bloque y se usa POST /api/viajes, que calcula todo en el servidor.
const MINUTOS_C = {
  manana: [6, 13, 20, 22, 25, 32, 38, 40], // salidas de 4:00 a 8:59
  tarde: [8, 15, 23, 26, 30, 36, 42, 44],  // salidas de 9:00 a 23:59
};

// "14:00" + 8 → "14:08"
function sumarMinutos(hhmm, minutos) {
  const total = (aMinutos(hhmm) + minutos) % 1440;
  return String(Math.floor(total / 60)).padStart(2, "0") + ":" + String(total % 60).padStart(2, "0");
}

// Arma una fila nueva con la misma forma que manda el servidor.
function crearFilaTemporal(datos, eco, origen, salida) {
  const minutosSalida = aMinutos(salida);
  const franja = (minutosSalida >= 4 * 60 && minutosSalida < 9 * 60) ? "manana" : "tarde";
  const fila = {
    viaje_id: Date.now(), // un número único de mentira
    eco: eco,
    origen: origen,
    salida: salida,
    color_viaje: null,
    solicitud_pendiente: null,
    checadas: {},
  };
  datos.puntos.forEach((punto, i) => {
    fila.checadas[punto] = {
      checada_id: null,
      hora_programada: origen === "C" ? sumarMinutos(salida, MINUTOS_C[franja][i]) : null,
      hora_real: null,
      delta_min: null,
      color: null,
      solicitud_pendiente: null,
    };
  });
  return fila;
}
// FIN DE LO TEMPORAL

// Cuando Damaris da "Agregar viaje" (o Enter dentro del formulario).
document.getElementById("form-ida").addEventListener("submit", (evento) => {
  evento.preventDefault(); // sin esto, el navegador recargaría la página
  const formulario = evento.target;
  const mensaje = document.getElementById("mensaje-ida");

  const eco = formulario.eco.value.trim();
  const origen = formulario.origen.value;
  const salida = convertirHora(formulario.salida.value);

  if (!eco) {
    mensaje.textContent = "Falta el eco.";
    return;
  }
  if (!salida) {
    mensaje.textContent = "Escribe la salida así: 1432 o 14:32.";
    return;
  }
  if (!ultimosDatos) return; // los datos aún no llegan

  // MAÑANA: aquí va await POST /api/viajes, que responde la fila ya calculada.
  const fila = crearFilaTemporal(ultimosDatos, eco, origen, salida);

  ultimosDatos.filas.push(fila);
  ultimosDatos.filas.sort((a, b) => aMinutos(a.salida) - aMinutos(b.salida)); // orden por salida
  dibujarTabla(ultimosDatos, "tabla-ida", "titulo-ida");

  mensaje.textContent = "Viaje " + eco + " de las " + salida + " agregado.";
  formulario.eco.value = "";
  formulario.salida.value = "";
  formulario.eco.focus(); // lista para el siguiente viaje
});

// Al volver a escribir en el formulario, se borra el aviso anterior.
document.getElementById("form-ida").addEventListener("input", () => {
  document.getElementById("mensaje-ida").textContent = "";
});

// 3) El botón cambia entre "horas" y "diferencias" y redibuja.
document.getElementById("boton-modo").addEventListener("click", () => {
  modo = (modo === "horas") ? "diferencias" : "horas";
  document.getElementById("boton-modo").textContent =
    (modo === "horas") ? "Ver diferencias" : "Ver horas";
  if (ultimosDatos) dibujarTabla(ultimosDatos, "tabla-ida", "titulo-ida");
});

// 4) Arrancar en cuanto cargue la página.
cargarChecadas();