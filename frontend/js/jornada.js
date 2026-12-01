// =====================================================================
//  El día de operación ("jornada")
//  Antes de ver o capturar, tiene que existir el día de hoy.
//    GET  /api/jornadas/hoy     → 200 el día · 404 aún no se abre · 403 el jefe no está autorizado
//    GET  /api/usuarios/jefes   → los jefes para elegir
//    POST /api/jornadas {jefes} → abre el día (solo la monitorista)
//  Usa cosas de sesion.js (pedirConSesion) y de checadas.js (sesion),
//  que ya existen cuando estas funciones se ejecutan.
// =====================================================================

// En tu computadora (Live Server) no hay servidor: se usa un día de mentira.
const SIN_SERVIDOR = ["127.0.0.1", "localhost"].includes(location.hostname);

// El día con el que se trabaja: {id, fecha_operacion, estado, jefes: [{id, nombre}]}
let jornadaActual = null;

// Devuelve el día listo para trabajar, o null si no se puede (y explica por qué en pantalla).
async function prepararJornada() {
  if (SIN_SERVIDOR) {
    jornadaActual = { id: 1, fecha_operacion: "2026-11-27", estado: "abierta", jefes: [] };
    return jornadaActual;
  }

  const respuesta = await pedirConSesion("/api/jornadas/hoy");
  if (respuesta.ok) {
    jornadaActual = await respuesta.json();
    return jornadaActual;
  }
  if (respuesta.status === 404) {
    // 404 puede ser "todavía no se abre" o "ya se cerró": el servidor lo dice en "detail".
    const motivo = await leerError(respuesta);
    if (motivo.toLowerCase().includes("cerr")) {
      if (sesion.rol === "admin") {
        mostrarReabrirDia();   // el admin lo puede reabrir desde aquí
        return null;
      }
      mostrarAvisoDia(motivo.replace(/\.?$/, ".") + " Si hace falta reabrirlo, pídeselo al administrador antes de las 4:00.");
      return null;
    }
    if (sesion.rol === "monitorista") {
      return await mostrarNuevoDia(); // espera a que Damaris abra el día
    }
    mostrarAvisoDia("Todavía no se abre el día de hoy. Cuando la monitorista lo abra, recarga la página.");
    return null;
  }
  if (respuesta.status === 403) {
    mostrarAvisoDia("No tienes acceso al día de hoy. Pide a la monitorista que te autorice.");
    return null;
  }
  mostrarAvisoDia("No se pudo consultar el día (error " + respuesta.status + "). Recarga la página.");
  return null;
}

// Pantalla "Abrir el día": casillas con los jefes y el botón.
// Regresa una promesa que se cumple cuando el día ya quedó abierto.
async function mostrarNuevoDia() {
  const panel = document.getElementById("panel-nuevo-dia");
  const lista = document.getElementById("lista-jefes");
  const mensaje = document.getElementById("mensaje-dia");
  const boton = document.getElementById("boton-abrir-dia");
  panel.hidden = false;

  const respuesta = await pedirConSesion("/api/usuarios/jefes");
  const jefes = respuesta.ok ? await respuesta.json() : [];
  if (!respuesta.ok) {
    mensaje.textContent = "No se pudo cargar la lista de jefes (error " + respuesta.status + "). Recarga la página.";
  } else if (jefes.length === 0) {
    mensaje.textContent = "No hay jefes de servicio registrados.";
  }
  for (const jefe of jefes) {
    const etiqueta = document.createElement("label");
    const casilla = document.createElement("input");
    casilla.type = "checkbox";
    casilla.value = jefe.id;
    etiqueta.append(casilla, " " + jefe.nombre);
    lista.appendChild(etiqueta);
  }

  return new Promise((cumplir) => {
    boton.addEventListener("click", async () => {
      const elegidos = [...lista.querySelectorAll("input:checked")].map((casilla) => Number(casilla.value));
      boton.disabled = true;
      boton.textContent = "Abriendo…";
      mensaje.textContent = "";
      try {
        const r = await pedirConSesion("/api/jornadas", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ jefes: elegidos }),
        });
        if (!r.ok) throw new Error("error " + r.status);
        jornadaActual = await r.json(); // 201 si lo creó, 200 si ya existía: las dos sirven
        panel.hidden = true;
        cumplir(jornadaActual);
      } catch (error) {
        mensaje.textContent = "No se pudo abrir el día (" + error.message + "). Intenta otra vez.";
        boton.disabled = false;
        boton.textContent = "Abrir el día";
      }
    });
  });
}

// Aviso para el jefe o el admin cuando no pueden entrar al día.
function mostrarAvisoDia(texto) {
  const aviso = document.getElementById("aviso-dia");
  aviso.textContent = texto;
  aviso.hidden = false;
}

// Admin con el día cerrado: botón para reabrirlo (solo antes de las 4:00 del día siguiente).
//   POST /api/jornadas/hoy/reabrir → 200 el día abierto · 409 si ya pasaron las 4:00
function mostrarReabrirDia() {
  mostrarAvisoDia("El día de hoy ya se cerró. Como administrador puedes reabrirlo (solo antes de las 4:00).");
  const aviso = document.getElementById("aviso-dia");
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "principal boton-reabrir";
  boton.textContent = "Reabrir el día";
  aviso.appendChild(boton);

  boton.addEventListener("click", async () => {
    boton.disabled = true;
    boton.textContent = "Reabriendo…";
    const respuesta = await pedirConSesion("/api/jornadas/hoy/reabrir", { method: "POST" });
    if (respuesta.ok) {
      location.reload();   // ya está abierto: se vuelve a cargar todo
      return;
    }
    aviso.textContent = "No se pudo reabrir: " + await leerError(respuesta);
  });
}

// "Día 2026-11-29 · Lo ven: jefe, jefe2"
function textoDelDia() {
  if (!jornadaActual) return "";
  const nombres = (jornadaActual.jefes || []).map((jefe) => jefe.nombre);
  return "Día " + jornadaActual.fecha_operacion + (nombres.length ? " · Lo ven: " + nombres.join(", ") : "");
}
