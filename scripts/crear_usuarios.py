"""Crea (o actualiza) los usuarios de prueba para la demo. No guarda contraseñas en el repo.

Uso (desde la raíz del repo): python -m scripts.crear_usuarios
Pide UNA contraseña y se la pone a todos los usuarios de prueba (guardada con bcrypt).
Si el usuario ya existe, le actualiza el rol y la contraseña.
"""
from getpass import getpass

from sqlalchemy import text

from backend.app.seguridad import hash_password

# Nombres de prueba (sin datos personales). Las de cámaras también usan el rol monitorista.
USUARIOS = [
    ("damaris", "monitorista"),
    ("monitorista2", "monitorista"),
    ("camaras", "monitorista"),
    ("jefe", "jefe_servicio"),
    ("jefe2", "jefe_servicio"),
    ("jefe3", "jefe_servicio"),
    ("admin", "admin"),
]


def guardar_usuarios(con, password: str, usuarios=USUARIOS) -> int:
    for nombre, rol in usuarios:
        con.execute(
            text(
                "INSERT INTO usuario (nombre, rol, hash_password) VALUES (:n, :r, :h) "
                "ON CONFLICT (nombre) DO UPDATE SET rol = excluded.rol, hash_password = excluded.hash_password"
            ),
            {"n": nombre, "r": rol, "h": hash_password(password)},
        )
    return len(usuarios)


def main():
    from backend.app.db import obtener_motor

    password = getpass("Contraseña para los usuarios de prueba (no se ve al escribir): ")
    if len(password) < 8 or getpass("Escríbela otra vez: ") != password:
        print("Cancelado: la contraseña debe tener al menos 8 caracteres y coincidir las dos veces.")
        return
    with obtener_motor().begin() as con:
        total = guardar_usuarios(con, password)
        filas = con.execute(text("SELECT id, nombre, rol FROM usuario ORDER BY id")).all()
    print(f"Listo: {total} usuarios de prueba.")
    for f in filas:
        print(f"  {f.id}  {f.nombre:<13} {f.rol}")


if __name__ == "__main__":
    main()