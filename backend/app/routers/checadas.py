"""Direcciones de la tabla de checadas (CONTEXTO_IA v3, sección 6). Responsable: Jesús.

POST   /api/viajes              agregar viaje (crea sus checadas vacías con hora programada)
PATCH  /api/viajes/{id}         corregir eco, origen o salida (recalcula)
DELETE /api/viajes/{id}         borrar un viaje capturado por error (si no tiene horas reales)
PATCH  /api/checadas/{id}       escribir la hora real (1432) → delta y amarillo, con las vecinas
PATCH  /api/checadas/{id}/color quitar o poner el amarillo a mano
GET    /api/checadas            la tabla de un sentido (forma de frontend/demo/checadas_demo.json)

El cálculo vive en motor/calculo.py y el armado del JSON en motor/tabla.py.
"""
from datetime import datetime, timezone
from typing import Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db import obtener_sesion
from ..models import Checada, Jornada, Parada, Sentido, SolicitudColor, TiempoProgramado, Unidad, Viaje
from ..motor.calculo import (
    OTRO, DatoInvalido, Tiempo, delta_min, en_jornada, horas_programadas, leer_hora, minutos_por_parada,
    normalizar_origen,
)
from ..motor.tabla import DatoCelda, a_local, celda_json, fila_json, recalcular_amarillos

try:  # Carlos: seguridad.py (login). Mientras no esté en main, nadie puede entrar sin token.
    from ..seguridad import puede_ver_jornada, usuario_actual
except ModuleNotFoundError as error:  # TODO quitar cuando entre seguridad.py
    if not (error.name or "").endswith("seguridad"):
        raise  # si seguridad.py existe pero falla otra cosa, que se vea el error
    def usuario_actual():
        raise HTTPException(status_code=401, detail="El login todavía no está disponible")

    def puede_ver_jornada(usuario, jornada) -> bool:
        return True

router = APIRouter(tags=["checadas"])
CAPTURAN = ("monitorista",)  # las de cámaras también entran como monitorista


# ---------- Ayudantes ----------

def _campo(usuario, nombre):
    return usuario[nombre] if isinstance(usuario, dict) else getattr(usuario, nombre)


def _exigir_rol(usuario, roles):
    if _campo(usuario, "rol") not in roles:
        raise HTTPException(status_code=403, detail="Tu usuario no puede hacer esto")


def _jornada(sesion: Session, jornada_id: int, usuario, para_capturar: bool) -> Jornada:
    jornada = sesion.get(Jornada, jornada_id)
    if jornada is None:
        raise HTTPException(status_code=404, detail="No existe esa jornada")
    if not puede_ver_jornada(usuario, jornada):
        raise HTTPException(status_code=403, detail="No tienes acceso a esta jornada")
    if para_capturar and jornada.estado != "abierta":
        raise HTTPException(status_code=409, detail="El día ya está cerrado: no se puede capturar")
    return jornada


def _422(error: DatoInvalido):
    return HTTPException(status_code=422, detail=str(error))


def _puntos_de_control(sesion: Session, sentido_id: int) -> list:
    return list(sesion.scalars(
        select(Parada).where(Parada.sentido_id == sentido_id, Parada.es_punto_control).order_by(Parada.orden)
    ))


def _tiempos(sesion: Session, sentido: Sentido, origen: str) -> list:
    filas = sesion.execute(
        select(TiempoProgramado, Parada.nombre)
        .join(Parada, Parada.id == TiempoProgramado.parada_id)
        .where(TiempoProgramado.sentido_id == sentido.id, TiempoProgramado.origen == origen)
    ).all()
    return [
        Tiempo(sentido.nombre, t.origen, t.hora_desde, t.hora_hasta, nombre, t.minutos, t.vigente_desde)
        for t, nombre in filas
    ]


def _plan(sesion: Session, jornada: Jornada, sentido: Sentido, origen: str, salida) -> dict:
    """{parada_id: hora_programada o None} de los puntos que le tocan al viaje."""
    puntos = _puntos_de_control(sesion, sentido.id)
    if origen == OTRO:
        return {p.id: None for p in puntos}
    minutos = minutos_por_parada(_tiempos(sesion, sentido, origen), sentido.nombre, origen, salida, jornada.fecha_operacion)
    if not minutos:
        raise HTTPException(status_code=422, detail=f"No hay horario para {origen} a las {salida:%H:%M}")
    horas = horas_programadas(jornada.fecha_operacion, salida, minutos)
    return {p.id: horas[p.nombre] for p in puntos if p.nombre in horas}


def _unidad(sesion: Session, eco: str) -> Unidad:
    unidad = sesion.scalars(select(Unidad).where(Unidad.eco == eco)).first()
    if unidad is None:  # eco nuevo: se da de alta solo, como camión (contrato v3)
        unidad = Unidad(eco=eco, tipo="camion", activa=True)
        sesion.add(unidad)
        sesion.flush()
    return unidad


def _solicitudes(sesion: Session, checada_ids: list, viaje_ids: list) -> tuple:
    """(verdes aprobados, pendientes por checada, grises aprobados, pendientes por viaje)."""
    verdes, pend_c, grises, pend_v = set(), {}, set(), {}
    if checada_ids:
        for s in sesion.scalars(select(SolicitudColor).where(SolicitudColor.checada_id.in_(checada_ids))):
            if s.estado == "aprobada":
                verdes.add(s.checada_id)
            elif s.estado == "pendiente":
                pend_c[s.checada_id] = {"solicitud_id": s.id, "tipo": s.tipo}
    if viaje_ids:
        for s in sesion.scalars(select(SolicitudColor).where(SolicitudColor.viaje_id.in_(viaje_ids))):
            if s.estado == "aprobada":
                grises.add(s.viaje_id)
            elif s.estado == "pendiente":
                pend_v[s.viaje_id] = {"solicitud_id": s.id, "tipo": s.tipo}
    return verdes, pend_c, grises, pend_v


def _datos(checadas: list, nombres: dict, verdes=frozenset(), pendientes=None) -> list:
    pendientes = pendientes or {}
    return [
        DatoCelda(c.id, c.viaje_id, nombres[c.parada_id], c.hora_programada, c.hora_real, c.delta_min,
                  bool(c.amarillo_auto), c.color_manual, c.id in verdes, pendientes.get(c.id))
        for c in checadas
    ]


def _filas(sesion: Session, viajes: list, sentido_id: int) -> list:
    puntos = _puntos_de_control(sesion, sentido_id)
    nombres = {p.id: p.nombre for p in puntos}
    viaje_ids = [v.id for v in viajes]
    checadas = list(sesion.scalars(select(Checada).where(Checada.viaje_id.in_(viaje_ids)))) if viaje_ids else []
    verdes, pend_c, grises, pend_v = _solicitudes(sesion, [c.id for c in checadas], viaje_ids)
    ecos = {u.id: u.eco for u in sesion.scalars(select(Unidad).where(Unidad.id.in_(list({v.unidad_id for v in viajes}))))} if viajes else {}
    por_viaje = {}
    for d in _datos(checadas, nombres, verdes, pend_c):
        por_viaje.setdefault(d.viaje_id, []).append(d)
    return [
        fila_json(v.id, ecos[v.unidad_id], v.origen, v.hora_salida_programada, v.id in grises, pend_v.get(v.id),
                  por_viaje.get(v.id, []), [p.nombre for p in puntos])
        for v in sorted(viajes, key=lambda v: (a_local(v.hora_salida_programada), v.id))
    ]


def _recalcular_punto(sesion: Session, jornada_id: int, parada_id: int, nombre: str) -> list:
    """Recalcula el amarillo de todas las checadas de un punto en la jornada. Regresa los ids que cambiaron."""
    checadas = list(sesion.scalars(
        select(Checada).join(Viaje, Viaje.id == Checada.viaje_id)
        .where(Viaje.jornada_id == jornada_id, Checada.parada_id == parada_id)
    ))
    nuevos = recalcular_amarillos(_datos(checadas, {parada_id: nombre}))
    cambiadas = []
    for c in checadas:
        if bool(c.amarillo_auto) != nuevos[c.id]:
            c.amarillo_auto = nuevos[c.id]
            cambiadas.append(c.id)
    return cambiadas


def _celdas(sesion: Session, checada_ids: list) -> list:
    checadas = list(sesion.scalars(select(Checada).where(Checada.id.in_(checada_ids)))) if checada_ids else []
    nombres = {p.id: p.nombre for p in sesion.scalars(select(Parada).where(Parada.id.in_(list({c.parada_id for c in checadas}))))} if checadas else {}
    verdes, pend_c, _, _ = _solicitudes(sesion, [c.id for c in checadas], [])
    orden = {cid: i for i, cid in enumerate(checada_ids)}
    return [celda_json(d) for d in sorted(_datos(checadas, nombres, verdes, pend_c), key=lambda d: orden[d.checada_id])]


def _fila_de(sesion: Session, viaje: Viaje) -> dict:
    return _filas(sesion, [viaje], viaje.sentido_id)[0]


def _aplicar_plan(sesion: Session, viaje: Viaje, plan: dict) -> list:
    """Crea, actualiza o borra checadas para que el viaje tenga exactamente los puntos del plan.

    Regresa las paradas tocadas (para recalcular su amarillo). 409 si se borraría una hora real.
    """
    actuales = {c.parada_id: c for c in sesion.scalars(select(Checada).where(Checada.viaje_id == viaje.id))}
    sobran = [c for pid, c in actuales.items() if pid not in plan]
    if any(c.hora_real is not None for c in sobran):
        raise HTTPException(status_code=409, detail="Ese cambio quitaría puntos que ya tienen hora real")
    for c in sobran:
        sesion.delete(c)
    for parada_id, programada in plan.items():
        c = actuales.get(parada_id)
        if c is None:
            sesion.add(Checada(viaje_id=viaje.id, parada_id=parada_id, hora_programada=programada, amarillo_auto=False))
        else:
            c.hora_programada = programada
            c.delta_min = delta_min(a_local(c.hora_real), programada)
    sesion.flush()
    return sorted(set(plan) | {c.parada_id for c in sobran})


# ---------- Cuerpos de las peticiones ----------

class ViajeNuevo(BaseModel):
    jornada_id: int
    sentido_id: int
    eco: Union[str, int]
    origen: Optional[str] = None
    salida: Union[str, int] = Field(examples=["14:32", "1432"])


class ViajeCambio(BaseModel):
    eco: Optional[Union[str, int]] = None
    origen: Optional[str] = None
    salida: Optional[Union[str, int]] = None


class HoraReal(BaseModel):
    hora_real: Optional[Union[str, int]] = Field(examples=["1432", "14:32", None])


class ColorManual(BaseModel):
    color_manual: Optional[str] = Field(examples=["amarillo", "sin_color", None])


# ---------- Direcciones ----------

@router.post("/api/viajes", status_code=201)
def agregar_viaje(datos: ViajeNuevo, sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, CAPTURAN)
    jornada = _jornada(sesion, datos.jornada_id, usuario, para_capturar=True)
    sentido = sesion.get(Sentido, datos.sentido_id)
    if sentido is None:
        raise HTTPException(status_code=404, detail="No existe ese sentido")
    eco = str(datos.eco).strip()
    if not eco:
        raise HTTPException(status_code=422, detail="Falta el eco")
    unidad = _unidad(sesion, eco)
    try:
        origen = normalizar_origen(sentido.nombre, datos.origen, unidad.tipo)
        salida = leer_hora(str(datos.salida))
    except DatoInvalido as error:
        raise _422(error)
    plan = _plan(sesion, jornada, sentido, origen, salida)
    viaje = Viaje(jornada_id=jornada.id, sentido_id=sentido.id, unidad_id=unidad.id, origen=origen,
                  hora_salida_programada=en_jornada(jornada.fecha_operacion, salida), sin_confirmar=False)
    sesion.add(viaje)
    sesion.flush()
    _aplicar_plan(sesion, viaje, plan)
    sesion.commit()
    return _fila_de(sesion, viaje)


@router.patch("/api/viajes/{viaje_id}")
def corregir_viaje(viaje_id: int, datos: ViajeCambio, sesion: Session = Depends(obtener_sesion),
                   usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, CAPTURAN)
    viaje = sesion.get(Viaje, viaje_id)
    if viaje is None:
        raise HTTPException(status_code=404, detail="No existe ese viaje")
    jornada = _jornada(sesion, viaje.jornada_id, usuario, para_capturar=True)
    sentido = sesion.get(Sentido, viaje.sentido_id)
    unidad = _unidad(sesion, str(datos.eco).strip()) if datos.eco is not None else sesion.get(Unidad, viaje.unidad_id)
    try:
        origen = normalizar_origen(sentido.nombre, datos.origen if datos.origen is not None else viaje.origen, unidad.tipo)
        salida = leer_hora(str(datos.salida)) if datos.salida is not None else a_local(viaje.hora_salida_programada).time()
    except DatoInvalido as error:
        raise _422(error)
    plan = _plan(sesion, jornada, sentido, origen, salida)
    viaje.unidad_id, viaje.origen = unidad.id, origen
    viaje.hora_salida_programada = en_jornada(jornada.fecha_operacion, salida)
    nombres = {p.id: p.nombre for p in _puntos_de_control(sesion, sentido.id)}
    for parada_id in _aplicar_plan(sesion, viaje, plan):
        _recalcular_punto(sesion, jornada.id, parada_id, nombres[parada_id])
    sesion.commit()
    return _fila_de(sesion, viaje)


@router.delete("/api/viajes/{viaje_id}", status_code=204)
def borrar_viaje(viaje_id: int, sesion: Session = Depends(obtener_sesion), usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, CAPTURAN)
    viaje = sesion.get(Viaje, viaje_id)
    if viaje is None:
        raise HTTPException(status_code=404, detail="No existe ese viaje")
    _jornada(sesion, viaje.jornada_id, usuario, para_capturar=True)
    checadas = list(sesion.scalars(select(Checada).where(Checada.viaje_id == viaje.id)))
    if any(c.hora_real is not None for c in checadas):
        raise HTTPException(status_code=409, detail="El viaje ya tiene horas capturadas; bórralas primero")
    ids = [c.id for c in checadas]
    sesion.execute(delete(SolicitudColor).where(SolicitudColor.viaje_id == viaje.id))
    if ids:
        sesion.execute(delete(SolicitudColor).where(SolicitudColor.checada_id.in_(ids)))
        sesion.execute(delete(Checada).where(Checada.id.in_(ids)))
    sesion.delete(viaje)
    sesion.commit()


@router.patch("/api/checadas/{checada_id}")
def capturar_hora(checada_id: int, datos: HoraReal, sesion: Session = Depends(obtener_sesion),
                  usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, CAPTURAN)
    checada = sesion.get(Checada, checada_id)
    if checada is None:
        raise HTTPException(status_code=404, detail="No existe esa checada")
    viaje = sesion.get(Viaje, checada.viaje_id)
    jornada = _jornada(sesion, viaje.jornada_id, usuario, para_capturar=True)
    texto = "" if datos.hora_real is None else str(datos.hora_real).strip()
    try:
        hora = en_jornada(jornada.fecha_operacion, leer_hora(texto)) if texto else None
    except DatoInvalido as error:
        raise _422(error)
    checada.hora_real = hora
    checada.delta_min = delta_min(hora, a_local(checada.hora_programada))
    checada.capturada_por = _campo(usuario, "id")
    checada.capturada_en = datetime.now(timezone.utc)
    sesion.flush()
    parada = sesion.get(Parada, checada.parada_id)
    cambiadas = _recalcular_punto(sesion, jornada.id, parada.id, parada.nombre)
    sesion.commit()
    return {"cambiadas": _celdas(sesion, [checada.id] + [cid for cid in cambiadas if cid != checada.id])}


@router.patch("/api/checadas/{checada_id}/color")
def cambiar_color(checada_id: int, datos: ColorManual, sesion: Session = Depends(obtener_sesion),
                  usuario=Depends(usuario_actual)):
    _exigir_rol(usuario, CAPTURAN)
    if datos.color_manual not in (None, "amarillo", "sin_color"):
        raise HTTPException(status_code=422, detail="Solo amarillo o sin_color; verde y gris se piden con una solicitud")
    checada = sesion.get(Checada, checada_id)
    if checada is None:
        raise HTTPException(status_code=404, detail="No existe esa checada")
    _jornada(sesion, sesion.get(Viaje, checada.viaje_id).jornada_id, usuario, para_capturar=True)
    checada.color_manual = datos.color_manual
    sesion.commit()
    return _celdas(sesion, [checada.id])[0]


@router.get("/api/checadas")
def ver_tabla(jornada_id: int, sentido_id: int, sesion: Session = Depends(obtener_sesion),
              usuario=Depends(usuario_actual)):
    jornada = _jornada(sesion, jornada_id, usuario, para_capturar=False)
    sentido = sesion.get(Sentido, sentido_id)
    if sentido is None:
        raise HTTPException(status_code=404, detail="No existe ese sentido")
    viajes = list(sesion.scalars(select(Viaje).where(Viaje.jornada_id == jornada.id, Viaje.sentido_id == sentido.id)))
    return {
        "jornada_id": jornada.id,
        "sentido_id": sentido.id,
        "sentido": sentido.nombre,
        "fecha": jornada.fecha_operacion.isoformat(),
        "puntos": [p.nombre for p in _puntos_de_control(sesion, sentido.id)],
        "filas": _filas(sesion, viajes, sentido.id),
    }
