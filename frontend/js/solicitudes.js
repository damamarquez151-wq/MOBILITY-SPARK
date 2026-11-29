// =====================================================================
//  Pantalla de Solicitudes (verde y gris)
//  La monitorista ve en qué van sus solicitudes; el jefe de servicio
//  las aprueba o las rechaza.
//  Usa cosas de checadas.js (sesion, datosPorSentido, dibujarTabla…),
//  que ya existen cuando estas funciones se ejecutan.
// =====================================================================

// Solo el jefe de servicio aprueba (contrato: PATCH /api/solicitudes solo jefe_servicio).
function puedeAprobar() {
  return sesion !== null && sesion.rol === "jefe_servicio";
}

// Arma la lista con lo que está pendiente en las tablas. Sirve igual con servidor y sin él:
// GET /api/checadas ya trae "solicitud_pendiente" en cada celda y en cada viaje.
function listarSolicitudes() {
  const lista = [];
  for (const [clave, datos] of Object.entries(datosPorSentido)) {
    for (const fila of datos.filas) {
      // Gris: es de todo el viaje
      if (fila.solicitud_pendiente) {
        lista.push({ clave, datos, fila, punto: null, checada: null, solicitud: fila.solicitud_pendiente });
      }
      // Verde: es de una celda
      for (const punto of datos.puntos) {
        const checada = fila.checadas[punto];
        if (checada && checada.solicitud_pendiente) {
          lista.push({ clave, datos, fila, punto, checada, solicitud: checada.solicitud_pendiente });
        }
      }
    }
  }
  return lista;
}

// El numerito naranja junto a "Solicitudes".
function actualizarContadorSolicitudes() {
  const total = listarSolicitudes().length;
  const contador = document.getElementById("contador-solicitudes");
  contador.textContent = total;
  contador.hidden = (total === 0);
}

// Dibuja una tarjeta por solicitud.
function dibujarSolicitudes() {
  const panel = document.getElementById("lista-solicitudes");
  panel.innerHTML = "";
  const lista = listarSolicitudes();
  if (lista.length === 0) {
    const vacio = document.createElement("p");
    vacio.className = "vacio";
    vacio.textContent = "No hay solicitudes pendientes.";
    panel.appendChild(vacio);
    return;
  }
  for (const item of lista) {
    panel.appendChild(crearTarjetaSolicitud(item));
  }
}

function crearTarjetaSolicitud(item) {
  const { datos, fila, punto, checada, solicitud } = item;
  const tarjeta = document.createElement("article");
  tarjeta.className = "solicitud";

  // Etiqueta de color: "Verde · tráfico" o "Gris · todo el viaje"
  const etiqueta = document.createElement("span");
  etiqueta.className = "etiqueta " + solicitud.tipo;
  etiqueta.textContent = (solicitud.tipo === "verde") ? "Verde · tráfico" : "Gris · todo el viaje";

  // Qué unidad, en qué sentido y en qué punto
  const titulo = document.createElement("h3");
  titulo.textContent = "Eco " + fila.eco + " · " + datos.sentido + (punto ? " · " + punto : "");

  // A qué hora debía pasar y a qué hora pasó
  const detalle = document.createElement("p");
  detalle.className = "detalle";
  detalle.textContent = checada
    ? "Salida " + fila.salida + " · " + textoDetalle(checada)
    : "Salida " + fila.salida + " · origen " + fila.origen;

  const motivo = document.createElement("p");
  motivo.className = "motivo";
  motivo.textContent = "Motivo: " + (solicitud.motivo || "(sin motivo)");

  tarjeta.append(etiqueta, titulo, detalle, motivo);

  if (puedeAprobar()) {
    const botones = document.createElement("div");
    botones.className = "botones";
    const rechazar = document.createElement("button");
    rechazar.type = "button";
    rechazar.textContent = "Rechazar";
    rechazar.addEventListener("click", () => resolverSolicitud(item, "rechazar"));
    const aprobar = document.createElement("button");
    aprobar.type = "button";
    aprobar.className = "principal";
    aprobar.textContent = "Aprobar";
    aprobar.addEventListener("click", () => resolverSolicitud(item, "aprobar"));
    botones.append(rechazar, aprobar);
    tarjeta.appendChild(botones);
  } else {
    const espera = document.createElement("p");
    espera.className = "espera";
    espera.textContent = "Esperando respuesta del jefe de servicio";
    tarjeta.appendChild(espera);
  }
  return tarjeta;
}

// Con servidor: PATCH /api/solicitudes/{id} {decision: "aprobar" | "rechazar"} y luego se
// vuelven a pedir las tablas, para ver el color tal como quedó en la base.
async function resolverSolicitud(item, decision) {
  const { clave, fila, checada, solicitud } = item;
  if (!SIN_SERVIDOR) {
    const respuesta = await pedirConSesion("/api/solicitudes/" + solicitud.solicitud_id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    if (!respuesta.ok) {
      avisar("No se pudo " + decision + ": " + (await leerError(respuesta)));
    }
    await cargarTodo(); // trae el color real (o quita la tarjeta si otro jefe ya la resolvió)
    dibujarSolicitudes();
    return;
  }
  if (solicitud.tipo === "verde") {
    checada.solicitud_pendiente = null;
    if (decision === "aprobar") checada.color = "verde";
  } else {
    fila.solicitud_pendiente = null;
    if (decision === "aprobar") fila.color_viaje = "gris";
  }
  dibujarTabla(clave);    // también actualiza el numerito
  dibujarSolicitudes();
}