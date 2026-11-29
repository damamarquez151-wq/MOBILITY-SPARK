"""Solicitudes de verde y gris (CONTEXTO_IA v3, sección 6; US7 y US9). Responsable: Jesús.

POST  /api/solicitudes       la monitorista pide verde (una celda) o gris (todo el viaje) con un motivo
GET   /api/solicitudes       lista de un día (el jefe ve las pendientes en su celular)
PATCH /api/solicitudes/{id}  el jefe de servicio aprueba o rechaza, con un comentario opcional

Mientras está pendiente, la tabla (GET /api/checadas) marca la celda o la fila con
`solicitud_pendiente`; al aprobarse, la celda sale verde o la fila gris (`color_viaje`).
"""
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import obtener_sesion
from ..models import Checada, Jornada, Parada, Sentido, SolicitudColor, Unidad, Usuario, Viaje
from ..motor.calculo import ZONA, texto_hora
from ..motor.tabla import a_local
from ..seguridad import usuario_actual
from .checadas import _campo, _exigir_rol, _jornada

router = APIRouter(tags=["solicitudes"])
PIDEN = ("monitorista",)
RESUELVEN = ("jefe_servicio",)
VEN = ("monitorista", "jefe_servicio", "admin")


class SolicitudNueva(BaseModel):
    tipo: Literal["verde", "gris"]
    checada_id: Optional[int] = None  # verde
    viaje_id: Optional[int] = None  # gris
    motivo: str = Field(examples=["Choque en Arcos, 15 min parado"])


class Decision(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    comentario: Optional[str] = None


def _item(sesion: Session, s: SolicitudColor) -> dict:
    """Una solicitud con lo que necesita la tarjeta del jefe: eco, sentido, punto y la diferencia."""
    checada = sesion.get(Checada, s.checada_id) if s.checada_id else None
    viaje = sesion.get(Viaje, checada.viaje_id if checada else s.viaje_id)
    sentido = sesion.get(Sentido, viaje.sentido_id)
    nombres = {u.id: u.nombre for u in sesion.scalars(
        select(Usuario).where(Usuario.id.in_([x for x in (s.pedida_por, s.resuelta_por) if x]))
    )}
    return {
        "solicitud_id": s.id,
        "tipo": s.tipo,
        "estado": s.estado,
        "motivo": s.motivo,
        "comentario_jefe": s.comentario_jefe,
        "jornada_id": viaje.jornada_id,
        "sentido_id": sentido.id,
        "sentido": sentido.nombre,
        "viaje_id": viaje.id,
        "eco": sesion.get(Unidad, viaje.unidad_id).eco,
        "salida": texto_hora(a_local(viaje.hora_salida_programada)),
        "checada_id": checada.id if checada else None,
        "punto": sesion.get(Parada, checada.parada_id).nombre if checada else None,
        "hora_programada": texto_hora(a_local(checada.hora_programada)) if checada else None,
        "hora_real": texto_hora(a_local(checada.hora_real)) if checada else None,
        "delta_min": checada.delta_min if checada else None,
        "pedida_por": nombres.get(s.pedida_por),
        "pedida_en": texto_hora(a_local(s.pedida_en)),
        "resuelta_por": nombres.get(s.resuelta_por),
        "resuelta_en": texto_hora(a_local(s.resuelta_en)),
    }


@router.post("/api/solicitudes", status_code=201)
def pedir(datos: SolicitudNueva, sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, PIDEN)
    motivo = datos.motivo.strip()
    if len(motivo) < 3:
        raise HTTPException(status_code=422, detail="Escribe el motivo (por ejemplo: choque en Arcos)")
    if datos.tipo == "verde":
        if datos.checada_id is None or datos.viaje_id is not None:
            raise HTTPException(status_code=422, detail="El verde se pide para una celda: manda checada_id")
        checada = sesion.get(Checada, datos.checada_id)
        if checada is None:
            raise HTTPException(status_code=404, detail="No existe esa checada")
        viaje = sesion.get(Viaje, checada.viaje_id)
        destino = SolicitudColor.checada_id == checada.id
    else:
        if datos.viaje_id is None or datos.checada_id is not None:
            raise HTTPException(status_code=422, detail="El gris se pide para todo el viaje: manda viaje_id")
        viaje = sesion.get(Viaje, datos.viaje_id)
        if viaje is None:
            raise HTTPException(status_code=404, detail="No existe ese viaje")
        destino = SolicitudColor.viaje_id == viaje.id
    _jornada(sesion, viaje.jornada_id, usuario, para_capturar=True)
    previas = {s.estado for s in sesion.scalars(select(SolicitudColor).where(destino))}
    if "pendiente" in previas:
        raise HTTPException(status_code=409, detail="Ya hay una solicitud pendiente para eso")
    if "aprobada" in previas:
        raise HTTPException(status_code=409, detail="Ya está aprobada")
    solicitud = SolicitudColor(
        tipo=datos.tipo, checada_id=datos.checada_id if datos.tipo == "verde" else None,
        viaje_id=viaje.id if datos.tipo == "gris" else None, motivo=motivo, estado="pendiente",
        pedida_por=_campo(usuario, "id"), pedida_en=datetime.now(ZONA),
    )
    sesion.add(solicitud)
    sesion.commit()
    return _item(sesion, solicitud)


@router.get("/api/solicitudes")
def listar(jornada_id: int, estado: Optional[Literal["pendiente", "aprobada", "rechazada"]] = None,
           sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, VEN)
    jornada = _jornada(sesion, jornada_id, usuario, para_capturar=False)
    viajes = select(Viaje.id).where(Viaje.jornada_id == jornada.id)
    checadas = select(Checada.id).where(Checada.viaje_id.in_(viajes))
    consulta = select(SolicitudColor).where(
        or_(SolicitudColor.viaje_id.in_(viajes), SolicitudColor.checada_id.in_(checadas))
    )
    if estado:
        consulta = consulta.where(SolicitudColor.estado == estado)
    # Las más viejas primero: el jefe atiende en el orden en que se pidieron.
    return [_item(sesion, s) for s in sesion.scalars(consulta.order_by(SolicitudColor.id))]


@router.patch("/api/solicitudes/{solicitud_id}")
def resolver(solicitud_id: int, datos: Decision, sesion: Session = Depends(obtener_sesion),
             usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, RESUELVEN)
    solicitud = sesion.get(SolicitudColor, solicitud_id)
    if solicitud is None:
        raise HTTPException(status_code=404, detail="No existe esa solicitud")
    viaje_id = solicitud.viaje_id or sesion.get(Checada, solicitud.checada_id).viaje_id
    jornada = sesion.get(Jornada, sesion.get(Viaje, viaje_id).jornada_id)
    _jornada(sesion, jornada.id, usuario, para_capturar=True)  # día cerrado → 409; jefe no autorizado → 403
    if solicitud.estado != "pendiente":
        raise HTTPException(status_code=409, detail=f"Esa solicitud ya fue {solicitud.estado}")
    solicitud.estado = "aprobada" if datos.decision == "aprobar" else "rechazada"
    solicitud.resuelta_por = _campo(usuario, "id")
    solicitud.resuelta_en = datetime.now(ZONA)
    solicitud.comentario_jefe = (datos.comentario or "").strip() or None
    sesion.commit()
    return _item(sesion, solicitud)
