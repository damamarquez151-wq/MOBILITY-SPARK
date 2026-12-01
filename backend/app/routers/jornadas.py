"""Días de operación (CONTEXTO_IA, sección 6): "Nuevo día", cambiar jefes, cerrar y reabrir el día.

POST  /api/jornadas {jefes: [usuario_id, …]}  → abre la jornada de hoy (monitorista). Si ya existe, la regresa.
PATCH /api/jornadas/{id} {jefes: [...]}       → cambia qué jefes la ven (monitorista de hoy o admin).
POST  /api/jornadas/{id}/cerrar               → cierra el día (monitorista de hoy o admin). Ya no se captura.
POST  /api/jornadas/{id}/reabrir              → lo vuelve a abrir (solo admin, antes de las 4:00 del día siguiente).
GET   /api/jornadas/hoy                       → la jornada abierta de hoy (404 si no hay o ya se cerró).
GET   /api/usuarios/jefes                     → jefes de servicio para elegir en "Nuevo día".
"""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import Date, bindparam, text

from .. import seguridad
from ..seguridad import (
    como_fecha, dia_operacion, exigir_jornada, fin_de_jornada, motor_bd, requiere_rol, usuario_actual,
)

router = APIRouter(tags=["jornadas"])

SQL_JORNADA_POR_FECHA = text(
    "SELECT id, fecha_operacion, estado FROM jornada WHERE fecha_operacion = :f"
).bindparams(bindparam("f", type_=Date()))
SQL_JORNADA_POR_ID = text("SELECT id, fecha_operacion, estado FROM jornada WHERE id = :id")


class NuevaJornada(BaseModel):
    jefes: list[int] = []


class CambioJefes(BaseModel):
    jefes: list[int]


def _jornada(con, jornada_id: int):
    jornada = con.execute(SQL_JORNADA_POR_ID, {"id": jornada_id}).first()
    if jornada is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa jornada")
    return jornada


def _validar_jefes(con, jefes: list[int]) -> list[int]:
    jefes = sorted(set(jefes))
    if jefes:
        validos = con.execute(
            text("SELECT id FROM usuario WHERE rol = 'jefe_servicio' AND activo AND id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": jefes},
        ).scalars().all()
        if len(validos) != len(jefes):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Solo se pueden autorizar jefes de servicio activos")
    return jefes


def _guardar_jefes(con, jornada_id: int, jefes: list[int]) -> None:
    con.execute(text("DELETE FROM jornada_acceso WHERE jornada_id = :j"), {"j": jornada_id})
    for jefe_id in jefes:
        con.execute(
            text("INSERT INTO jornada_acceso (jornada_id, usuario_id) VALUES (:j, :u)"),
            {"j": jornada_id, "u": jefe_id},
        )


def _cambiar_estado(con, jornada_id: int, estado: str) -> None:
    con.execute(text("UPDATE jornada SET estado = :e WHERE id = :id"), {"e": estado, "id": jornada_id})


def _jefes_de(con, jornada_id: int) -> list[dict]:
    filas = con.execute(
        text(
            "SELECT u.id, u.nombre FROM jornada_acceso a JOIN usuario u ON u.id = a.usuario_id "
            "WHERE a.jornada_id = :j ORDER BY u.nombre"
        ),
        {"j": jornada_id},
    )
    return [{"id": f.id, "nombre": f.nombre} for f in filas]


def _respuesta(con, jornada) -> dict:
    return {
        "id": jornada.id,
        "fecha_operacion": como_fecha(jornada.fecha_operacion).isoformat(),
        "estado": jornada.estado,
        "jefes": _jefes_de(con, jornada.id),
    }


@router.post("/api/jornadas")
def nuevo_dia(
    datos: NuevaJornada,
    respuesta: Response,
    usuario: dict = Depends(requiere_rol("monitorista")),
    motor=Depends(motor_bd),
):
    fecha = dia_operacion(seguridad.ahora())
    with motor.begin() as con:
        existente = con.execute(SQL_JORNADA_POR_FECHA, {"f": fecha}).first()
        if existente is not None:
            # Doble clic o página recargada: se regresa la misma jornada (200), no se crea otra.
            return _respuesta(con, existente)

        jefes = _validar_jefes(con, datos.jefes)
        con.execute(
            text("INSERT INTO jornada (fecha_operacion, creada_por) VALUES (:f, :u)").bindparams(
                bindparam("f", type_=Date())
            ),
            {"f": fecha, "u": usuario["id"]},
        )
        nueva = con.execute(SQL_JORNADA_POR_FECHA, {"f": fecha}).one()
        _guardar_jefes(con, nueva.id, jefes)
        respuesta.status_code = status.HTTP_201_CREATED
        return _respuesta(con, nueva)


@router.get("/api/jornadas/hoy")
def jornada_de_hoy(usuario: dict = Depends(usuario_actual), motor=Depends(motor_bd)):
    with motor.connect() as con:
        jornada = con.execute(SQL_JORNADA_POR_FECHA, {"f": dia_operacion(seguridad.ahora())}).first()
        if jornada is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Todavía no se abre el día de hoy")
        if jornada.estado != "abierta":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "El día de hoy ya se cerró")
        exigir_jornada(usuario, jornada, con)
        return _respuesta(con, jornada)


@router.patch("/api/jornadas/{jornada_id}")
def cambiar_jefes(
    jornada_id: int,
    datos: CambioJefes,
    usuario: dict = Depends(requiere_rol("monitorista", "admin")),
    motor=Depends(motor_bd),
):
    with motor.begin() as con:
        jornada = _jornada(con, jornada_id)
        exigir_jornada(usuario, jornada, con)
        _guardar_jefes(con, jornada.id, _validar_jefes(con, datos.jefes))
        return _respuesta(con, jornada)


@router.post("/api/jornadas/{jornada_id}/cerrar")
def cerrar_dia(
    jornada_id: int,
    usuario: dict = Depends(requiere_rol("monitorista", "admin")),
    motor=Depends(motor_bd),
):
    with motor.begin() as con:
        jornada = _jornada(con, jornada_id)
        if jornada.estado == "cerrada":
            raise HTTPException(status.HTTP_409_CONFLICT, "Este día ya estaba cerrado")
        exigir_jornada(usuario, jornada, con)
        _cambiar_estado(con, jornada.id, "cerrada")
        return _respuesta(con, _jornada(con, jornada.id))

def _reabrir(con, jornada) -> dict:
    """Reglas de reabrir (las mismas para /hoy y para /{id}): 409 si ya está abierto o si ya pasaron las 4:00."""
    if jornada.estado == "abierta":
        raise HTTPException(status.HTTP_409_CONFLICT, "Este día ya está abierto")
    if seguridad.ahora() >= fin_de_jornada(como_fecha(jornada.fecha_operacion)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya pasaron las 4:00 del día siguiente; este día no se puede reabrir")
    _cambiar_estado(con, jornada.id, "abierta")
    return _respuesta(con, _jornada(con, jornada.id))


# OJO: /hoy/reabrir va ANTES de /{jornada_id}/reabrir. Si no, FastAPI intenta leer "hoy" como número → 422.
@router.post("/api/jornadas/hoy/reabrir")
def reabrir_hoy(_usuario: dict = Depends(requiere_rol("admin")), motor=Depends(motor_bd)):
    with motor.begin() as con:
        jornada = con.execute(SQL_JORNADA_POR_FECHA, {"f": dia_operacion(seguridad.ahora())}).first()
        if jornada is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Todavía no se abre el día de hoy")
        return _reabrir(con, jornada)


@router.post("/api/jornadas/{jornada_id}/reabrir")
def reabrir_dia(
    jornada_id: int,
    _usuario: dict = Depends(requiere_rol("admin")),
    motor=Depends(motor_bd),
):
    with motor.begin() as con:
        return _reabrir(con, _jornada(con, jornada_id))
    

@router.get("/api/usuarios/jefes")
def jefes_de_servicio(
    _usuario: dict = Depends(requiere_rol("monitorista", "admin")), motor=Depends(motor_bd)
):
    with motor.connect() as con:
        filas = con.execute(text("SELECT id, nombre FROM usuario WHERE rol = 'jefe_servicio' AND activo ORDER BY nombre"))
        return [{"id": f.id, "nombre": f.nombre} for f in filas]