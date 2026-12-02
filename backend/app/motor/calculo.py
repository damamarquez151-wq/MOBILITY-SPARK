"""Motor de cálculo de checadas (CONTEXTO_IA v3, secciones 5 y 6).

Lógica pura: no usa la base de datos ni FastAPI, para poder probarla sola y contra los
Excel reales. Las direcciones (routers/checadas.py) leen la base, llaman a estas
funciones y guardan el resultado.

Reglas:
  - Hora programada = salida + minutos de `tiempo_programado` (según sentido, origen y
    franja de la salida; mañana 4:00-8:59, tarde 9:00-23:59).
  - Día de operación: 4:00 a 3:59. Una hora de 0:00 a 3:59 es del día calendario
    siguiente; una SALIDA en ese rango usa la franja de la tarde.
  - Delta = hora real − hora programada, en minutos enteros (+ tarde, − adelantado).
  - Amarillo: en un punto, comparada con la unidad que pasó justo antes y la que pasó
    justo después (orden de hora real), su delta es 3 o más mayor que el de las dos, o
    3 o más menor que el de las dos. Se necesitan las dos vecinas.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Mexico_City")
INICIO_DIA = time(4, 0)
UMBRAL_AMARILLO = 3  # minutos (confirmado por Damaris)
GRUPO_MAXIMO = 3  # hasta 3 unidades seguidas se marcan juntas; 4 o más ya es tráfico general

IDA = "Huixquilucan→Toreo"
REGRESO = "Toreo→Huixquilucan"
OTRO = "OTRO"
CODIGOS = {
    IDA: ("C", "H", "I", "BACHO", OTRO),
    REGRESO: ("NORMAL", "H", "I", "BACHO", "CEBADA", OTRO),
}
CODIGO_DEFECTO = {IDA: "C", REGRESO: "NORMAL"}
# Nombres que el Excel usaba para el mismo código.
SINONIMOS = {"SNTA": "I", "BACHILLERES": "BACHO"}


class DatoInvalido(ValueError):
    """Lo que escribió la monitorista no se puede usar (el router responde 422)."""


# ---------- Horas ----------

def leer_hora(texto: str) -> time:
    """Hora como la escribe la monitorista: HHMM o HMM (1432, 447) o H:MM / HH:MM."""
    limpio = str(texto).strip()
    if ":" in limpio:
        partes = limpio.split(":")
        if len(partes) != 2 or not all(p.isdigit() for p in partes):
            raise DatoInvalido(f"hora no válida: {texto!r}")
        horas, minutos = int(partes[0]), int(partes[1])
    else:
        if not limpio.isdigit() or not 3 <= len(limpio) <= 4:
            raise DatoInvalido(f"hora no válida: {texto!r} (escribe como en el Excel: 447 o 1432)")
        horas, minutos = int(limpio[:-2]), int(limpio[-2:])
    if not (0 <= horas <= 23 and 0 <= minutos <= 59):
        raise DatoInvalido(f"hora fuera de rango: {texto!r}")
    return time(horas, minutos)


def en_jornada(fecha_operacion: date, hora: time) -> datetime:
    """Fecha y hora completas: de 0:00 a 3:59 es el día calendario siguiente."""
    dia = fecha_operacion + timedelta(days=1) if hora < INICIO_DIA else fecha_operacion
    return datetime.combine(dia, hora, tzinfo=ZONA)


def texto_hora(momento: Optional[datetime]) -> Optional[str]:
    return None if momento is None else momento.astimezone(ZONA).strftime("%H:%M")


# ---------- Códigos ----------

def normalizar_origen(sentido: str, origen: Optional[str], tipo_unidad: str = "camion") -> str:
    """Código válido para el sentido (mayúsculas, sinónimos del Excel). Combis solo en BACHO."""
    codigo = (origen or CODIGO_DEFECTO[sentido]).strip().upper()
    codigo = SINONIMOS.get(codigo, codigo)
    if codigo not in CODIGOS[sentido]:
        raise DatoInvalido(f"origen {origen!r} no válido para {sentido}: usa {', '.join(CODIGOS[sentido])}")
    if tipo_unidad == "combi" and codigo != "BACHO":
        raise DatoInvalido("las combis solo se monitorean en viajes BACHO")
    return codigo


# ---------- Hora programada ----------

@dataclass(frozen=True)
class Tiempo:
    """Una fila de `tiempo_programado` (con el nombre de la parada en lugar del id)."""
    sentido: str
    origen: str
    hora_desde: time
    hora_hasta: time  # "24:00" llega como 23:59:59
    parada: str
    minutos: int
    vigente_desde: date


def _hora_de_busqueda(salida: time) -> time:
    # Salida de 0:00 a 3:59: pertenece a la jornada anterior y usa la franja de la tarde.
    return time(23, 59) if salida < INICIO_DIA else salida


def minutos_por_parada(tiempos: Iterable[Tiempo], sentido: str, origen: str, salida: time, fecha: date) -> dict:
    """{parada: minutos} vigentes para el viaje. Vacío para OTRO o fuera de franja (p. ej. CEBADA después de las 5:52)."""
    if origen == OTRO:
        return {}
    hora = _hora_de_busqueda(salida)
    candidatos = [
        t for t in tiempos
        if t.sentido == sentido and t.origen == origen and t.vigente_desde <= fecha
        and t.hora_desde <= hora < t.hora_hasta
    ]
    if not candidatos:
        return {}
    vigente = max(t.vigente_desde for t in candidatos)
    return {t.parada: t.minutos for t in candidatos if t.vigente_desde == vigente}


def horas_programadas(fecha_operacion: date, salida: time, minutos: dict) -> dict:
    """{parada: datetime} = salida + minutos."""
    inicio = en_jornada(fecha_operacion, salida)
    return {parada: inicio + timedelta(minutes=m) for parada, m in minutos.items()}


def delta_min(hora_real: Optional[datetime], hora_programada: Optional[datetime]) -> Optional[int]:
    if hora_real is None or hora_programada is None:
        return None
    return round((hora_real - hora_programada).total_seconds() / 60)


# ---------- Amarillo ----------

@dataclass(frozen=True)
class Paso:
    """Una checada con hora real en un punto: lo que necesita la regla del amarillo."""
    checada_id: int
    hora_real: datetime
    delta: Optional[int]


def amarillos(pasos: Iterable[Paso]) -> set:
    """ids de checadas que van en amarillo automático en UN punto (mismo sentido y jornada).

    Se ordenan las unidades por hora real y se buscan grupos de 1 a GRUPO_MAXIMO unidades seguidas,
    comparadas con las dos de las orillas (la de antes del grupo y la de después):
    - Por arriba: TODAS van 3 min o más MÁS TARDE que las dos orillas. Ej. +1, +5, +5, +1 → los dos +5.
    - Por abajo: TODAS van 3 min o más MÁS TEMPRANO que las dos orillas y van adelantadas (delta < 0):
      una unidad a su tiempo (0, +1…) no se pinta porque las de los costados vayan tarde.
    Un grupo de 4 o más ya es tráfico general y no se marca (Damaris, 2 dic).
    """
    con_delta = sorted((p for p in pasos if p.delta is not None), key=lambda p: (p.hora_real, p.checada_id))
    marcadas = set()
    for inicio in range(1, len(con_delta) - 1):
        for largo in range(1, GRUPO_MAXIMO + 1):
            fin = inicio + largo  # la orilla de después
            if fin >= len(con_delta):
                break
            antes, despues = con_delta[inicio - 1].delta, con_delta[fin].delta
            grupo = con_delta[inicio:fin]
            arriba = all(p.delta - antes >= UMBRAL_AMARILLO and p.delta - despues >= UMBRAL_AMARILLO for p in grupo)
            abajo = all(p.delta < 0 and antes - p.delta >= UMBRAL_AMARILLO and despues - p.delta >= UMBRAL_AMARILLO
                        for p in grupo)
            if arriba or abajo:
                marcadas.update(p.checada_id for p in grupo)
    return marcadas


# ---------- Color mostrado ----------

def color_celda(amarillo_auto: bool, color_manual: Optional[str], verde_aprobado: bool) -> Optional[str]:
    """Color de fondo de una celda (el gris del viaje va aparte, en `color_viaje`)."""
    if verde_aprobado:
        return "verde"
    if color_manual == "amarillo":
        return "amarillo"
    if color_manual == "sin_color":
        return None
    return "amarillo" if amarillo_auto else None
