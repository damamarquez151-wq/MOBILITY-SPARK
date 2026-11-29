// =====================================================================
//  Mobility Spark · Pantalla de checadas
//  El MISMO código dibuja las dos tablas (ida y regreso).
// =====================================================================

// ---------- 0) Sesión ----------
// Sin sesión no se ve nada: exigirSesion() manda al login (está en sesion.js).
const sesion = exigirSesion();

// Solo la monitorista captura. El jefe y el admin ven la tabla en modo lectura.
const PUEDE_CAPTURAR = sesion !== null && sesion.rol === "monitorista";

if (sesion) {
  document.getElementById("nombre-usuario").textContent =
    sesion.nombre + " · " + (NOMBRES_ROL[sesion.rol] ?? sesion.rol);
}
document.getElementById("boton-salir").addEventListener("click", cerrarSesion);

// Configuración de cada sentido. Todo lo que cambia entre ida y regreso vive aquí.
//   url:     de dónde salen los datos. Hoy: archivos de ejemplo.
//            Cuando Jesús termine: GET /api/checadas?jornada_id=…&sentido_id=…
//   minutos: TEMPORAL, solo mientras no está el servidor (ver "Agregar viaje").
const SENTIDOS = {
  ida: {
    url: "demo/checadas_demo.json",
    minutos: {
      C: { manana: [6, 13, 20, 22, 25, 32, 38, 40], tarde: [8, 15, 23, 26, 30, 36, 42, 44] },
    },
  },
  regreso: {
    url: "demo/checadas_regreso_demo.json",
    minutos: {
      NORMAL: { manana: [6, 16, 22, 30, 37, 41, 50], tarde: [8, 18, 24, 32, 39, 43, 52] },
      H: { manana: [6, 16, 22, 30, 37, 41, 50], tarde: [8, 18, 24, 32, 39, 43, 52] },
      I: { manana: [6, 16, 22, 30, 37, 41, 50], tarde: [8, 18, 24, 32, 39, 43, 52] },
    },
  },
};

// Qué se ve en las celdas:
//   "horas"       = la hora real, y se puede CAPTURAR (como la hoja CHECADAS del Excel)
//   "diferencias" = minutos tarde (+) o adelantado (−), solo lectura (como la hoja TIEMPOS)
let modo = "horas";

// Los datos de cada tabla, guardados para redibujar sin volver a pedirlos.
// Queda así: { ida: {…datos…}, regreso: {…datos…} }
const datosPorSentido = {};

// Colores que puede traer una celda (los mismos que usa el Excel de Damaris).
const COLORES_VALIDOS = ["amarillo", "verde", "gris"];

// ---------- 1) Cargar ----------

// Pide los datos de UN sentido y dibuja su tabla.
async function cargarSentido(clave) {
  const respuesta = await pedirConSesion(SENTIDOS[clave].url);
  if (!respuesta.ok) {
    throw new Error("el servidor respondió " + respuesta.status + " (" + clave + ")");
  }
  datosPorSentido[clave] = await respuesta.json();
  dibujarTabla(clave);
}

// Pide los dos sentidos al mismo tiempo.
async function cargarTodo() {
  const estado = document.getElementById("estado");
  try {
    await Promise.all(Object.keys(SENTIDOS).map(cargarSentido));
    estado.textContent = "Datos del " + datosPorSentido.ida.fecha;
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

// "14:00" + 8 → "14:08"
function sumarMinutos(hhmm, minutos) {
  const total = (aMinutos(hhmm) + minutos) % 1440;
  return String(Math.floor(total / 60)).padStart(2, "0") + ":" + String(total % 60).padStart(2, "0");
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

// ---------- 2) Captura ----------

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

// ---------- 3) Dibujar ----------

// Arma la tabla de un sentido ("ida" o "regreso").
function dibujarTabla(clave) {
  const datos = datosPorSentido[clave];
  document.getElementById("titulo-" + clave).textContent = datos.sentido;

  const tabla = document.getElementById("tabla-" + clave);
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

      if (modo === "horas" && !PUEDE_CAPTURAR) {
        // Jefe o admin: solo ven la hora, sin cajita para escribir
        celda.textContent = checada.hora_real ?? "";
      } else if (modo === "horas") {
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

// ---------- 4) Agregar viaje ----------

// TEMPORAL: solo mientras no está el servidor de Jesús.
// Arma una fila nueva con la misma forma que manda el servidor, con los minutos
// de SENTIDOS[clave].minutos. Los orígenes que no están ahí quedan sin hora programada.
// MAÑANA se borra y se usa POST /api/viajes, que calcula todo en el servidor.
function crearFilaTemporal(clave, eco, origen, salida) {
  const datos = datosPorSentido[clave];
  const minutosSalida = aMinutos(salida);
  const franja = (minutosSalida >= 4 * 60 && minutosSalida < 9 * 60) ? "manana" : "tarde";
  const tabla = SENTIDOS[clave].minutos[origen]; // undefined si el origen no está en la lista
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
      hora_programada: tabla ? sumarMinutos(salida, tabla[franja][i]) : null,
      hora_real: null,
      delta_min: null,
      color: null,
      solicitud_pendiente: null,
    };
  });
  return fila;
}
// FIN DE LO TEMPORAL

// Cuando Damaris da "Agregar viaje" (o Enter dentro del formulario) en una tabla.
function agregarViaje(evento, clave) {
  evento.preventDefault(); // sin esto, el navegador recargaría la página
  const formulario = evento.target;
  const mensaje = document.getElementById("mensaje-" + clave);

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
  const datos = datosPorSentido[clave];
  if (!datos) return; // los datos aún no llegan

  // MAÑANA: aquí va await POST /api/viajes, que responde la fila ya calculada.
  const fila = crearFilaTemporal(clave, eco, origen, salida);

  datos.filas.push(fila);
  datos.filas.sort((a, b) => aMinutos(a.salida) - aMinutos(b.salida)); // orden por salida
  dibujarTabla(clave);

  mensaje.textContent = "Viaje " + eco + " de las " + salida + " agregado.";
  formulario.eco.value = "";
  formulario.salida.value = "";
  formulario.eco.focus(); // lista para el siguiente viaje
}

// ---------- 5) Conectar botones y formularios ----------

// Cada formulario ("form-ida", "form-regreso") usa la misma función con su clave.
for (const clave of Object.keys(SENTIDOS)) {
  const formulario = document.getElementById("form-" + clave);
  formulario.hidden = !PUEDE_CAPTURAR; // el jefe no agrega viajes
  formulario.addEventListener("submit", (evento) => agregarViaje(evento, clave));
  // Al volver a escribir en el formulario, se borra el aviso anterior.
  formulario.addEventListener("input", () => {
    document.getElementById("mensaje-" + clave).textContent = "";
  });
}

// El botón cambia entre "horas" y "diferencias" y redibuja las dos tablas.
document.getElementById("boton-modo").addEventListener("click", () => {
  modo = (modo === "horas") ? "diferencias" : "horas";
  document.getElementById("boton-modo").textContent =
    (modo === "horas") ? "Ver diferencias" : "Ver horas";
  for (const clave of Object.keys(datosPorSentido)) dibujarTabla(clave);
});

// ---------- 6) Arrancar ----------
if (sesion) cargarTodo();