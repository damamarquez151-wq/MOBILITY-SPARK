"""Pronóstico de retraso por punto de control (nivel 3, Jesús).

Para cada viaje en curso pronostica la diferencia (real − programada, en minutos) que tendrá en los
puntos que todavía no se capturan. Es una regresión lineal entrenada con las checadas reales de
noviembre (ia/entrenar_pronostico.py, con scikit-learn); aquí solo se leen sus coeficientes del JSON,
así el servidor no necesita scikit-learn.

Con qué pronostica (los "rasgos"):
- delta_ultimo: la diferencia en el último punto capturado de ese viaje (0 si no tiene ninguno).
- pasos: cuántos puntos faltan desde ese último punto hasta el que se pronostica.
- trafico: promedio de la diferencia de las últimas 3 unidades que pasaron por ese punto en los
  últimos 45 minutos (cómo está la calle ahorita).
- tarde: si la salida es de la franja de la tarde (9:00–3:59).
- el punto y el sentido.

Este mismo archivo lo usa el entrenamiento, así los rasgos se calculan igual al entrenar y al pronosticar.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

VENTANA_TRAFICO_MIN = 45
UNIDADES_TRAFICO = 3
ARCHIVO_MODELO = Path(__file__).resolve().parents[3] / "ia" / "pronostico_coeficientes.json"


@dataclass(frozen=True)
class Situacion:
    """Lo que se sabe de un viaje al pronosticar un punto."""
    sentido: str
    punto: str
    tarde: bool
    delta_ultimo: Optional[int]  # None = el viaje aún no tiene ninguna hora capturada
    pasos: int                   # 1 = el siguiente punto
    trafico: Optional[float]     # None = nadie ha pasado por ese punto en la ventana


def rasgos(s: Situacion) -> dict:
    tiene = s.delta_ultimo is not None
    d = float(s.delta_ultimo or 0)
    t = s.trafico
    return {
        "delta_ultimo": d,
        "tiene_dato": float(tiene),
        "delta_x_pasos": d * s.pasos,
        "pasos": float(s.pasos),
        "trafico": float(t or 0),
        "sin_trafico": float(t is None),
        "trafico_sin_dato": float(t or 0) * (not tiene),
        "tarde": float(s.tarde),
        f"punto:{s.sentido}:{s.punto}": 1.0,
    }


def nombres_rasgos(puntos_por_sentido: dict) -> list:
    """Las columnas del modelo, en orden fijo (para entrenar)."""
    base = ["delta_ultimo", "tiene_dato", "delta_x_pasos", "pasos", "trafico", "sin_trafico", "trafico_sin_dato", "tarde"]
    return base + [f"punto:{s}:{p}" for s, puntos in puntos_por_sentido.items() for p in puntos]


def trafico(pasadas: Iterable, ahora: Any, ventana: Any) -> Optional[float]:
    """Promedio de la diferencia de las últimas unidades que pasaron por el punto antes de `ahora`.

    `pasadas` = [(hora_real, delta_min)]; `ventana` es del mismo tipo que la resta de horas
    (timedelta con datetimes, minutos con números).
    """
    recientes = sorted((h, d) for h, d in pasadas if ahora - ventana <= h < ahora)[-UNIDADES_TRAFICO:]
    if not recientes:
        return None
    return sum(d for _, d in recientes) / len(recientes)


def pendientes(puntos: list, capturas: dict, por_capturar: Iterable) -> list:
    """Qué puntos pronosticar en un viaje y desde dónde.

    `puntos`: puntos de control del sentido en orden de ruta. `capturas`: {punto: delta} de lo ya capturado.
    `por_capturar`: puntos del viaje sin hora real (y con hora programada).
    Regresa [(punto, delta_ultimo, pasos)] solo para los puntos DESPUÉS del último capturado.
    """
    hechos = [i for i, p in enumerate(puntos) if p in capturas]
    ultimo = max(hechos) if hechos else -1
    delta = capturas[puntos[ultimo]] if hechos else None
    faltan = set(por_capturar)
    return [(p, delta, i - ultimo) for i, p in enumerate(puntos) if i > ultimo and p in faltan]


@dataclass
class Modelo:
    intercepto: float
    coeficientes: dict
    info: dict = field(default_factory=dict)

    @classmethod
    def desde_dict(cls, datos: dict) -> "Modelo":
        return cls(float(datos["intercepto"]), {k: float(v) for k, v in datos["coeficientes"].items()},
                   {k: v for k, v in datos.items() if k not in ("intercepto", "coeficientes")})

    @classmethod
    def cargar(cls, archivo: Path = ARCHIVO_MODELO) -> "Modelo":
        return cls.desde_dict(json.loads(Path(archivo).read_text(encoding="utf-8")))

    def predecir(self, s: Situacion) -> int:
        """Minutos de diferencia pronosticados (+ tarde, − adelantado), redondeados."""
        valor = self.intercepto + sum(self.coeficientes.get(k, 0.0) * v for k, v in rasgos(s).items())
        return int(round(valor))
