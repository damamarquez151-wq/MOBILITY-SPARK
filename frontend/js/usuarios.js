// =====================================================================
//  Usuarios (solo admin): dar de alta, restablecer contraseña, desactivar / reactivar.
//    GET   /api/usuarios                       → [{id, nombre, rol, activo, debe_cambiar}]
//    POST  /api/usuarios {nombre, rol}         → 201 {..., password_temporal}   (409 si ya existe)
//    POST  /api/usuarios/{id}/restablecer      → {id, nombre, password_temporal}
//    PATCH /api/usuarios/{id} {activo}         → el usuario   (409 si es tu propia cuenta)
//  La contraseña temporal se muestra UNA sola vez y no se guarda en ningún lado del navegador.
// =====================================================================

const sesion = exigirSesion();
if (sesion && sesion.rol !== "admin") location.href = "index.html";   // solo el admin
if (sesion) {
  document.getElementById("nombre-usuario").textContent = sesion.nombre + " · " + NOMBRES_ROL[sesion.rol];
}
document.getElementById("boton-salir").addEventListener("click", cerrarSesion);

const NOMBRE_VALIDO = /^[a-z0-9._]{3,30}$/;

// ---------- Ventanas (dialog) ----------
// Pregunta y espera la respuesta: true si dijo "Sí".
function confirmar(titulo, detalle, textoBoton, peligro = false) {
  const dialogo = document.getElementById("dialogo-confirmar");
  document.getElementById("confirmar-titulo").textContent = titulo;
  document.getElementById("confirmar-detalle").textContent = detalle;
  const boton = document.getElementById("confirmar-boton");
  boton.textContent = textoBoton;
  boton.className = peligro ? "peligro" : "principal";
  dialogo.returnValue = "";
  dialogo.showModal();
  return new Promise((listo) => {
    dialogo.addEventListener("close", () => listo(dialogo.returnValue === "si"), { once: true });
  });
}

function mostrarContrasena(titulo, detalle, contrasena) {
  document.getElementById("contrasena-titulo").textContent = titulo;
  document.getElementById("contrasena-detalle").textContent = detalle;
  document.getElementById("contrasena-temporal").textContent = contrasena;
  document.getElementById("dialogo-contrasena").showModal();
}

// Al cerrarla, la contraseña se borra de la pantalla.
document.getElementById("dialogo-contrasena").addEventListener("close", () => {
  document.getElementById("contrasena-temporal").textContent = "";
});

document.getElementById("boton-copiar-contrasena").addEventListener("click", async (evento) => {
  const boton = evento.target;
  try {
    await navigator.clipboard.writeText(document.getElementById("contrasena-temporal").textContent);
    boton.textContent = "¡Copiada!";
  } catch {
    boton.textContent = "No se pudo copiar: anótala";
  }
  setTimeout(() => { boton.textContent = "Copiar"; }, 2000);
});

// ---------- Lista ----------
async function cargarUsuarios() {
  const mensaje = document.getElementById("mensaje-lista");
  try {
    const respuesta = await pedirConSesion("/api/usuarios");
    if (!respuesta.ok) throw new Error(await detalleDeError(respuesta));
    mensaje.textContent = "";
    dibujarUsuarios(await respuesta.json());
  } catch (error) {
    mensaje.textContent = "No se pudo cargar la lista: " + error.message;
  }
}

function crearBoton(texto, clase, alHacerClic) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "chico " + clase;
  boton.textContent = texto;
  boton.addEventListener("click", alHacerClic);
  return boton;
}

function dibujarUsuarios(usuarios) {
  const cuerpo = document.getElementById("lista-usuarios");
  cuerpo.innerHTML = "";
  for (const u of usuarios) {
    const fila = document.createElement("tr");
    if (!u.activo) fila.className = "cuenta-inactiva";
    const esYo = u.nombre === sesion.nombre;

    const nombre = document.createElement("td");
    nombre.className = "nombre-cuenta";
    nombre.textContent = u.nombre + (esYo ? " (tú)" : "");

    const rol = document.createElement("td");
    rol.textContent = NOMBRES_ROL[u.rol] || u.rol;

    const estado = document.createElement("td");
    const chip = document.createElement("span");
    chip.className = "chip-cuenta " + (u.activo ? "activa" : "inactiva");
    chip.textContent = u.activo ? "Activa" : "Desactivada";
    estado.appendChild(chip);
    if (u.activo && u.debe_cambiar) {
      const nota = document.createElement("span");
      nota.className = "nota-cuenta";
      nota.textContent = "Con contraseña temporal";
      estado.appendChild(nota);
    }

    const celdaAcciones = document.createElement("td");
    const acciones = document.createElement("div");      // los botones van en un div: el td sigue siendo celda
    acciones.className = "acciones-cuenta";
    celdaAcciones.appendChild(acciones);
    if (u.activo) acciones.appendChild(crearBoton("Restablecer contraseña", "", () => restablecer(u)));
    if (!esYo) {
      acciones.appendChild(u.activo
        ? crearBoton("Desactivar", "peligro", () => cambiarActivo(u, false))
        : crearBoton("Reactivar", "", () => cambiarActivo(u, true)));
    }

    fila.append(nombre, rol, estado, celdaAcciones);
    cuerpo.appendChild(fila);
  }
}

// ---------- Dar de alta (US34) ----------
document.getElementById("form-alta").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const formulario = evento.target;
  const mensaje = document.getElementById("mensaje-alta");
  const nombre = formulario.nombre.value.trim().toLowerCase();
  const rol = formulario.rol.value;

  if (!NOMBRE_VALIDO.test(nombre)) {
    mensaje.textContent = "El usuario solo puede tener minúsculas, números, punto o guion bajo (3 a 30), sin espacios ni acentos.";
    return;
  }
  mensaje.textContent = "";
  const boton = formulario.querySelector("button");
  boton.disabled = true;
  try {
    const respuesta = await pedirConSesion("/api/usuarios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nombre, rol }),
    });
    if (respuesta.status === 409) throw new Error("Ya existe una cuenta llamada \"" + nombre + "\".");
    if (!respuesta.ok) throw new Error(await detalleDeError(respuesta));
    const creado = await respuesta.json();
    formulario.reset();
    mostrarContrasena("Cuenta creada", "Usuario: " + creado.nombre + " · " + NOMBRES_ROL[creado.rol], creado.password_temporal);
    cargarUsuarios();
  } catch (error) {
    mensaje.textContent = error.message;
  } finally {
    boton.disabled = false;
  }
});

// ---------- Restablecer contraseña (US36) ----------
async function restablecer(usuario) {
  const si = await confirmar("¿Restablecer la contraseña de " + usuario.nombre + "?",
    "Su contraseña actual dejará de servir y se creará una temporal. Al entrar tendrá que cambiarla.",
    "Restablecer");
  if (!si) return;
  const mensaje = document.getElementById("mensaje-lista");
  try {
    const respuesta = await pedirConSesion("/api/usuarios/" + usuario.id + "/restablecer", { method: "POST" });
    if (!respuesta.ok) throw new Error(await detalleDeError(respuesta));
    const datos = await respuesta.json();
    mostrarContrasena("Contraseña restablecida", "Usuario: " + datos.nombre, datos.password_temporal);
    cargarUsuarios();
  } catch (error) {
    mensaje.textContent = error.message;
  }
}

// ---------- Desactivar / reactivar (US37) ----------
async function cambiarActivo(usuario, activo) {
  if (!activo) {
    const si = await confirmar("¿Desactivar a " + usuario.nombre + "?",
      "Ya no podrá entrar y, si tiene la sesión abierta, se le cierra. No se borra: sus capturas siguen " +
      "guardadas con su nombre y la puedes reactivar cuando quieras.", "Desactivar", true);
    if (!si) return;
  }
  const mensaje = document.getElementById("mensaje-lista");
  try {
    const respuesta = await pedirConSesion("/api/usuarios/" + usuario.id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ activo }),
    });
    if (!respuesta.ok) throw new Error(await detalleDeError(respuesta));
    mensaje.textContent = "";
    cargarUsuarios();
  } catch (error) {
    mensaje.textContent = error.message;
  }
}

if (sesion && sesion.rol === "admin") cargarUsuarios();
