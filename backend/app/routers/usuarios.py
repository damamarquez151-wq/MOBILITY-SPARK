"""Administración de usuarios (solo admin) · Carlos, US34–US37.

GET   /api/usuarios                       → [{id, nombre, rol, activo, debe_cambiar}] por rol y nombre
POST  /api/usuarios {nombre, rol}         → 201 con password_temporal (se muestra UNA sola vez)
POST  /api/usuarios/{id}/restablecer      → nueva password_temporal y debe_cambiar = true
PATCH /api/usuarios/{id} {activo}         → activa o desactiva (nunca se borra: las capturas guardan quién las hizo)

Nunca se regresa hash_password. La contraseña temporal no se guarda en claro ni se escribe en logs.
"""
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text

from ..seguridad import generar_password_temporal, hash_password, motor_bd, requiere_rol

router = APIRouter(tags=["usuarios"])

# 3 a 30 caracteres: letras minúsculas, números, punto o guion bajo (ej. "lupita.m", "jefe_4").
NOMBRE_VALIDO = re.compile(r"[a-z0-9._]{3,30}")
COLUMNAS = "id, nombre, rol, activo, debe_cambiar"  # sin hash_password, a propósito


class NuevoUsuario(BaseModel):
    nombre: str
    rol: Literal["monitorista", "jefe_servicio", "admin"]  # otro rol → 422 automático


class CambioUsuario(BaseModel):
    activo: bool


def _json(fila) -> dict:
    # bool(): SQLite (pruebas) regresa 1/0 y PostgreSQL True/False.
    return {
        "id": fila.id,
        "nombre": fila.nombre,
        "rol": fila.rol,
        "activo": bool(fila.activo),
        "debe_cambiar": bool(fila.debe_cambiar),
    }


def _buscar(con, usuario_id: int):
    fila = con.execute(text(f"SELECT {COLUMNAS} FROM usuario WHERE id = :id"), {"id": usuario_id}).first()
    if fila is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese usuario")
    return fila


@router.get("/api/usuarios")
def lista_de_usuarios(_admin: dict = Depends(requiere_rol("admin")), motor=Depends(motor_bd)):
    with motor.connect() as con:
        filas = con.execute(text(f"SELECT {COLUMNAS} FROM usuario ORDER BY rol, nombre"))
        return [_json(f) for f in filas]


@router.post("/api/usuarios", status_code=status.HTTP_201_CREATED)
def crear_usuario(datos: NuevoUsuario, _admin: dict = Depends(requiere_rol("admin")), motor=Depends(motor_bd)):
    nombre = datos.nombre.strip().lower()
    if not NOMBRE_VALIDO.fullmatch(nombre):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "El nombre debe tener de 3 a 30 caracteres: letras minúsculas, números, punto o guion bajo",
        )
    temporal = generar_password_temporal()
    with motor.begin() as con:
        if con.execute(text("SELECT 1 FROM usuario WHERE lower(nombre) = :n"), {"n": nombre}).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un usuario con ese nombre")
        con.execute(
            text(
                "INSERT INTO usuario (nombre, rol, hash_password, activo, debe_cambiar) "
                "VALUES (:n, :r, :h, :activo, :cambiar)"
            ),
            {"n": nombre, "r": datos.rol, "h": hash_password(temporal), "activo": True, "cambiar": True},
        )
        fila = con.execute(text(f"SELECT {COLUMNAS} FROM usuario WHERE nombre = :n"), {"n": nombre}).one()
    return {**_json(fila), "password_temporal": temporal}


@router.post("/api/usuarios/{usuario_id}/restablecer")
def restablecer_password(usuario_id: int, _admin: dict = Depends(requiere_rol("admin")), motor=Depends(motor_bd)):
    temporal = generar_password_temporal()
    with motor.begin() as con:
        fila = _buscar(con, usuario_id)
        con.execute(
            text("UPDATE usuario SET hash_password = :h, debe_cambiar = :cambiar WHERE id = :id"),
            {"h": hash_password(temporal), "cambiar": True, "id": usuario_id},
        )
    return {"id": fila.id, "nombre": fila.nombre, "password_temporal": temporal}


@router.patch("/api/usuarios/{usuario_id}")
def activar_o_desactivar(
    usuario_id: int,
    datos: CambioUsuario,
    admin: dict = Depends(requiere_rol("admin")),
    motor=Depends(motor_bd),
):
    with motor.begin() as con:
        _buscar(con, usuario_id)
        if not datos.activo and usuario_id == admin["id"]:
            raise HTTPException(status.HTTP_409_CONFLICT, "No puedes desactivar tu propia cuenta")
        con.execute(text("UPDATE usuario SET activo = :a WHERE id = :id"), {"a": datos.activo, "id": usuario_id})
        return _json(_buscar(con, usuario_id))