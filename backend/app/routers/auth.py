"""Cuentas (CONTEXTO_IA, sección 6).

POST /api/auth/login {nombre, password}          → {token, rol, nombre, debe_cambiar}
POST /api/auth/cambiar-password {actual, nueva}  → {ok: true} y debe_cambiar = false
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text

from ..seguridad import crear_token, hash_password, motor_bd, usuario_actual, verificar_password

router = APIRouter(tags=["cuentas"])

MINIMO_PASSWORD = 8


class Credenciales(BaseModel):
    nombre: str
    password: str


class CambioPassword(BaseModel):
    actual: str
    nueva: str


@router.post("/api/auth/login")
def login(datos: Credenciales, motor=Depends(motor_bd)):
    with motor.connect() as con:
        fila = con.execute(
            text(
                "SELECT id, nombre, rol, hash_password, activo, debe_cambiar "
                "FROM usuario WHERE lower(nombre) = lower(:n)"
            ),
            {"n": datos.nombre.strip()},
        ).first()
    # Mismo mensaje si el usuario no existe o si la contraseña está mal: no damos pistas.
    if fila is None or not verificar_password(datos.password, fila.hash_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    # Solo DESPUÉS de comprobar la contraseña decimos que la cuenta está desactivada.
    if not fila.activo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta cuenta está desactivada. Habla con el administrador.")
    return {
        "token": crear_token(fila.id, fila.nombre, fila.rol),
        "rol": fila.rol,
        "nombre": fila.nombre,
        "debe_cambiar": bool(fila.debe_cambiar),
    }


@router.post("/api/auth/cambiar-password")
def cambiar_password(datos: CambioPassword, usuario: dict = Depends(usuario_actual), motor=Depends(motor_bd)):
    with motor.begin() as con:
        guardado = con.execute(
            text("SELECT hash_password FROM usuario WHERE id = :id"), {"id": usuario["id"]}
        ).scalar_one()
        # 400 y no 401: con cualquier 401 el frontend cierra la sesión.
        if not verificar_password(datos.actual, guardado):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña actual no es correcta")
        if len(datos.nueva) < MINIMO_PASSWORD:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, f"La contraseña nueva debe tener al menos {MINIMO_PASSWORD} caracteres"
            )
        if datos.nueva == datos.actual:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "La contraseña nueva debe ser distinta de la actual")
        con.execute(
            text("UPDATE usuario SET hash_password = :h, debe_cambiar = :cambiar WHERE id = :id"),
            {"h": hash_password(datos.nueva), "cambiar": False, "id": usuario["id"]},
        )
    return {"ok": True}