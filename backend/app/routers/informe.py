"""Informe de turno y notas (CONTEXTO_IA v3, sección 6). Responsable: Jesús.

GET    /api/informe/turnos    los turnos para elegir y cuál es el actual
GET    /api/informe           el informe de UNA persona en UN turno (como la hoja "Informe de Turno")
POST   /api/notas             parte libre: unidades fuera de geocerca u otras notas
DELETE /api/notas/{id}        borrar una nota propia (día abierto)

Parte automática: lo que esa persona marcó en su turno: amarillos (los automáticos de las
horas que capturó y los que puso a mano), los amarillos que QUITÓ a mano (con hora y
usuario, pedido por Damaris), y los verdes y grises que pidió (pendientes o aprobados).
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import seguridad
from ..db import obtener_sesion
from ..models import Checada, NotaTurno, Parada, Sentido, SolicitudColor, Unidad, Usuario, Viaje
from ..motor.calculo import color_celda, texto_hora
from ..motor.informe import catalogo, texto_whatsapp, turno as armar_turno, turno_actual
from ..motor.tabla import a_local
from ..seguridad import usuario_actual
from .checadas import _campo, _exigir_rol, _jornada, _solicitudes
from .solicitudes import _item

router = APIRouter(tags=["informe"])
VEN = ("monitorista", "jefe_servicio", "admin")
ESCRIBEN = ("monitorista",)


class NotaNueva(BaseModel):
    jornada_id: int
    texto: str = Field(examples=["Eco 205 fuera de geocerca de 16:10 a 16:25 (desvío por obra)"])


def _nota_json(n: NotaTurno, nombre: str) -> dict:
    return {"nota_id": n.id, "texto": n.texto, "hora": texto_hora(a_local(n.creada_en)), "autor": nombre}


@router.get("/api/informe/turnos")
def turnos(usuario=Depends(usuario_actual)):
    return {"turnos": catalogo(), "actual": turno_actual(seguridad.ahora())}


@router.get("/api/informe")
def ver_informe(jornada_id: int, turno: Optional[str] = None, usuario_id: Optional[int] = None,
                sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, VEN)
    jornada = _jornada(sesion, jornada_id, usuario, para_capturar=False)
    yo = _campo(usuario, "id")
    if _campo(usuario, "rol") == "monitorista":
        if usuario_id not in (None, yo):
            raise HTTPException(status_code=403, detail="Solo puedes ver tu propio informe")
        usuario_id = yo
    elif usuario_id is None:
        raise HTTPException(status_code=422, detail="Elige de quién es el informe (usuario_id)")
    persona = sesion.get(Usuario, usuario_id)
    if persona is None:
        raise HTTPException(status_code=404, detail="No existe ese usuario")
    try:
        t = armar_turno(jornada.fecha_operacion, turno or turno_actual(seguridad.ahora()))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    # Amarillos: horas que esta persona capturó en su turno y que quedaron en amarillo, más los que
    # puso a mano. Aparte, los que quitó a mano (con la hora y quién).
    filas = sesion.execute(
        select(Checada, Viaje, Parada, Unidad.eco, Sentido.nombre)
        .join(Viaje, Viaje.id == Checada.viaje_id)
        .join(Parada, Parada.id == Checada.parada_id)
        .join(Unidad, Unidad.id == Viaje.unidad_id)
        .join(Sentido, Sentido.id == Viaje.sentido_id)
        .where(Viaje.jornada_id == jornada.id)
        .where((Checada.capturada_por == persona.id) | (Checada.color_manual_por == persona.id))
    ).all()
    verdes, _, _, _ = _solicitudes(sesion, [c.id for c, *_ in filas], [])
    por_viaje, quitados = {}, []
    for c, v, p, eco, sentido in filas:
        mio_manual = c.color_manual_por == persona.id and t.contiene(a_local(c.color_manual_en))
        if mio_manual and c.color_manual == "sin_color":
            quitados.append({
                "viaje_id": v.id, "checada_id": c.id, "eco": eco, "sentido": sentido,
                "salida": texto_hora(a_local(v.hora_salida_programada)), "punto": p.nombre,
                "delta_min": c.delta_min, "hora": texto_hora(a_local(c.color_manual_en)), "por": persona.nombre,
                "_orden": (a_local(v.hora_salida_programada), p.orden),
            })
        mia_captura = c.capturada_por == persona.id and t.contiene(a_local(c.capturada_en))
        if not (mia_captura or (mio_manual and c.color_manual == "amarillo")):
            continue
        if color_celda(bool(c.amarillo_auto), c.color_manual, c.id in verdes) != "amarillo":
            continue
        item = por_viaje.setdefault(v.id, {"viaje_id": v.id, "eco": eco, "sentido": sentido,
                                           "salida": texto_hora(a_local(v.hora_salida_programada)),
                                           "_orden": a_local(v.hora_salida_programada), "_puntos": []})
        item["_puntos"].append((p.orden, p.nombre))
    amarillo = []
    for item in sorted(por_viaje.values(), key=lambda x: x["_orden"]):
        item["puntos"] = [nombre for _, nombre in sorted(item.pop("_puntos"))]
        item.pop("_orden")
        amarillo.append(item)
    quitados.sort(key=lambda x: x["_orden"])
    for q in quitados:
        q.pop("_orden")

    # Verdes y grises que esta persona pidió en su turno (pendientes o aprobados).
    viajes = select(Viaje.id).where(Viaje.jornada_id == jornada.id)
    checadas = select(Checada.id).where(Checada.viaje_id.in_(viajes))
    pedidas = sesion.scalars(
        select(SolicitudColor)
        .where(SolicitudColor.pedida_por == persona.id, SolicitudColor.estado != "rechazada")
        .where(SolicitudColor.viaje_id.in_(viajes) | SolicitudColor.checada_id.in_(checadas))
        .order_by(SolicitudColor.id)
    )
    items = [_item(sesion, s) for s in pedidas if t.contiene(a_local(s.pedida_en))]
    verde = [i for i in items if i["tipo"] == "verde"]
    gris = [i for i in items if i["tipo"] == "gris"]

    notas = [
        _nota_json(n, persona.nombre)
        for n in sesion.scalars(
            select(NotaTurno).where(NotaTurno.jornada_id == jornada.id, NotaTurno.autor == persona.id).order_by(NotaTurno.id)
        )
        if t.contiene(a_local(n.creada_en))
    ]
    return {
        "jornada_id": jornada.id,
        "fecha": jornada.fecha_operacion.isoformat(),
        "turno": t.json(),
        "usuario": {"id": persona.id, "nombre": persona.nombre},
        "amarillo": amarillo,
        "amarillo_quitado": quitados,
        "verde": verde,
        "gris": gris,
        "notas": notas,
        "texto_whatsapp": texto_whatsapp(jornada.fecha_operacion, t, persona.nombre, amarillo, verde, gris, notas, quitados),
    }


@router.post("/api/notas", status_code=201)
def escribir_nota(datos: NotaNueva, sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, ESCRIBEN)
    jornada = _jornada(sesion, datos.jornada_id, usuario, para_capturar=True)
    texto = datos.texto.strip()
    if len(texto) < 3:
        raise HTTPException(status_code=422, detail="Escribe la nota (por ejemplo: eco 205 fuera de geocerca)")
    nota = NotaTurno(jornada_id=jornada.id, texto=texto, autor=_campo(usuario, "id"), creada_en=seguridad.ahora())
    sesion.add(nota)
    sesion.commit()
    return _nota_json(nota, _campo(usuario, "nombre"))


@router.delete("/api/notas/{nota_id}", status_code=204)
def borrar_nota(nota_id: int, sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, ESCRIBEN)
    nota = sesion.get(NotaTurno, nota_id)
    if nota is None:
        raise HTTPException(status_code=404, detail="No existe esa nota")
    _jornada(sesion, nota.jornada_id, usuario, para_capturar=True)
    if nota.autor != _campo(usuario, "id"):
        raise HTTPException(status_code=403, detail="Solo puedes borrar tus notas")
    sesion.delete(nota)
    sesion.commit()
