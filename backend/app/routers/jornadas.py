"""Días de operación (CONTEXTO_IA, sección 6): "Nuevo día" y la jornada de hoy.

POST /api/jornadas {jefes: [usuario_id, …]}  → abre la jornada de hoy (monitorista). Si ya existe, la regresa.
GET  /api/jornadas/hoy                       → la jornada abierta de hoy (404 si no hay; 403 si no puede verla).
GET  /api/usuarios/jefes                     → jefes de servicio para elegir en "Nuevo día".
"""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import Date, bindparam, text

from .. import seguridad
from ..seguridad import como_fecha, dia_operacion, exigir_jornada, motor_bd, requiere_rol, usuario_actual

router = APIRouter(tags=["jornadas"])

SQL_JORNADA_POR_FECHA = text(
    "SELECT id, fecha_operacion, estado FROM jornada WHERE fecha_operacion = :f"
).bindparams(bindparam("f", type_=Date()))


class NuevaJornada(BaseModel):
    jefes: list[int] = []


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

        jefes = sorted(set(datos.jefes))
        if jefes:
            validos = con.execute(
                text("SELECT id FROM usuario WHERE rol = 'jefe_servicio' AND id IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": jefes},
            ).scalars().all()
            if len(validos) != len(jefes):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Solo se pueden autorizar jefes de servicio")

        con.execute(
            text("INSERT INTO jornada (fecha_operacion, creada_por) VALUES (:f, :u)").bindparams(
                bindparam("f", type_=Date())
            ),
            {"f": fecha, "u": usuario["id"]},
        )
        nueva = con.execute(SQL_JORNADA_POR_FECHA, {"f": fecha}).one()
        for jefe_id in jefes:
            con.execute(
                text("INSERT INTO jornada_acceso (jornada_id, usuario_id) VALUES (:j, :u)"),
                {"j": nueva.id, "u": jefe_id},
            )
        respuesta.status_code = status.HTTP_201_CREATED
        return _respuesta(con, nueva)


@router.get("/api/jornadas/hoy")
def jornada_de_hoy(usuario: dict = Depends(usuario_actual), motor=Depends(motor_bd)):
    with motor.connect() as con:
        jornada = con.execute(SQL_JORNADA_POR_FECHA, {"f": dia_operacion(seguridad.ahora())}).first()
        if jornada is None or jornada.estado != "abierta":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Todavía no se abre el día de hoy")
        exigir_jornada(usuario, jornada, con)
        return _respuesta(con, jornada)


@router.get("/api/usuarios/jefes")
def jefes_de_servicio(
    _usuario: dict = Depends(requiere_rol("monitorista", "admin")), motor=Depends(motor_bd)
):
    with motor.connect() as con:
        filas = con.execute(text("SELECT id, nombre FROM usuario WHERE rol = 'jefe_servicio' ORDER BY nombre"))
        return [{"id": f.id, "nombre": f.nombre} for f in filas]