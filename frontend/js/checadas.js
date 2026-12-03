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
//   sentido_id: el número del sentido en la base (1 = ida, 2 = regreso).
//   demo:       archivo de ejemplo para probar en tu computadora sin servidor.
//   minutos:    solo para el modo sin servidor (ver "Agregar viaje").
const SENTIDOS = {
  ida: {
    sentido_id: 1,
    demo: "demo/checadas_demo.json",
    minutos: {
      C: { manana: [6, 13, 20, 22, 25, 32, 38, 40], tarde: [8, 15, 23, 26, 30, 36, 42, 44] },
    },
  },
  regreso: {
    sentido_id: 2,
    demo: "demo/checadas_regreso_demo.json",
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
//   "informe"  = informe de turno de la monitorista (está en informe.js).
// La monitorista empieza en Checadas; el jefe y el admin, en Tiempos.
let modo = PUEDE_CAPTURAR ? "checadas" : "tiempos";

// Los datos de cada tabla, guardados para redibujar sin volver a pedirlos.
// Queda así: { ida: {…datos…}, regreso: {…datos…} }
const datosPorSentido = {};

// Colores que puede traer una celda (los mismos que usa el Excel de Damaris).
const COLORES_VALIDOS = ["amarillo", "verde", "gris"];

// ---------- 1) Cargar ----------

// Pide los datos de UN sentido y dibuja su tabla.
// Con servidor: GET /api/checadas?jornada_id=…&sentido_id=…   Sin servidor: el archivo de ejemplo.
function urlDatos(clave) {
  if (SIN_SERVIDOR) return SENTIDOS[clave].demo;
  return "/api/checadas?jornada_id=" + jornadaActual.id + "&sentido_id=" + SENTIDOS[clave].sentido_id;
}

async function cargarSentido(clave) {
  const respuesta = await pedirConSesion(urlDatos(clave));
  if (!respuesta.ok) {
    throw new Error("el servidor respondió " + respuesta.status + " (" + clave + ")");
  }
  datosPorSentido[clave] = await respuesta.json();
  dibujarTabla(clave);
}

// ---------- Pronóstico de la IA (Jesús) ----------
// GET /api/pronostico?jornada_id=… → {error_promedio_min, pronosticos: [{checada_id, delta_pronosticado,
// hora_pronosticada, basado_en, …}]}. Solo trae los puntos que les faltan a las unidades en camino.
// Es un APOYO: si el servidor no lo tiene o falla, la tabla se ve igual que siempre.
let pronosticos = {};          // {checada_id: pronóstico}
let errorPromedioIA = null;    // minutos

async function cargarPronostico() {
  pronosticos = {};
  if (SIN_SERVIDOR || !jornadaActual) return;
  try {
    const respuesta = await pedirConSesion("/api/pronostico?jornada_id=" + jornadaActual.id);
    if (!respuesta.ok) return; // sin modelo o sin la dirección: no pasa nada
    const resultado = await respuesta.json();
    errorPromedioIA = resultado.error_promedio_min;
    for (const p of resultado.pronosticos) pronosticos[p.checada_id] = p;
  } catch {
    // sin pronóstico, la tabla sigue funcionando
  }
}

// "Pronóstico IA: llegaría a las 14:52 (+6) · según su última checada · error promedio ±2.8 min"
function textoPronostico(p) {
  const base = (p.basado_en === "ultima_checada") ? "según su última checada" : "todavía sin checadas";
  const error = (errorPromedioIA !== null && errorPromedioIA !== undefined)
    ? " · error promedio ±" + Number(errorPromedioIA).toFixed(1) + " min" : "";
  return "Pronóstico IA: llegaría a las " + p.hora_pronosticada + " (" +
    textoDiferencia(p.delta_pronosticado) + ") · " + base + error;
}

// Pide los dos sentidos al mismo tiempo.
async function cargarTodo() {
  const estado = document.getElementById("estado");
  try {
    await Promise.all(Object.keys(SENTIDOS).map(cargarSentido));
    await cargarPronostico();
    for (const clave of Object.keys(datosPorSentido)) dibujarTabla(clave); // ya con el pronóstico
    actualizarLeyendaIA();
    const ahora = new Date().toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: false });
    estado.textContent = textoDelDia() + " · Actualizado " + ahora;
  } catch (error) {
    estado.textContent = "No se pudieron cargar los datos: " + error.message;
  }
}

// ---------- Ayudantes ----------

// Saca el mensaje de error que manda el servidor ({"detail": "..."}), o uno genérico.
async function leerError(respuesta) {
  try {
    const cuerpo = await respuesta.json();
    if (typeof cuerpo.detail === "string") return cuerpo.detail;
  } catch {
    // la respuesta no traía JSON
  }
  return "error " + respuesta.status;
}

// Aviso rojo arriba de las tablas, que se borra solo a los 8 segundos.
let temporizadorAviso = null;
function avisar(texto) {
  const aviso = document.getElementById("aviso-error");
  aviso.textContent = texto;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => { aviso.textContent = ""; }, 8000);
}

// Busca una checada por su número en las dos tablas.
function buscarChecada(checadaId) {
  for (const datos of Object.values(datosPorSentido)) {
    for (const fila of datos.filas) {
      for (const checada of Object.values(fila.checadas)) {
        if (checada && checada.checada_id === checadaId) return checada;
      }
    }
  }
  return null;
}

// Copia lo que regresó el servidor (hora, diferencia, color…) a nuestra copia de los datos.
function aplicarCeldas(celdas) {
  for (const celda of celdas) {
    const checada = buscarChecada(celda.checada_id);
    if (checada) Object.assign(checada, celda);
  }
}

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

// Con servidor: PATCH /api/checadas/{id} {hora_real}. El servidor calcula la diferencia y el
// amarillo, y regresa {cambiadas: [...]}: esta celda y las vecinas cuyo amarillo cambió.
// Sin servidor: se calcula aquí mismo. Lanza un error con mensaje si el servidor no acepta.
async function guardarHora(checada, hora) {
  if (!SIN_SERVIDOR) {
    const respuesta = await pedirConSesion("/api/checadas/" + checada.checada_id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hora_real: hora }),
    });
    if (!respuesta.ok) throw new Error(await leerError(respuesta));
    const resultado = await respuesta.json();
    aplicarCeldas(resultado.cambiadas);
    return;
  }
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
async function capturarHora(entrada, checada, celda) {
  const hora = convertirHora(entrada.value);
  if (hora === null) {
    celda.classList.add("error");
    celda.title = "Escribe la hora así: 1506 o 15:06";
    return; // no se guarda nada
  }
  celda.classList.remove("error");
  entrada.value = hora;
  celda.classList.add("guardando"); // se ve tenue mientras el servidor contesta
  try {
    await guardarHora(checada, hora === "" ? null : hora);
    celda.title = textoDetalle(checada);
  } catch (error) {
    celda.classList.add("error");
    celda.title = "No se guardó: " + error.message;
    avisar("No se guardó la hora en " + (checada.punto ?? "esa celda") + ": " + error.message);
  } finally {
    celda.classList.remove("guardando");
  }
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
  // Al redibujar (cada 30 s) la tabla se vacía un instante: guardamos dónde iba el deslizado
  const caja = tabla.parentElement;
  const deslizado = { arriba: caja.scrollTop, lado: caja.scrollLeft };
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

    // ECO, ORIGEN y SALIDA. En Checadas, la monitorista les da clic para corregir o borrar el viaje.
    for (const texto of [fila.eco, fila.origen, fila.salida]) {
      const td = tr.insertCell();
      td.textContent = texto;
      if (modo === "checadas" && PUEDE_CAPTURAR) {
        td.classList.add("editable-viaje");
        td.title = "Clic para corregir o borrar este viaje";
        td.addEventListener("click", () => abrirCorregirViaje(clave, fila));
      }
    }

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
  ajustarAltoTablas();
  caja.scrollTop = deslizado.arriba;   // y lo regresamos a donde estaba
  caja.scrollLeft = deslizado.lado;
}

// Cada tabla se desliza dentro de su caja, que ocupa lo que queda de pantalla hacia abajo.
// Así los títulos de las columnas nunca se pierden. Si las tablas están una debajo de otra
// (celular o letra grande), las dos usan el mismo alto que la primera.
function ajustarAltoTablas() {
  const cajas = [...document.querySelectorAll(".caja-tabla")];
  const primera = cajas.find((caja) => caja.offsetParent !== null);   // la que se ve
  if (!primera) return;
  const zoom = parseFloat(getComputedStyle(document.querySelector("main")).zoom) || 1;
  const arriba = primera.getBoundingClientRect().top + window.scrollY;
  const alto = Math.max(260, window.innerHeight - arriba - 28);
  for (const caja of cajas) caja.style.maxHeight = (alto / zoom) + "px";   // el zoom lo vuelve a multiplicar
}
window.addEventListener("resize", ajustarAltoTablas);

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

  // Todavía no pasa, pero la IA ya tiene pronóstico: "≈+6" en gris y cursiva.
  const pronostico = pronosticos[checada.checada_id];
  if (!checada.hora_real && pronostico) {
    celdaMin.textContent = "≈" + textoDiferencia(pronostico.delta_pronosticado);
    celdaMin.classList.add("pronostico");
  }
  if (checada.delta_min > 0) celdaMin.classList.add("tarde");
  if (checada.delta_min < 0) celdaMin.classList.add("adelantado");
  if (COLORES_VALIDOS.includes(checada.color)) celdaMin.classList.add(checada.color);
  if (checada.solicitud_pendiente) celdaMin.classList.add("pendiente");
  celdaProg.title = textoDetalle(checada);
  celdaMin.title = (!checada.hora_real && pronostico) ? textoPronostico(pronostico) : textoDetalle(checada);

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
    cambiarAmarillo(checada)
      .then(() => dibujarTabla(clave))
      .catch((error) => avisar("No se cambió el amarillo: " + error.message));
  } else {
    pedirMotivo(boton.dataset.accion, clave, fila, punto, checada);
  }
});

// Con servidor: PATCH /api/checadas/{id}/color
//   {color_manual: "amarillo"} para poner, {color_manual: "sin_color"} para quitar.
async function cambiarAmarillo(checada) {
  const nuevo = (checada.color === "amarillo") ? "sin_color" : "amarillo";
  if (SIN_SERVIDOR) {
    checada.color = (nuevo === "amarillo") ? "amarillo" : null;
    return;
  }
  const respuesta = await pedirConSesion("/api/checadas/" + checada.checada_id + "/color", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ color_manual: nuevo }),
  });
  if (!respuesta.ok) throw new Error(await leerError(respuesta));
  aplicarCeldas([await respuesta.json()]);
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
  dialogo.onclose = async () => {
    if (dialogo.returnValue !== "enviar") return; // canceló
    try {
      await enviarSolicitud(tipo, fila, checada, motivo.value.trim());
      dibujarTabla(clave);
    } catch (error) {
      avisar("No se envió la solicitud: " + error.message);
    }
  };
  dialogo.showModal();
}

// Con servidor: POST /api/solicitudes {tipo: "verde", checada_id, motivo} o {tipo: "gris", viaje_id, motivo}
// En pantalla queda "pendiente" (borde punteado) hasta que el jefe decida.
async function enviarSolicitud(tipo, fila, checada, motivo) {
  let solicitud = { solicitud_id: Date.now(), tipo: tipo, motivo: motivo };
  if (!SIN_SERVIDOR) {
    const cuerpo = (tipo === "verde")
      ? { tipo, checada_id: checada.checada_id, motivo }
      : { tipo, viaje_id: fila.viaje_id, motivo };
    const respuesta = await pedirConSesion("/api/solicitudes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
    });
    if (!respuesta.ok) throw new Error(await leerError(respuesta));
    const creada = await respuesta.json();
    solicitud = { solicitud_id: creada.solicitud_id, tipo: creada.tipo, motivo: creada.motivo };
  }
  if (tipo === "verde") {
    checada.solicitud_pendiente = solicitud;
  } else {
    fila.solicitud_pendiente = solicitud;
  }
}

// ---------- 4) Agregar viaje ----------

// SOLO SIN SERVIDOR (tu computadora con Live Server).
// Arma una fila nueva con la misma forma que manda el servidor, con los minutos
// de SENTIDOS[clave].minutos. Los orígenes que no están ahí quedan sin hora programada.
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
// FIN DE LO DEL MODO SIN SERVIDOR

// Cuando Damaris da "Agregar viaje" (o Enter dentro del formulario) en una tabla.
async function agregarViaje(evento, clave) {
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

  // Con servidor: POST /api/viajes, que responde la fila con sus horas programadas ya calculadas.
  let fila;
  if (SIN_SERVIDOR) {
    fila = crearFilaTemporal(clave, eco, origen, salida);
  } else {
    const boton = formulario.querySelector("button");
    boton.disabled = true; // evita agregar el mismo viaje dos veces
    try {
      const respuesta = await pedirConSesion("/api/viajes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jornada_id: jornadaActual.id,
          sentido_id: SENTIDOS[clave].sentido_id,
          eco: eco,
          origen: origen,
          salida: salida,
        }),
      });
      if (!respuesta.ok) {
        mensaje.textContent = "No se agregó: " + (await leerError(respuesta));
        return;
      }
      fila = await respuesta.json();
    } finally {
      boton.disabled = false;
    }
  }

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

// La explicación del "≈" solo aparece en Tiempos y cuando hay pronósticos.
function actualizarLeyendaIA() {
  const leyenda = document.getElementById("leyenda-ia");
  const hay = Object.keys(pronosticos).length > 0;
  leyenda.hidden = !(hay && modo === "tiempos");
  if (hay) {
    leyenda.textContent = "≈ = pronóstico de la IA para las unidades en camino" +
      (errorPromedioIA ? " (se equivoca en promedio ±" + Number(errorPromedioIA).toFixed(1) + " min)" : "") +
      ". Deja el mouse encima para ver la hora estimada.";
  }
}

// Pestañas Checadas / Tiempos.
function cambiarPestana(nuevoModo) {
  modo = nuevoModo;
  for (const nombre of ["checadas", "tiempos", "ruta", "solicitudes", "informe"]) {
    const pestana = document.getElementById("pestana-" + nombre);
    pestana.classList.toggle("activa", nombre === modo);
    pestana.setAttribute("aria-selected", String(nombre === modo));
  }
  // Checadas: las dos tablas lado a lado. Tiempos: una arriba de otra (son más anchas).
  // Solicitudes: no hay tablas, solo la lista.
  document.getElementById("tablas").classList.toggle("apiladas", modo === "tiempos");
  document.getElementById("tablas").hidden = (modo === "ruta" || modo === "solicitudes" || modo === "informe");
  document.getElementById("panel-ruta").hidden = (modo !== "ruta");
  document.getElementById("panel-solicitudes").hidden = (modo !== "solicitudes");
  document.getElementById("panel-informe").hidden = (modo !== "informe");
  // Formularios solo en Checadas; la ayuda del clic derecho solo en Tiempos.
  for (const clave of Object.keys(SENTIDOS)) {
    document.getElementById("form-" + clave).hidden = !(PUEDE_CAPTURAR && modo === "checadas");
  }
  document.getElementById("ayuda-menu").hidden = !(PUEDE_CAPTURAR && modo === "tiempos");
  cerrarMenu();
  for (const clave of Object.keys(datosPorSentido)) dibujarTabla(clave);
  if (modo === "ruta" && jornadaActual) cargarRuta();
  if (modo === "solicitudes") dibujarSolicitudes();
  if (modo === "informe" && jornadaActual) cargarInforme();
  actualizarLeyendaIA();
}
document.getElementById("pestana-checadas").addEventListener("click", () => cambiarPestana("checadas"));
document.getElementById("pestana-tiempos").addEventListener("click", () => cambiarPestana("tiempos"));
document.getElementById("pestana-ruta").addEventListener("click", () => cambiarPestana("ruta"));
document.getElementById("pestana-solicitudes").addEventListener("click", () => cambiarPestana("solicitudes"));
document.getElementById("pestana-informe").addEventListener("click", () => cambiarPestana("informe"));
// El informe es de quien captura: el jefe y el admin no ven esta pestaña.
document.getElementById("pestana-informe").hidden = !PUEDE_CAPTURAR;

// ---------- 5b) Actualización automática ----------
// Cada 30 segundos se vuelven a pedir las tablas, para ver lo que capturan otros
// (sobre todo el jefe). No se hace mientras la monitorista está capturando en Checadas,
// ni con el menú o la ventanita abiertos, para no moverle nada mientras trabaja.
const CADA_CUANTO_MS = 30000;
setInterval(async () => {
  if (SIN_SERVIDOR || !jornadaActual) return;
  if (modo === "checadas" && PUEDE_CAPTURAR) return;
  if (modo === "informe") return; // el informe se actualiza con su botón
  if (modo === "ruta") return;    // la ruta tiene su propio reloj de 60 s (en ruta.js)  
  if (!document.getElementById("menu-celda").hidden) return;
  if (document.getElementById("dialogo-motivo").open) return;
  await cargarTodo();
  if (modo === "solicitudes") dibujarSolicitudes();
}, CADA_CUANTO_MS);

// ---------- Corregir o borrar un viaje ----------
//   PATCH  /api/viajes/{id} {eco, origen, salida} → el servidor recalcula horas programadas, minutos y amarillos
//   DELETE /api/viajes/{id} → solo si el viaje no tiene horas capturadas (si tiene: 409 con el motivo)
let viajeEnEdicion = null;      // {clave, fila}
let confirmarBorrado = false;   // borrar pide dos clics

function abrirCorregirViaje(clave, fila) {
  if (SIN_SERVIDOR) {
    avisar("Para corregir viajes hace falta el servidor.");
    return;
  }
  viajeEnEdicion = { clave, fila };
  confirmarBorrado = false;
  const formulario = document.getElementById("form-corregir");
  // Los mismos orígenes que el formulario de "Agregar viaje" de ese sentido
  formulario.origen.innerHTML = document.querySelector("#form-" + clave + " select[name=origen]").innerHTML;
  formulario.eco.value = fila.eco;
  formulario.origen.value = fila.origen;
  formulario.salida.value = fila.salida;
  document.getElementById("viaje-detalle").textContent = datosPorSentido[clave].sentido +
    ". Si cambias el origen o la salida, el sistema vuelve a calcular las horas programadas y los minutos de más.";
  document.getElementById("viaje-mensaje").textContent = "";
  document.getElementById("boton-borrar-viaje").textContent = "Borrar viaje";
  document.getElementById("dialogo-viaje").showModal();
}

async function corregirViaje(evento) {
  evento.preventDefault(); // nosotros decidimos cuándo se cierra
  const accion = evento.submitter ? evento.submitter.value : "guardar";
  const dialogo = document.getElementById("dialogo-viaje");
  const mensaje = document.getElementById("viaje-mensaje");
  if (accion === "cancelar") {
    dialogo.close();
    return;
  }
  const { clave, fila } = viajeEnEdicion;
  let respuesta;
  if (accion === "borrar") {
    if (!confirmarBorrado) {
      confirmarBorrado = true;
      evento.submitter.textContent = "¿Seguro? Clic otra vez";
      return;
    }
    respuesta = await pedirConSesion("/api/viajes/" + fila.viaje_id, { method: "DELETE" });
  } else {
    const formulario = evento.target;
    const eco = formulario.eco.value.trim();
    const salida = convertirHora(formulario.salida.value);
    if (!eco) {
      mensaje.textContent = "Falta el eco.";
      return;
    }
    if (!salida) {
      mensaje.textContent = "Escribe la salida así: 1432 o 14:32.";
      return;
    }
    respuesta = await pedirConSesion("/api/viajes/" + fila.viaje_id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ eco, origen: formulario.origen.value, salida }),
    });
  }
  if (!respuesta.ok) {
    mensaje.textContent = await leerError(respuesta); // ej. "El viaje ya tiene horas capturadas; bórralas primero"
    return;
  }
  dialogo.close();
  document.getElementById("mensaje-" + clave).textContent =
    accion === "borrar" ? "Viaje de eco " + fila.eco + " borrado." : "Viaje corregido.";
  await cargarSentido(clave);
}

document.getElementById("form-corregir").addEventListener("submit", corregirViaje);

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