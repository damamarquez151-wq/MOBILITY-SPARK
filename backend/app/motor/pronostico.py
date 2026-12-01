"""Pronóstico de retraso por punto de control (nivel 3, Jesús). Versión 2: por tramos.

Para cada viaje en curso pronostica la diferencia (real − programada, en minutos) que tendrá en los
puntos que todavía no se capturan.

Cómo (lo que muestran los Excels de Damaris): una unidad NO recupera el retraso que trae. Al siguiente
punto llega en promedio con ~1 min más, venga a tiempo o 10 min tarde. Por eso:

    diferencia en un punto = diferencia en el último punto capturado
                             + lo que se pronostica que se tarde de más en cada tramo hasta ahí

- Lo de más en un tramo (A → B) sale de una regresión lineal con: el tramo (cada uno tiene su costumbre),
  la franja, y cuánto de más se tardaron en ese tramo las últimas 3 unidades en los últimos 45 min
  (el tráfico de ahorita).
- Si el viaje aún no tiene ninguna hora, la diferencia en su primer punto sale de otra regresión con: el
  punto, la franja y la diferencia de las últimas 3 unidades que pasaron por ese punto.

Ambas se entrenan en ia/entrenar_pronostico.py (scikit-learn); aquí solo se leen sus coeficientes del JSON.
Este mismo archivo lo usa el entrenamiento, así los rasgos se calculan igual al entrenar y al pronosticar.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

VENTANA_TRAFICO_MIN = 45
UNIDADES_TRAFICO = 3
ARCHIVO_MODELO = Path(__file__).resolve().parents[3] / "ia" / "pronostico_coeficientes.json"


def rasgos_tramo(sentido: str, desde: str, hasta: str, tarde: bool, reciente: Optional[float]) -> dict:
    """Rasgos para lo de más en un tramo. `reciente` = promedio de lo de más de las últimas unidades."""
    return {
        f"tramo:{sentido}:{desde}>{hasta}": 1.0,
        "tarde": float(tarde),
        "reciente": float(reciente or 0),
        "sin_reciente": float(reciente is None),
    }


def rasgos_inicio(sentido: str, punto: str, tarde: bool, trafico: Optional[float]) -> dict:
    """Rasgos para la diferencia en el primer punto de un viaje sin capturas."""
    return {
        f"punto:{sentido}:{punto}": 1.0,
        "tarde": float(tarde),
        "trafico": float(trafico or 0),
        "sin_trafico": float(trafico is None),
    }


def trafico(pasadas: Iterable, ahora: Any, ventana: Any) -> Optional[float]:
    """Promedio de los valores de las últimas unidades antes de `ahora` dentro de la ventana.

    `pasadas` = [(momento, valor)]: la diferencia en un punto, o lo de más en un tramo.
    `ventana` es del mismo tipo que la resta de momentos (timedelta con datetimes, minutos con números).
    """
    recientes = sorted((h, d) for h, d in pasadas if ahora - ventana <= h < ahora)[-UNIDADES_TRAFICO:]
    if not recientes:
        return None
    return sum(d for _, d in recientes) / len(recientes)


@dataclass
class Lineal:
    intercepto: float
    coeficientes: dict

    def valor(self, rasgos: dict) -> float:
        return self.intercepto + sum(self.coeficientes.get(k, 0.0) * v for k, v in rasgos.items())

    @classmethod
    def desde_dict(cls, datos: dict) -> "Lineal":
        return cls(float(datos["intercepto"]), {k: float(v) for k, v in datos["coeficientes"].items()})


@dataclass
class Modelo:
    tramo: Lineal
    inicio: Lineal
    info: dict = field(default_factory=dict)

    @classmethod
    def desde_dict(cls, datos: dict) -> "Modelo":
        return cls(Lineal.desde_dict(datos["tramo"]), Lineal.desde_dict(datos["inicio"]),
                   {k: v for k, v in datos.items() if k not in ("tramo", "inicio")})

    @classmethod
    def cargar(cls, archivo: Path = ARCHIVO_MODELO) -> "Modelo":
        return cls.desde_dict(json.loads(Path(archivo).read_text(encoding="utf-8")))

    def de_mas_en_tramo(self, sentido: str, desde: str, hasta: str, tarde: bool, reciente: Optional[float]) -> float:
        return self.tramo.valor(rasgos_tramo(sentido, desde, hasta, tarde, reciente))

    def en_primer_punto(self, sentido: str, punto: str, tarde: bool, trafico_punto: Optional[float]) -> float:
        return self.inicio.valor(rasgos_inicio(sentido, punto, tarde, trafico_punto))

    def pronosticar(self, sentido: str, puntos: list, tarde: bool, capturas: dict, faltan: Iterable,
                    reciente_tramo: Callable, trafico_punto: Callable) -> list:
        """[(punto, diferencia pronosticada, basado_en)] para los puntos de `faltan` después del último capturado.

        `puntos`: puntos de control del sentido en orden de ruta. `capturas`: {punto: diferencia real}.
        `reciente_tramo(desde, hasta)` y `trafico_punto(punto)` dan el tráfico de ahorita (o None).
        """
        faltan = set(faltan)
        hechos = [i for i, p in enumerate(puntos) if p in capturas]
        if hechos:
            inicio = max(hechos)
            delta = float(capturas[puntos[inicio]])
            basado_en = "ultima_checada"
        else:
            propios = [i for i, p in enumerate(puntos) if p in faltan]
            if not propios:
                return []
            inicio = propios[0]
            delta = self.en_primer_punto(sentido, puntos[inicio], tarde, trafico_punto(puntos[inicio]))
            basado_en = "sin_checadas"
        resultado = [] if hechos else [(puntos[inicio], int(round(delta)), basado_en)]
        for desde, hasta in zip(puntos[inicio:], puntos[inicio + 1:]):
            if not any(p in faltan for p in puntos[puntos.index(hasta):]):
                break  # ya no queda nada que pronosticar en este viaje
            delta += self.de_mas_en_tramo(sentido, desde, hasta, tarde, reciente_tramo(desde, hasta))
            if hasta in faltan:
                resultado.append((hasta, int(round(delta)), basado_en))
        return resultado
