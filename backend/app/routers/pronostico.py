"""Pronóstico de retraso (nivel 3, Jesús).

GET /api/pronostico?jornada_id=&sentido_id=   (sentido_id opcional: sin él, los dos sentidos)

Para cada viaje EN CURSO pronostica la diferencia en los puntos que todavía no tienen hora real,
a partir del último punto capturado y de cómo vienen pasando las demás unidades (motor/pronostico.py).
Es un apoyo para la monitorista: no cambia la tabla, ni colores, ni el informe.
"""
from datetime import time, timedelta
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import seguridad
from ..db import obtener_sesion
from ..models import Checada, Sentido, Unidad, Viaje
from ..motor.calculo import OTRO, texto_hora
from ..motor.pronostico import VENTANA_TRAFICO_MIN, Modelo, trafico
from ..motor.tabla import a_local
from ..seguridad import usuario_actual
from .checadas import _jornada, _puntos_de_control

router = APIRouter(tags=["pronostico"])

# Qué viajes se pronostican: los que ya salieron o salen en la próxima hora, y que todavía tienen
# algún punto por pasar (o pasó hace menos de media hora: así no salen viajes viejos que se quedaron sin capturar).
ANTES_DE_SALIR = timedelta(minutes=60)
TOLERANCIA_ATRASO = timedelta(minutes=30)


@lru_cache(maxsize=1)
def modelo() -> Modelo:
    return Modelo.cargar()


def _modelo() -> Modelo:
    try:
        return modelo()
    except (OSError, ValueError, KeyError):
        raise HTTPException(status_code=503, detail="El pronóstico no está disponible (falta el modelo)")


@router.get("/api/pronostico")
def pronosticar(jornada_id: int, sentido_id: Optional[int] = None, sesion: Session = Depends(obtener_sesion),
                usuario=Depends(usuario_actual)):
    jornada = _jornada(sesion, jornada_id, usuario, para_capturar=False)
    mdl = _modelo()
    if sentido_id is not None:
        sentido = sesion.get(Sentido, sentido_id)
        if sentido is None:
            raise HTTPException(status_code=404, detail="No existe ese sentido")
        sentidos = [sentido]
    else:
        sentidos = list(sesion.scalars(select(Sentido).order_by(Sentido.id)))
    ahora = seguridad.ahora()
    resultado = []
    for sentido in sentidos:
        resultado += _del_sentido(sesion, jornada.id, sentido, ahora, mdl)
    return {
        "jornada_id": jornada.id,
        "generado_a_las": texto_hora(ahora),
        "error_promedio_min": mdl.info.get("error_promedio_min", {}).get("con_dato", {}).get("modelo"),
        "pronosticos": resultado,
    }


def _del_sentido(sesion: Session, jornada_id: int, sentido: Sentido, ahora, mdl: Modelo) -> list:
    return [item for item, _ in calcular(sesion, jornada_id, sentido, ahora, mdl)]


def calcular(sesion: Session, jornada_id: int, sentido: Sentido, ahora, mdl: Modelo) -> list:
    """[(pronóstico, momento pronosticado)] de un sentido. También lo usa routers/tramos.py."""
    puntos = _puntos_de_control(sesion, sentido.id)
    nombre = {p.id: p.nombre for p in puntos}
    orden = [p.nombre for p in puntos]
    viajes = list(sesion.scalars(select(Viaje).where(Viaje.jornada_id == jornada_id, Viaje.sentido_id == sentido.id)))
    if not viajes:
        return []
    checadas = list(sesion.scalars(select(Checada).where(Checada.viaje_id.in_([v.id for v in viajes]))))
    ecos = {u.id: u.eco for u in sesion.scalars(select(Unidad).where(Unidad.id.in_(list({v.unidad_id for v in viajes}))))}
    por_viaje, pasadas, por_tramo = {}, {}, {}
    for c in checadas:
        if c.parada_id not in nombre:
            continue
        por_viaje.setdefault(c.viaje_id, {})[nombre[c.parada_id]] = c
        if c.hora_real is not None and c.delta_min is not None:
            pasadas.setdefault(nombre[c.parada_id], []).append((a_local(c.hora_real), c.delta_min))
    # Lo de más en cada tramo de las unidades que ya lo hicieron (horas reales en los dos puntos).
    for celdas in por_viaje.values():
        for a, b in zip(orden, orden[1:]):
            ca, cb = celdas.get(a), celdas.get(b)
            if ca and cb and None not in (ca.hora_real, cb.hora_real, ca.delta_min, cb.delta_min):
                por_tramo.setdefault((a, b), []).append((a_local(cb.hora_real), cb.delta_min - ca.delta_min))
    ventana = timedelta(minutes=VENTANA_TRAFICO_MIN)

    def reciente_tramo(a, b):
        return trafico(por_tramo.get((a, b), []), ahora, ventana)

    def trafico_punto(p):
        return trafico(pasadas.get(p, []), ahora, ventana)

    salida = []
    for v in sorted(viajes, key=lambda v: (a_local(v.hora_salida_programada), v.id)):
        if v.origen == OTRO:
            continue  # sin horas programadas no hay contra qué medir
        sale = a_local(v.hora_salida_programada)
        if sale > ahora + ANTES_DE_SALIR:
            continue
        celdas = por_viaje.get(v.id, {})
        capturas = {p: c.delta_min for p, c in celdas.items() if c.hora_real is not None and c.delta_min is not None}
        faltan = [p for p, c in celdas.items() if c.hora_real is None and c.hora_programada is not None]
        tarde = not (time(4) <= sale.time() < time(9))
        lista = mdl.pronosticar(sentido.nombre, orden, tarde, capturas, faltan, reciente_tramo, trafico_punto)
        if not lista or a_local(celdas[lista[-1][0]].hora_programada) < ahora - TOLERANCIA_ATRASO:
            continue
        for punto, d, basado_en in lista:
            c = celdas[punto]
            programada = a_local(c.hora_programada)
            momento = programada + timedelta(minutes=d)
            salida.append(({
                "viaje_id": v.id,
                "eco": ecos[v.unidad_id],
                "sentido_id": sentido.id,
                "sentido": sentido.nombre,
                "salida": texto_hora(sale),
                "checada_id": c.id,
                "punto": punto,
                "hora_programada": texto_hora(programada),
                "delta_pronosticado": d,
                "hora_pronosticada": texto_hora(momento),
                "basado_en": basado_en,
            }, momento))
    return salida
