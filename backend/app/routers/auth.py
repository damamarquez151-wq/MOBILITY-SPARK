"""Login (CONTEXTO_IA, sección 6): POST /api/auth/login {nombre, password} → {token, rol, nombre}."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text

from ..seguridad import crear_token, motor_bd, verificar_password

router = APIRouter(tags=["cuentas"])


class Credenciales(BaseModel):
    nombre: str
    password: str


@router.post("/api/auth/login")
def login(datos: Credenciales, motor=Depends(motor_bd)):
    with motor.connect() as con:
        fila = con.execute(
            text("SELECT id, nombre, rol, hash_password FROM usuario WHERE lower(nombre) = lower(:n)"),
            {"n": datos.nombre.strip()},
        ).first()
    # Mismo mensaje si el usuario no existe o si la contraseña está mal: no damos pistas.
    if fila is None or not verificar_password(datos.password, fila.hash_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    return {"token": crear_token(fila.id, fila.nombre, fila.rol), "rol": fila.rol, "nombre": fila.nombre}