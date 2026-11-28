"""Lee los formatos que mandan los teléfonos (Traccar Client) y el simulador.

No depende de FastAPI ni de la base de datos, para poder probarlo solo.
Formatos aceptados en /api/osmand:
  - OsmAnd clásico (query o form): id|deviceid, lat, lon, timestamp, speed (nudos).
  - JSON nuevo de Traccar Client: {"device_id": ..., "location": {"timestamp": ISO,
    "coords": {"latitude", "longitude", "speed" (m/s)}}}; "location" también puede
    ser una lista (envío de posiciones guardadas sin red).
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ZONA_LOCAL = ZoneInfo("America/Mexico_City")
NUDOS_A_KMH = 1.852
MS_A_KMH = 3.6


class FormatoInvalido(ValueError):
    """El mensaje no trae los datos mínimos (dispositivo, lat, lon) o vienen mal."""


@dataclass(frozen=True)
class Lectura:
    dispositivo_id: str
    lat: float
    lon: float
    fecha_hora: datetime  # siempre con zona horaria
    velocidad_kmh: Optional[float] = None


def _numero(valor, campo):
    try:
        return float(valor)
    except (TypeError, ValueError):
        raise FormatoInvalido(f"'{campo}' no es un número: {valor!r}")


def _coordenadas(lat, lon):
    lat, lon = _numero(lat, "lat"), _numero(lon, "lon")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise FormatoInvalido(f"coordenadas fuera de rango: {lat}, {lon}")
    return lat, lon


def leer_fecha(valor, zona_si_no_trae=timezone.utc) -> datetime:
    """Segundos o milisegundos desde 1970, ISO 8601 o 'aaaa-mm-dd hh:mm:ss'.

    Sin valor se usa la hora actual. Si el texto no trae zona, se usa `zona_si_no_trae`
    (UTC para Traccar, como hace el servidor oficial de Traccar).
    """
    if valor is None or valor == "":
        return datetime.now(timezone.utc)
    texto = str(valor).strip()
    try:
        numero = float(texto)
    except ValueError:
        numero = None
    if numero is not None:
        segundos = numero / 1000 if numero > 1e11 else numero
        return datetime.fromtimestamp(segundos, tz=timezone.utc)
    try:
        fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        raise FormatoInvalido(f"fecha no reconocida: {valor!r}")
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=zona_si_no_trae)
    return fecha


def _velocidad(valor, factor) -> Optional[float]:
    if valor is None or valor == "":
        return None
    v = _numero(valor, "speed")
    return None if v < 0 else round(v * factor, 2)  # -1 = "no disponible" en los teléfonos


def leer_osmand(parametros: dict) -> Lectura:
    """Formato OsmAnd clásico: mismos nombres en query string o en form."""
    dispositivo = parametros.get("id") or parametros.get("deviceid")
    if not dispositivo:
        raise FormatoInvalido("falta 'id' o 'deviceid'")
    if parametros.get("lat") is not None and parametros.get("lon") is not None:
        lat, lon = _coordenadas(parametros["lat"], parametros["lon"])
    elif parametros.get("location"):
        partes = str(parametros["location"]).split(",")
        if len(partes) != 2:
            raise FormatoInvalido("'location' debe ser 'lat,lon'")
        lat, lon = _coordenadas(*partes)
    else:
        raise FormatoInvalido("faltan 'lat' y 'lon'")
    # TODO confirmar con un teléfono real el primer día: Traccar manda speed en nudos.
    return Lectura(
        dispositivo_id=str(dispositivo).strip(),
        lat=lat,
        lon=lon,
        fecha_hora=leer_fecha(parametros.get("timestamp")),
        velocidad_kmh=_velocidad(parametros.get("speed"), NUDOS_A_KMH),
    )


def leer_json_traccar(cuerpo: dict) -> list[Lectura]:
    """JSON de las versiones nuevas de Traccar Client. Devuelve una o varias lecturas."""
    ubicaciones = cuerpo.get("location")
    if isinstance(ubicaciones, dict):
        ubicaciones = [ubicaciones]
    if not isinstance(ubicaciones, list) or not ubicaciones:
        raise FormatoInvalido("falta 'location'")
    lecturas = []
    for ubicacion in ubicaciones:
        if not isinstance(ubicacion, dict):
            raise FormatoInvalido("cada 'location' debe ser un objeto")
        dispositivo = cuerpo.get("device_id") or ubicacion.get("device_id")
        if not dispositivo:
            raise FormatoInvalido("falta 'device_id'")
        coords = ubicacion.get("coords") or {}
        lat, lon = _coordenadas(coords.get("latitude"), coords.get("longitude"))
        # TODO confirmar con un teléfono real el primer día: coords.speed viene en m/s.
        lecturas.append(
            Lectura(
                dispositivo_id=str(dispositivo).strip(),
                lat=lat,
                lon=lon,
                fecha_hora=leer_fecha(ubicacion.get("timestamp")),
                velocidad_kmh=_velocidad(coords.get("speed"), MS_A_KMH),
            )
        )
    return lecturas


def leer_mensaje(parametros: dict, cuerpo_json: Optional[dict]) -> list[Lectura]:
    """Decide el formato. `parametros` = query + form; `cuerpo_json` = JSON si lo hubo."""
    if isinstance(cuerpo_json, dict) and isinstance(cuerpo_json.get("location"), (dict, list)):
        return leer_json_traccar(cuerpo_json)
    combinados = dict(parametros)
    if isinstance(cuerpo_json, dict):
        combinados.update(cuerpo_json)  # JSON plano con los nombres de OsmAnd
    return [leer_osmand(combinados)]
