// =====================================================================
//  Pantalla de inicio de sesión
// =====================================================================

// ---------- TEMPORAL: mientras Carlos no tenga POST /api/auth/login ----------
// Usuarios de prueba SOLO para probar en tu computadora.
// Solo se activa en tu computadora (Live Server). En Render o Codespaces
// se usa el login real de Carlos, aunque nadie se acuerde de cambiar nada.
const MODO_PRUEBA = ["127.0.0.1", "localhost"].includes(location.hostname);
const USUARIOS_PRUEBA = {
  damaris: { rol: "monitorista", nombre: "Damaris" },
  jefe: { rol: "jefe_servicio", nombre: "Jefe de prueba" },
  admin: { rol: "admin", nombre: "Admin de prueba" },
};
const CONTRASENA_PRUEBA = "prueba123";
// ---------- FIN DE LO TEMPORAL ----------

// Pide entrar. Devuelve {token, rol, nombre} o lanza un error con un mensaje claro.
async function iniciarSesion(nombre, password) {
  if (MODO_PRUEBA) {
    const usuario = USUARIOS_PRUEBA[nombre.toLowerCase()];
    if (!usuario || password !== CONTRASENA_PRUEBA) {
      throw new Error("Usuario o contraseña incorrectos.");
    }
    return { token: "token-de-prueba", rol: usuario.rol, nombre: usuario.nombre, debe_cambiar: false };
  }

  // Lo real (contrato): POST /api/auth/login {nombre, password} → {token, rol, nombre, debe_cambiar}
  const respuesta = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nombre, password }),
  });
  if (respuesta.status === 401) {
    throw new Error("Usuario o contraseña incorrectos.");
  }
  if (respuesta.status === 403) {
    throw new Error(await detalleDeError(respuesta));   // cuenta desactivada
  }
  if (!respuesta.ok) {
    throw new Error("No se pudo entrar (error " + respuesta.status + "). Intenta de nuevo.");
  }
  return await respuesta.json();
}

// Si ya había entrado en esta pestaña, directo a la tabla.
if (obtenerSesion()) {
  location.href = "index.html";
}

// Cuando da "Entrar" (o Enter).
document.getElementById("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const mensaje = document.getElementById("mensaje-login");
  const boton = formulario.querySelector("button");

  mensaje.textContent = "";
  boton.disabled = true;          // evita dos clics seguidos
  boton.textContent = "Entrando…";
  try {
    const sesion = await iniciarSesion(formulario.nombre.value.trim(), formulario.password.value);
    guardarSesion(sesion);
    // Con contraseña temporal, primero a cambiarla.
    location.href = sesion.debe_cambiar ? "cambiar.html" : "index.html";
  } catch (error) {
    mensaje.textContent = error.message;
    formulario.password.value = "";
    formulario.password.focus();
  } finally {
    boton.disabled = false;
    boton.textContent = "Entrar";
  }
});