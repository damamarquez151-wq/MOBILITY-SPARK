"""Arma la tabla tipo Excel que recibe el frontend (CONTEXTO_IA v3, sección 6).

Sin base de datos ni FastAPI: el router lee las tablas, convierte cada checada en un
`DatoCelda` y estas funciones arman el JSON con la forma de frontend/demo/checadas_demo.json.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from .calculo import ZONA, Paso, amarillos, color_celda, texto_hora


def a_local(momento: Optional[datetime]) -> Optional[datetime]:
    """Hora de la base a hora de CDMX. PostgreSQL la regresa con zona; SQLite (pruebas) sin zona."""
    if momento is None:
        return None
    return momento.replace(tzinfo=ZONA) if momento.tzinfo is None else momento.astimezone(ZONA)


@dataclass
class DatoCelda:
    checada_id: int
    viaje_id: int
    punto: str
    hora_programada: Optional[datetime]
    hora_real: Optional[datetime]
    delta_min: Optional[int]
    amarillo_auto: bool
    color_manual: Optional[str]
    verde_aprobado: bool = False
    solicitud_pendiente: Optional[dict] = None  # {"solicitud_id", "tipo"}


def celda_json(c: DatoCelda) -> dict:
    return {
        "checada_id": c.checada_id,
        "viaje_id": c.viaje_id,
        "punto": c.punto,
        "hora_programada": texto_hora(a_local(c.hora_programada)),
        "hora_real": texto_hora(a_local(c.hora_real)),
        "delta_min": c.delta_min,
        "color": color_celda(c.amarillo_auto, c.color_manual, c.verde_aprobado),
        "solicitud_pendiente": c.solicitud_pendiente,
    }


def fila_json(viaje_id: int, eco: str, origen: str, salida: datetime, gris_aprobado: bool,
              solicitud_pendiente: Optional[dict], celdas: Iterable[DatoCelda], puntos: list) -> dict:
    """Una fila: todos los puntos del sentido; los que no le tocan al viaje van como None."""
    por_punto = {c.punto: celda_json(c) for c in celdas}
    return {
        "viaje_id": viaje_id,
        "eco": str(eco),
        "origen": origen,
        "salida": texto_hora(a_local(salida)),
        "color_viaje": "gris" if gris_aprobado else None,
        "solicitud_pendiente": solicitud_pendiente,
        "checadas": {p: por_punto.get(p) for p in puntos},
    }


def recalcular_amarillos(celdas_del_punto: Iterable[DatoCelda]) -> dict:
    """{checada_id: amarillo_auto nuevo} para TODAS las checadas de un punto (mismo sentido y jornada)."""
    celdas = list(celdas_del_punto)
    pasos = [Paso(c.checada_id, a_local(c.hora_real), c.delta_min) for c in celdas if c.hora_real is not None]
    marcadas = amarillos(pasos)
    return {c.checada_id: c.checada_id in marcadas for c in celdas}
