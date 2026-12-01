"""Cuentas y permisos (CONTEXTO_IA, sección 6): contraseñas, token del login y quién puede ver qué.

Lo usan todas las direcciones:
    usuario = Depends(usuario_actual)                      # 401 si no hay sesión válida
    usuario = Depends(requiere_rol("jefe_servicio"))       # 403 si el rol no está permitido
    puede_ver_jornada(usuario, jornada) / exigir_jornada(usuario, jornada)  # regla de jornada_acceso
"""
import os
import secrets
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import object_session

from .db import obtener_motor

ZONA = ZoneInfo("America/Mexico_City")
ALGORITMO = "HS256"
HORA_CORTE = time(4, 0)  # el día de operación va de 4:00 a 3:59 del día siguiente
DURACION_SESION = timedelta(hours=12)  # monitorista y admin
ROLES = ("monitorista", "jefe_servicio", "admin")
# Para contraseñas temporales: sin letras que se confunden al leerlas o dictarlas (0/O/o, 1/l/I).
ALFABETO_TEMPORAL = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
_bearer = HTTPBearer(auto_error=False)


# ---------- Utilidades ----------

def ahora() -> datetime:
    """Hora actual en México. Las pruebas la reemplazan para simular otro momento."""
    return datetime.now(ZONA)


def dia_operacion(momento: datetime) -> date:
    """Fecha de la jornada a la que pertenece un momento: antes de las 4:00 cuenta como el día anterior."""
    local = momento.astimezone(ZONA)
    return local.date() - timedelta(days=1) if local.time() < HORA_CORTE else local.date()


def fin_de_jornada(fecha: date) -> datetime:
    """Las 4:00 del día siguiente a `fecha`: ahí termina la jornada y el acceso del jefe."""
    return datetime.combine(fecha + timedelta(days=1), HORA_CORTE, tzinfo=ZONA)


def como_fecha(valor) -> date:
    """La base regresa date (PostgreSQL) o texto 'AAAA-MM-DD' (SQLite en las pruebas)."""
    return valor if isinstance(valor, date) else date.fromisoformat(str(valor)[:10])


def motor_bd():
    """Dependencia de FastAPI para la base. Las pruebas la reemplazan por una SQLite en memoria."""
    return obtener_motor()


# ---------- Contraseñas ----------

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar_password(password: str, hash_guardado: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hash_guardado.encode("utf-8"))
    except ValueError:  # hash con formato inválido
        return False

def generar_password_temporal(largo: int = 10) -> str:
    """Contraseña temporal al azar (módulo secrets). Se muestra una sola vez; nunca se guarda en claro."""
    return "".join(secrets.choice(ALFABETO_TEMPORAL) for _ in range(largo))


# ---------- Token (JWT) ----------

def _secreto() -> str:
    secreto = os.getenv("JWT_SECRET")
    if not secreto:
        raise RuntimeError("Falta JWT_SECRET: agrégalo como secreto de Codespaces o variable de Render")
    return secreto


def crear_token(usuario_id: int, nombre: str, rol: str) -> str:
    """El del jefe de servicio vence a las 4:00 del día siguiente; el de los demás, en 12 horas."""
    momento = ahora()
    vence = fin_de_jornada(dia_operacion(momento)) if rol == "jefe_servicio" else momento + DURACION_SESION
    datos = {"sub": str(usuario_id), "nombre": nombre, "rol": rol, "exp": vence}
    return jwt.encode(datos, _secreto(), algorithm=ALGORITMO)


def leer_token(token: str) -> dict:
    """Regresa {id, nombre, rol}. Si el token venció o fue alterado, responde 401."""
    try:
        datos = jwt.decode(token, _secreto(), algorithms=[ALGORITMO])
        return {"id": int(datos["sub"]), "nombre": datos["nombre"], "rol": datos["rol"]}
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "La sesión no es válida o ya venció")


# ---------- Dependencias para las direcciones ----------

def usuario_actual(
    credenciales: HTTPAuthorizationCredentials = Depends(_bearer), motor=Depends(motor_bd)
) -> dict:
    """Lee `Authorization: Bearer <token>`. Sin token, token inválido o cuenta desactivada → 401."""
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta iniciar sesión")
    usuario = leer_token(credenciales.credentials)
    # Si el admin desactivó la cuenta, su token deja de servir de inmediato.
    with motor.connect() as con:
        activo = con.execute(text("SELECT activo FROM usuario WHERE id = :id"), {"id": usuario["id"]}).scalar()
    if not activo:  # None = ya no existe; False = desactivada
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Esta cuenta ya no está activa. Habla con el administrador.")
    return usuario


def requiere_rol(*roles: str):
    """Uso: `usuario = Depends(requiere_rol("monitorista", "admin"))`. Otro rol → 403."""

    def _verificar(usuario: dict = Depends(usuario_actual)) -> dict:
        if usuario["rol"] not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tu rol no tiene permiso para esto")
        return usuario

    return _verificar


# ---------- Quién ve qué jornada ----------

def puede_ver_jornada(usuario: dict, jornada, con=None) -> bool:
    """Regla de jornada_acceso (contrato v3).

    - admin: ve todas (historial).
    - monitorista: solo la jornada abierta de hoy.
    - jefe_servicio: solo si la monitorista lo autorizó, y antes de las 4:00 del día siguiente.
    `jornada` es un objeto `Jornada` o una fila con id, fecha_operacion y estado.
    `con` es opcional: si no se da, se usa la misma sesión del objeto o una conexión nueva.
    """
    fecha = como_fecha(jornada.fecha_operacion)
    if usuario["rol"] == "admin":
        return True
    if usuario["rol"] == "monitorista":
        return jornada.estado == "abierta" and fecha == dia_operacion(ahora())
    if usuario["rol"] == "jefe_servicio":
        if ahora() >= fin_de_jornada(fecha):
            return False
        return _jefe_autorizado(usuario["id"], jornada.id, con if con is not None else _sesion_de(jornada))
    return False


def exigir_jornada(usuario: dict, jornada, con=None) -> None:
    """Igual que puede_ver_jornada, pero responde 403 si no puede."""
    if not puede_ver_jornada(usuario, jornada, con):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes acceso a esta jornada")


def _sesion_de(jornada):
    """Si `jornada` viene de una sesión de SQLAlchemy (código de Jesús), se usa esa misma sesión."""
    try:
        return object_session(jornada)
    except Exception:  # no es un objeto de SQLAlchemy (p. ej. una fila de SQL directo)
        return None


def _jefe_autorizado(usuario_id: int, jornada_id: int, con) -> bool:
    consulta = text("SELECT 1 FROM jornada_acceso WHERE jornada_id = :j AND usuario_id = :u")
    datos = {"j": jornada_id, "u": usuario_id}
    if con is not None:
        return con.execute(consulta, datos).first() is not None
    with obtener_motor().connect() as nueva:
        return nueva.execute(consulta, datos).first() is not None