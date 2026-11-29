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

// Qué pestaña se ve (como las hojas del Excel de Damaris):
//   "checadas" = solo para LLENAR la hora real. Sin colores ni cálculos.
//   "tiempos"  = hora programada + minutos de más, con colores. Es la que revisa el jefe.
//   "solicitudes" = verdes y grises esperando al jefe (está en solicitudes.js).
// La monitorista empieza en Checadas; el jefe y el admin, en Tiempos.
let modo = PUEDE_CAPTURAR ? "checadas" : "tiempos";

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
    estado.textContent = textoDelDia();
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

// Arma la tabla de un sentido ("ida" o "regreso") según la pestaña activa.
function dibujarTabla(clave) {
  const datos = datosPorSentido[clave];
  document.getElementById("titulo-" + clave).textContent = datos.sentido;

  const tabla = document.getElementById("tabla-" + clave);
  tabla.innerHTML = "";
  tabla.className = (modo === "tiempos") ? "tabla-tiempos" : "tabla-checadas";

  dibujarEncabezado(tabla, datos);

  const cuerpo = tabla.createTBody();
  for (const fila of datos.filas) {
    const tr = cuerpo.insertRow();
    if (modo === "tiempos") {
      if (fila.color_viaje === "gris") tr.classList.add("gris");
      if (fila.solicitud_pendiente) tr.classList.add("pendiente-viaje");
    }

    tr.insertCell().textContent = fila.eco;
    tr.insertCell().textContent = fila.origen;
    tr.insertCell().textContent = fila.salida;

    for (const punto of datos.puntos) {
      const checada = fila.checadas[punto];
      if (modo === "checadas") {
        dibujarCeldaChecadas(tr, fila, punto, checada);
      } else {
        dibujarCeldasTiempos(tr, clave, fila, punto, checada);
      }
    }
  }
  actualizarContadorSolicitudes(); // el numerito de la pestaña Solicitudes
}

// Encabezado. En Tiempos lleva dos renglones: el punto arriba y "Prog. | Min." abajo.
function dibujarEncabezado(tabla, datos) {
  const thead = tabla.createTHead();
  const renglon1 = thead.insertRow();
  for (const nombre of ["ECO", "ORIGEN", "SALIDA"]) {
    const th = document.createElement("th");
    th.textContent = nombre;
    if (modo === "tiempos") th.rowSpan = 2; // ocupa los dos renglones
    renglon1.appendChild(th);
  }
  for (const punto of datos.puntos) {
    const th = document.createElement("th");
    th.textContent = punto;
    if (modo === "tiempos") th.colSpan = 2; // ocupa dos columnas: Prog. y Min.
    renglon1.appendChild(th);
  }
  if (modo === "tiempos") {
    const renglon2 = thead.insertRow();
    for (const punto of datos.puntos) {
      for (const texto of ["Prog.", "Min."]) {
        const th = document.createElement("th");
        th.textContent = texto;
        th.className = "sub";
        renglon2.appendChild(th);
      }
    }
  }
}

// CHECADAS: una celda por punto, solo para llenar la hora real.
function dibujarCeldaChecadas(tr, fila, punto, checada) {
  const celda = tr.insertCell();
  if (!checada) {
    celda.className = "no-aplica"; // este origen no pasa por este punto
    return;
  }
  if (!PUEDE_CAPTURAR) {
    celda.textContent = checada.hora_real ?? "";
    return;
  }
  const entrada = document.createElement("input");
  entrada.type = "text";
  entrada.inputMode = "numeric";        // en celular abre el teclado de números
  entrada.maxLength = 5;
  entrada.value = checada.hora_real ?? "";
  entrada.setAttribute("aria-label", "Hora real eco " + fila.eco + " en " + punto);
  entrada.addEventListener("change", () => capturarHora(entrada, checada, celda));
  entrada.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      bajarAlSiguiente(entrada);
    }
  });
  celda.appendChild(entrada);
}

// TIEMPOS: dos celdas por punto: la hora programada y los minutos de más (con colores).
function dibujarCeldasTiempos(tr, clave, fila, punto, checada) {
  const celdaProg = tr.insertCell();
  const celdaMin = tr.insertCell();
  celdaProg.className = "prog";
  celdaMin.className = "min";
  if (!checada) {
    celdaProg.classList.add("no-aplica");
    celdaMin.classList.add("no-aplica");
    return;
  }

  celdaProg.textContent = checada.hora_programada ?? "";
  celdaMin.textContent = textoDiferencia(checada.delta_min);
  if (checada.delta_min > 0) celdaMin.classList.add("tarde");
  if (checada.delta_min < 0) celdaMin.classList.add("adelantado");
  if (COLORES_VALIDOS.includes(checada.color)) celdaMin.classList.add(checada.color);
  if (checada.solicitud_pendiente) celdaMin.classList.add("pendiente");
  celdaProg.title = textoDetalle(checada);
  celdaMin.title = textoDetalle(checada);

  // Clic derecho sobre los minutos: amarillo / verde / gris (solo la monitorista)
  if (PUEDE_CAPTURAR) {
    celdaMin.addEventListener("contextmenu", (evento) =>
      abrirMenu(evento, celdaMin, { clave, fila, punto, checada }));
  }
}

// ---------- 3b) Menú de la celda (clic derecho) ----------

// Recuerda en qué celda se abrió el menú: {clave, fila, punto, checada}
let celdaDelMenu = null;

function abrirMenu(evento, celda, datosCelda) {
  evento.preventDefault(); // que no salga el menú normal del navegador
  celdaDelMenu = datosCelda;
  const { fila, checada } = datosCelda;
  const menu = document.getElementById("menu-celda");

  // Cada opción se apaga cuando no tiene sentido
  const botonAmarillo = menu.querySelector('[data-accion="amarillo"]');
  botonAmarillo.textContent = (checada.color === "amarillo") ? "Quitar amarillo" : "Poner amarillo";
  botonAmarillo.disabled = checada.color === "verde" || fila.color_viaje === "gris";
  menu.querySelector('[data-accion="verde"]').disabled =
    !checada.hora_real || checada.color === "verde" || Boolean(checada.solicitud_pendiente);
  menu.querySelector('[data-accion="gris"]').disabled =
    fila.color_viaje === "gris" || Boolean(fila.solicitud_pendiente);

  // El menú aparece debajo de la celda; si no cabe abajo, arriba.
  menu.hidden = false; // primero se muestra para poder medirlo
  const rect = celda.getBoundingClientRect();
  const alto = menu.offsetHeight;
  const ancho = menu.offsetWidth;
  const cabeAbajo = rect.bottom + alto + 8 <= window.innerHeight;
  menu.style.top = (cabeAbajo ? rect.bottom + 4 : rect.top - alto - 4) + "px";
  menu.style.left = Math.min(rect.left, window.innerWidth - ancho - 8) + "px";
  const primero = menu.querySelector("button:not(:disabled)");
  if (primero) primero.focus();
}

function cerrarMenu() {
  document.getElementById("menu-celda").hidden = true;
}

// Se cierra con clic afuera, con Escape o al mover la página
document.addEventListener("click", (evento) => {
  if (!evento.target.closest("#menu-celda")) cerrarMenu();
});
document.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape") cerrarMenu();
});
window.addEventListener("scroll", cerrarMenu);

// Qué hace cada opción del menú
document.getElementById("menu-celda").addEventListener("click", (evento) => {
  const boton = evento.target.closest("button[data-accion]");
  if (!boton || !celdaDelMenu) return;
  const { clave, fila, punto, checada } = celdaDelMenu;
  cerrarMenu();
  if (boton.dataset.accion === "amarillo") {
    cambiarAmarillo(checada);
    dibujarTabla(clave);
  } else {
    pedirMotivo(boton.dataset.accion, clave, fila, punto, checada);
  }
});

// HOY: solo en pantalla. MAÑANA: PATCH /api/checadas/{id}/color
//   {color_manual: "amarillo"} para poner, {color_manual: "sin_color"} para quitar.
function cambiarAmarillo(checada) {
  checada.color = (checada.color === "amarillo") ? null : "amarillo";
}

// Abre la ventanita para escribir el motivo del verde o del gris.
function pedirMotivo(tipo, clave, fila, punto, checada) {
  const dialogo = document.getElementById("dialogo-motivo");
  const motivo = dialogo.querySelector("textarea");
  if (tipo === "verde") {
    dialogo.querySelector("#dialogo-titulo").textContent = "Pedir verde (tráfico)";
    dialogo.querySelector("#dialogo-detalle").textContent =
      "Eco " + fila.eco + " en " + punto + " · " + textoDetalle(checada);
  } else {
    dialogo.querySelector("#dialogo-titulo").textContent = "Pedir gris (descompuesta o corrida perdida)";
    dialogo.querySelector("#dialogo-detalle").textContent =
      "Eco " + fila.eco + " · salida " + fila.salida + " · todo el viaje";
  }
  motivo.value = "";
  dialogo.returnValue = ""; // borra la respuesta de la vez anterior
  dialogo.onclose = () => {
    if (dialogo.returnValue !== "enviar") return; // canceló
    enviarSolicitud(tipo, fila, checada, motivo.value.trim());
    dibujarTabla(clave);
  };
  dialogo.showModal();
}

// HOY: solo marca "pendiente" en pantalla (borde punteado).
// MAÑANA: POST /api/solicitudes {tipo: "verde", checada_id, motivo} o {tipo: "gris", viaje_id, motivo}
function enviarSolicitud(tipo, fila, checada, motivo) {
  const solicitud = { solicitud_id: Date.now(), tipo: tipo, motivo: motivo };
  if (tipo === "verde") {
    checada.solicitud_pendiente = solicitud;
  } else {
    fila.solicitud_pendiente = solicitud;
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
  formulario.addEventListener("submit", (evento) => agregarViaje(evento, clave));
  // Al volver a escribir en el formulario, se borra el aviso anterior.
  formulario.addEventListener("input", () => {
    document.getElementById("mensaje-" + clave).textContent = "";
  });
}

// Pestañas Checadas / Tiempos.
function cambiarPestana(nuevoModo) {
  modo = nuevoModo;
  for (const nombre of ["checadas", "tiempos", "solicitudes"]) {
    const pestana = document.getElementById("pestana-" + nombre);
    pestana.classList.toggle("activa", nombre === modo);
    pestana.setAttribute("aria-selected", String(nombre === modo));
  }
  // Checadas: las dos tablas lado a lado. Tiempos: una arriba de otra (son más anchas).
  // Solicitudes: no hay tablas, solo la lista.
  document.getElementById("tablas").classList.toggle("apiladas", modo === "tiempos");
  document.getElementById("tablas").hidden = (modo === "solicitudes");
  document.getElementById("panel-solicitudes").hidden = (modo !== "solicitudes");
  // Formularios solo en Checadas; la ayuda del clic derecho solo en Tiempos.
  for (const clave of Object.keys(SENTIDOS)) {
    document.getElementById("form-" + clave).hidden = !(PUEDE_CAPTURAR && modo === "checadas");
  }
  document.getElementById("ayuda-menu").hidden = !(PUEDE_CAPTURAR && modo === "tiempos");
  cerrarMenu();
  for (const clave of Object.keys(datosPorSentido)) dibujarTabla(clave);
  if (modo === "solicitudes") dibujarSolicitudes();
}
document.getElementById("pestana-checadas").addEventListener("click", () => cambiarPestana("checadas"));
document.getElementById("pestana-tiempos").addEventListener("click", () => cambiarPestana("tiempos"));
document.getElementById("pestana-solicitudes").addEventListener("click", () => cambiarPestana("solicitudes"));

// ---------- 6) Arrancar ----------
cambiarPestana(modo); // deja botones, formularios y ayuda como deben estar
// Primero el día (puede pedir "Abrir el día"); después las tablas.
async function iniciar() {
  const jornada = await prepararJornada();
  if (!jornada) return; // falta abrir el día o este usuario no tiene acceso
  document.getElementById("contenido-dia").hidden = false;
  cargarTodo();
}
if (sesion) iniciar();