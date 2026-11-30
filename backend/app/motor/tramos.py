"""Estado de cada tramo de la ruta (entre dos puntos de control seguidos), para la pantalla "Estado de la ruta".

El "extra" de un tramo para una unidad es cuánto tiempo de más (o de menos) hizo ENTRE esos dos puntos
contra lo programado: diferencia en el punto final − diferencia en el punto inicial.

- Ahora: con horas REALES capturadas; las últimas 3 unidades que terminaron el tramo en los últimos 45 min.
- Próxima hora (IA): con el PRONÓSTICO (motor/pronostico.py) de las unidades en camino que van a terminar
  el tramo en la próxima hora. El punto inicial puede ser real (ya capturado) o pronosticado.

Estados: libre (extra < 2 min), normal (2 a 4), trafico (5 o más), sin_datos (ninguna unidad).
"""
from dataclasses import dataclass
from typing import Any, Optional

UMBRAL_NORMAL = 2
UMBRAL_TRAFICO = 5
VENTANA_AHORA_MIN = 45
UNIDADES_AHORA = 3
HORIZONTE_MIN = 60


@dataclass(frozen=True)
class Paso:
    """Una unidad en un punto: cuándo pasó (o se pronostica que pase) y con qué diferencia."""
    momento: Any          # datetime (servidor) o minutos (pruebas)
    delta: int
    pronostico: bool = False


def estado(extra: Optional[float]) -> str:
    if extra is None:
        return "sin_datos"
    if extra >= UMBRAL_TRAFICO:
        return "trafico"
    if extra >= UMBRAL_NORMAL:
        return "normal"
    return "libre"


def extras_ahora(viajes: dict, desde: str, hasta: str, ahora: Any, ventana: Any) -> list:
    """Extras de las últimas unidades que terminaron el tramo (horas reales) dentro de la ventana."""
    hechos = []
    for pasos in viajes.values():
        a, b = pasos.get(desde), pasos.get(hasta)
        if a and b and not a.pronostico and not b.pronostico and ahora - ventana <= b.momento <= ahora:
            hechos.append((b.momento, b.delta - a.delta))
    hechos.sort(key=lambda x: x[0])
    return [e for _, e in hechos[-UNIDADES_AHORA:]]


def extras_proximos(viajes: dict, desde: str, hasta: str, ahora: Any, horizonte: Any) -> list:
    """Extras pronosticados de las unidades que van a terminar el tramo de aquí al horizonte.

    Sin límite hacia atrás: si el pronóstico ya "pasó" pero la hora no se ha capturado, la unidad sigue en
    camino (los viajes viejos sin capturar ya los descarta el pronóstico).
    """
    extras = []
    for pasos in viajes.values():
        a, b = pasos.get(desde), pasos.get(hasta)
        if a and b and b.pronostico and b.momento <= ahora + horizonte:
            extras.append(b.delta - a.delta)
    return extras


def resumen(extras: list, minutos_programados: Optional[int]) -> dict:
    """{minutos, extra_min, estado, unidades} de un tramo en una vista."""
    if not extras:
        return {"minutos": None, "extra_min": None, "estado": "sin_datos", "unidades": 0}
    extra = round(sum(extras) / len(extras))
    minutos = None if minutos_programados is None else max(0, minutos_programados + extra)
    return {"minutos": minutos, "extra_min": extra, "estado": estado(extra), "unidades": len(extras)}
