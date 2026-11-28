"""Pruebas del lector de formatos de Traccar Client (sin base de datos ni servidor)."""
from datetime import datetime, timezone

import pytest

from backend.app.formatos_gps import FormatoInvalido, leer_fecha, leer_mensaje

# Un punto real de la ruta: ELEKTRA (datos/paradas.csv)
LAT, LON = "19.360911", "-99.349567"


def test_osmand_query_clasico():
    [l] = leer_mensaje({"id": "tel-07", "lat": LAT, "lon": LON, "timestamp": "1795820536", "speed": "10"}, None)
    assert l.dispositivo_id == "tel-07"
    assert (l.lat, l.lon) == (19.360911, -99.349567)
    assert l.fecha_hora == datetime.fromtimestamp(1795820536, tz=timezone.utc)
    assert l.velocidad_kmh == 18.52  # 10 nudos


def test_osmand_acepta_deviceid_y_location():
    [l] = leer_mensaje({"deviceid": "tel-07", "location": f"{LAT},{LON}"}, None)
    assert l.dispositivo_id == "tel-07" and l.lat == 19.360911


def test_json_nuevo_de_traccar():
    cuerpo = {
        "device_id": "tel-07",
        "location": {
            "timestamp": "2026-11-27T23:05:00.000Z",
            "coords": {"latitude": 19.360911, "longitude": -99.349567, "speed": 10, "accuracy": 5},
            "is_moving": True,
        },
    }
    [l] = leer_mensaje({}, cuerpo)
    assert l.fecha_hora == datetime(2026, 11, 27, 23, 5, tzinfo=timezone.utc)
    assert l.velocidad_kmh == 36.0  # 10 m/s


def test_json_con_varias_posiciones_guardadas_sin_red():
    puntos = [
        {"timestamp": "2026-11-27T23:05:00Z", "coords": {"latitude": 19.36, "longitude": -99.34}},
        {"timestamp": "2026-11-27T23:05:10Z", "coords": {"latitude": 19.37, "longitude": -99.34}},
    ]
    lecturas = leer_mensaje({}, {"device_id": "tel-07", "location": puntos})
    assert [l.lat for l in lecturas] == [19.36, 19.37]


def test_json_plano_con_nombres_de_osmand():
    [l] = leer_mensaje({}, {"id": "tel-07", "lat": 19.36, "lon": -99.34})
    assert l.dispositivo_id == "tel-07"


def test_velocidad_negativa_es_desconocida():
    [l] = leer_mensaje({"id": "x", "lat": LAT, "lon": LON, "speed": "-1"}, None)
    assert l.velocidad_kmh is None


@pytest.mark.parametrize(
    "valor, esperado",
    [
        ("1795820536", datetime.fromtimestamp(1795820536, tz=timezone.utc)),
        ("1795820536000", datetime.fromtimestamp(1795820536, tz=timezone.utc)),
        ("2026-11-27T23:05:00Z", datetime(2026, 11, 27, 23, 5, tzinfo=timezone.utc)),
        ("2026-11-27 23:05:00", datetime(2026, 11, 27, 23, 5, tzinfo=timezone.utc)),
    ],
)
def test_formatos_de_fecha(valor, esperado):
    assert leer_fecha(valor) == esperado


@pytest.mark.parametrize(
    "parametros",
    [
        {"lat": LAT, "lon": LON},  # sin dispositivo
        {"id": "x"},  # sin coordenadas
        {"id": "x", "lat": "abc", "lon": LON},  # lat no numérica
        {"id": "x", "lat": "95", "lon": LON},  # fuera de rango
        {"id": "x", "lat": LAT, "lon": LON, "timestamp": "ayer"},  # fecha rara
    ],
)
def test_mensajes_invalidos(parametros):
    with pytest.raises(FormatoInvalido):
        leer_mensaje(parametros, None)
