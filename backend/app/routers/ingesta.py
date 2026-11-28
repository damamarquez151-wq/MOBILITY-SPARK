"""Recepción de ubicaciones: Traccar Client (/api/osmand) y simulador (/api/posiciones)."""
import json
import logging
from datetime import datetime
from typing import Optional, Protocol

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..db import obtener_motor
from ..formatos_gps import ZONA_LOCAL, FormatoInvalido, Lectura, leer_mensaje

log = logging.getLogger(__name__)
router = APIRouter(tags=["ingesta"])

GUARDADA, DUPLICADA, DESCONOCIDO = "guardada", "duplicada", "dispositivo_desconocido"


class AlmacenPosiciones(Protocol):
    def guardar(self, lectura: Lectura) -> str: ...


class AlmacenSQL:
    """Guarda en las tablas `unidad` y `posicion` del contrato (CONTEXTO_IA, sección 5)."""

    def guardar(self, lectura: Lectura) -> str:
        with obtener_motor().begin() as con:
            unidad_id = con.execute(
                text("SELECT id FROM unidad WHERE dispositivo_id = :d AND activa"),
                {"d": lectura.dispositivo_id},
            ).scalar()
            if unidad_id is None:
                return DESCONOCIDO
            nuevo_id = con.execute(
                text(
                    "INSERT INTO posicion (unidad_id, lat, lon, velocidad, fecha_hora_gps, fecha_hora_recibida) "
                    "VALUES (:u, :lat, :lon, :vel, :fgps, now()) "
                    "ON CONFLICT (unidad_id, fecha_hora_gps) DO NOTHING RETURNING id"
                ),
                {
                    "u": unidad_id,
                    "lat": lectura.lat,
                    "lon": lectura.lon,
                    "vel": lectura.velocidad_kmh,
                    "fgps": lectura.fecha_hora,
                },
            ).scalar()
            return GUARDADA if nuevo_id is not None else DUPLICADA


def obtener_almacen() -> AlmacenPosiciones:
    return AlmacenSQL()


def _guardar(almacen: AlmacenPosiciones, lectura: Lectura) -> str:
    resultado = almacen.guardar(lectura)
    if resultado == DESCONOCIDO:
        # Se responde 200 igual: si no, el teléfono reintenta para siempre esa posición.
        log.warning("Dispositivo sin unidad activa: %s", lectura.dispositivo_id)
    return resultado


@router.api_route("/api/osmand", methods=["GET", "POST"], response_class=PlainTextResponse)
async def recibir_osmand(request: Request, almacen: AlmacenPosiciones = Depends(obtener_almacen)):
    parametros = dict(request.query_params)
    cuerpo_json = None
    if request.method == "POST":
        tipo = request.headers.get("content-type", "")
        if "application/json" in tipo:
            try:
                cuerpo_json = await request.json()
            except ValueError:
                raise HTTPException(status_code=400, detail="JSON inválido")
        elif "form" in tipo:
            formulario = await request.form()
            parametros.update({clave: str(valor) for clave, valor in formulario.items()})
        else:
            crudo = await request.body()
            if crudo.strip():
                try:
                    cuerpo_json = json.loads(crudo)
                except ValueError:
                    pass  # sin cuerpo útil: se usan solo los parámetros de la URL
    try:
        lecturas = leer_mensaje(parametros, cuerpo_json)
    except FormatoInvalido as error:
        raise HTTPException(status_code=400, detail=str(error))
    for lectura in lecturas:
        await run_in_threadpool(_guardar, almacen, lectura)
    return "OK"


class PosicionEntrada(BaseModel):
    dispositivo_id: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    fecha_hora: datetime  # sin zona se toma como hora de Ciudad de México
    velocidad: Optional[float] = Field(default=None, ge=0)  # km/h


@router.post("/api/posiciones")
def recibir_posicion(entrada: PosicionEntrada, almacen: AlmacenPosiciones = Depends(obtener_almacen)):
    fecha = entrada.fecha_hora
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=ZONA_LOCAL)
    lectura = Lectura(
        dispositivo_id=entrada.dispositivo_id.strip(),
        lat=entrada.lat,
        lon=entrada.lon,
        fecha_hora=fecha,
        velocidad_kmh=entrada.velocidad,
    )
    return {"resultado": _guardar(almacen, lectura)}
