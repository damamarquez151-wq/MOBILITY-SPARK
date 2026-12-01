"""Estado de la ruta por tramos (nivel 3, Jesús). Pantalla "Estado de la ruta" de Lili.

GET /api/tramos?jornada_id=&sentido_id=   (sentido_id opcional: sin él, los dos sentidos)

Para cada tramo entre dos puntos de control seguidos regresa dos vistas:
- ahora: con las horas capturadas (últimas 3 unidades en 45 min).
- proxima_hora: con el pronóstico de la IA de las unidades en camino (próximos 60 min).
El cálculo vive en motor/tramos.py; el pronóstico, en routers/pronostico.py. Solo consulta: no cambia nada.
"""
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import seguridad
from ..db import obtener_sesion
from ..models import Checada, Sentido, Viaje
from ..motor.calculo import CODIGO_DEFECTO, minutos_por_parada, texto_hora
from ..motor.tabla import a_local
from ..motor.tramos import (
    HORIZONTE_MIN, UMBRAL_NORMAL, UMBRAL_TRAFICO, UNIDADES_AHORA, VENTANA_AHORA_MIN, Paso, extras_ahora,
    extras_proximos, resumen,
)
from ..seguridad import usuario_actual
from .checadas import _jornada, _puntos_de_control, _tiempos
from .pronostico import _modelo, calcular

router = APIRouter(tags=["tramos"])


@router.get("/api/tramos")
def estado_de_la_ruta(jornada_id: int, sentido_id: Optional[int] = None, sesion: Session = Depends(obtener_sesion),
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
    return {
        "jornada_id": jornada.id,
        "generado_a_las": texto_hora(ahora),
        "ventana_ahora_min": VENTANA_AHORA_MIN,
        "unidades_ahora": UNIDADES_AHORA,
        "horizonte_min": HORIZONTE_MIN,
        "umbrales_min": {"normal": UMBRAL_NORMAL, "trafico": UMBRAL_TRAFICO},
        "error_promedio_min": mdl.info.get("error_promedio_min", {}).get("con_dato", {}).get("modelo"),
        "sentidos": [_del_sentido(sesion, jornada, s, ahora, mdl) for s in sentidos],
    }


def _del_sentido(sesion: Session, jornada, sentido: Sentido, ahora, mdl) -> dict:
    puntos = _puntos_de_control(sesion, sentido.id)
    nombre = {p.id: p.nombre for p in puntos}
    orden = [p.nombre for p in puntos]

    # Pasos reales de cada viaje, y encima los pronosticados de los puntos que le faltan.
    viajes = {}
    ids = list(sesion.scalars(select(Viaje.id).where(Viaje.jornada_id == jornada.id, Viaje.sentido_id == sentido.id)))
    if ids:
        for c in sesion.scalars(select(Checada).where(Checada.viaje_id.in_(ids))):
            if c.parada_id in nombre and c.hora_real is not None and c.delta_min is not None:
                viajes.setdefault(c.viaje_id, {})[nombre[c.parada_id]] = Paso(a_local(c.hora_real), c.delta_min)
        for item, momento in calcular(sesion, jornada.id, sentido, ahora, mdl):
            viajes.setdefault(item["viaje_id"], {})[item["punto"]] = Paso(momento, item["delta_pronosticado"], True)

    referencia = _minutos_de_referencia(sesion, jornada, sentido, ahora)
    ventana, horizonte = timedelta(minutes=VENTANA_AHORA_MIN), timedelta(minutes=HORIZONTE_MIN)
    tramos = []
    for desde, hasta in zip(orden, orden[1:]):
        prog = None
        if desde in referencia and hasta in referencia:
            prog = referencia[hasta] - referencia[desde]
        tramos.append({
            "desde": desde,
            "hasta": hasta,
            "minutos_programados": prog,
            "ahora": resumen(extras_ahora(viajes, desde, hasta, ahora, ventana), prog),
            "proxima_hora": resumen(extras_proximos(viajes, desde, hasta, ahora, horizonte), prog),
        })
    return {"sentido_id": sentido.id, "sentido": sentido.nombre, "puntos": orden, "tramos": tramos}


def _minutos_de_referencia(sesion: Session, jornada, sentido: Sentido, ahora) -> dict:
    """{punto: minutos desde la salida} del código normal (C en ida, NORMAL en regreso) a esta hora."""
    origen = CODIGO_DEFECTO[sentido.nombre]
    return minutos_por_parada(_tiempos(sesion, sentido, origen), sentido.nombre, origen, ahora.time(),
                              jornada.fecha_operacion)
