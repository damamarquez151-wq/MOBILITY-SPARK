// =====================================================================
//  Sesión: todo lo del inicio de sesión en un solo lugar.
//  Lo usan todas las pantallas (login, checadas y las que vengan).
// =====================================================================

// Nombre con el que se guarda la sesión en el navegador.
const CLAVE_SESION = "mobility_sesion";

// Cómo se muestra cada rol en pantalla.
const NOMBRES_ROL = {
  monitorista: "Monitorista",
  jefe_servicio: "Jefe de servicio",
  admin: "Administrador",
};

// Guarda {token, rol, nombre}. sessionStorage se borra al cerrar la pestaña:
// más seguro en la computadora compartida de monitoreo.
function guardarSesion(datos) {
  sessionStorage.setItem(CLAVE_SESION, JSON.stringify(datos));
}

// Devuelve la sesión guardada, o null si no hay.
function obtenerSesion() {
  try {
    return JSON.parse(sessionStorage.getItem(CLAVE_SESION));
  } catch {
    return null;
  }
}

// Borra la sesión y manda a la pantalla de login.
function cerrarSesion() {
  sessionStorage.removeItem(CLAVE_SESION);
  location.href = "login.html";
}

// Para pantallas privadas: si no hay sesión, manda al login.
function exigirSesion() {
  const sesion = obtenerSesion();
  if (!sesion || !sesion.token) {
    location.href = "login.html";
    return null;
  }
  // Entró con una contraseña temporal: primero tiene que cambiarla.
  if (sesion.debe_cambiar && !location.pathname.endsWith("cambiar.html")) {
    location.href = "cambiar.html";
    return null;
  }
  return sesion;
}

// Cambia solo algunos datos de la sesión guardada (por ejemplo debe_cambiar).
function actualizarSesion(cambios) {
  guardarSesion({ ...obtenerSesion(), ...cambios });
}

// Saca el mensaje que manda el servidor ({"detail": "..."}); si no hay, uno general.
async function detalleDeError(respuesta) {
  try {
    const datos = await respuesta.json();
    if (typeof datos.detail === "string") return datos.detail;
    if (Array.isArray(datos.detail) && datos.detail[0]?.msg) return datos.detail[0].msg;
  } catch {
    // la respuesta no era JSON
  }
  return "Algo salió mal (error " + respuesta.status + "). Intenta de nuevo.";
}

// Igual que fetch, pero agrega el pase (token) que pide el servidor:
//   Authorization: Bearer <token>
// Si el servidor responde 401 (la sesión venció), manda al login.
async function pedirConSesion(url, opciones = {}) {
  const sesion = obtenerSesion();
  const encabezados = { ...(opciones.headers || {}) };
  if (sesion && sesion.token) {
    encabezados["Authorization"] = "Bearer " + sesion.token;
  }
  const respuesta = await fetch(url, { ...opciones, headers: encabezados });
  if (respuesta.status === 401) {
    cerrarSesion();
    throw new Error("la sesión venció");
  }
  return respuesta;
}

// Enlace "Usuarios" del encabezado: solo lo ve el administrador.
document.addEventListener("DOMContentLoaded", () => {
  const enlace = document.getElementById("enlace-usuarios");
  const sesion = obtenerSesion();
  if (enlace && sesion && sesion.rol === "admin") enlace.hidden = false;
});
