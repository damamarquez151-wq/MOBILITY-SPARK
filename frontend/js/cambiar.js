// =====================================================================
//  Cambiar contraseña (US35)
//    POST /api/auth/cambiar-password {actual, nueva} → 200 {ok: true}
//    actual incorrecta → 400 (no 401, para que no se cierre la sesión) · nueva no válida → 422
//  Si entró con contraseña temporal (debe_cambiar), no puede irse de aquí sin cambiarla.
// =====================================================================

const sesion = exigirSesion();

// Con contraseña temporal: se avisa, se esconde "Volver" y solo se puede salir.
if (sesion && sesion.debe_cambiar) {
  document.getElementById("aviso-temporal").hidden = false;
  document.getElementById("enlace-volver").hidden = true;
  document.getElementById("boton-salir").hidden = false;
}
document.getElementById("boton-salir").addEventListener("click", cerrarSesion);

// Revisa antes de mandar: así la persona ve el problema sin esperar al servidor.
function revisarContrasenas(actual, nueva, repetir) {
  if (nueva.length < 8) return "La contraseña nueva debe tener al menos 8 caracteres.";
  if (nueva !== repetir) return "Las dos contraseñas nuevas no son iguales.";
  if (nueva === actual) return "La contraseña nueva debe ser distinta de la actual.";
  return "";
}

document.getElementById("form-cambiar").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const mensaje = document.getElementById("mensaje-cambiar");
  const boton = formulario.querySelector("button");
  const actual = formulario.actual.value;
  const nueva = formulario.nueva.value;

  mensaje.className = "mensaje-error";
  mensaje.textContent = revisarContrasenas(actual, nueva, formulario.repetir.value);
  if (mensaje.textContent) return;

  boton.disabled = true;
  boton.textContent = "Guardando…";
  try {
    const respuesta = await pedirConSesion("/api/auth/cambiar-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ actual, nueva }),
    });
    if (respuesta.status === 400) throw new Error("La contraseña actual no es correcta.");
    if (!respuesta.ok) throw new Error(await detalleDeError(respuesta));

    actualizarSesion({ debe_cambiar: false });
    formulario.reset();
    mensaje.className = "mensaje-ok";
    mensaje.textContent = "¡Listo! Tu contraseña se cambió.";
    setTimeout(() => { location.href = "index.html"; }, 1200);
  } catch (error) {
    mensaje.textContent = error.message;
  } finally {
    boton.disabled = false;
    boton.textContent = "Guardar contraseña";
  }
});
