"""Pruebas de /api/osmand y /api/posiciones con un almacén en memoria (sin Supabase)."""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.routers.ingesta import DESCONOCIDO, DUPLICADA, GUARDADA, obtener_almacen

LAT, LON = "19.360911", "-99.349567"  # ELEKTRA


class AlmacenMemoria:
    """Imita la base: solo conoce el dispositivo 'tel-07' y no repite (dispositivo, fecha)."""

    def __init__(self):
        self.posiciones = []

    def guardar(self, lectura):
        if lectura.dispositivo_id != "tel-07":
            return DESCONOCIDO
        if any((p.dispositivo_id, p.fecha_hora) == (lectura.dispositivo_id, lectura.fecha_hora) for p in self.posiciones):
            return DUPLICADA
        self.posiciones.append(lectura)
        return GUARDADA


@pytest.fixture
def almacen():
    memoria = AlmacenMemoria()
    app.dependency_overrides[obtener_almacen] = lambda: memoria
    yield memoria
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(almacen):
    return TestClient(app)


def test_salud(cliente):
    assert cliente.get("/api/salud").json() == {"estado": "ok"}


def test_osmand_get_con_query(cliente, almacen):
    r = cliente.get("/api/osmand", params={"id": "tel-07", "lat": LAT, "lon": LON, "timestamp": "1795820536"})
    assert r.status_code == 200 and r.text == "OK"
    assert len(almacen.posiciones) == 1


def test_osmand_post_con_query_sin_cuerpo(cliente, almacen):
    r = cliente.post(f"/api/osmand?id=tel-07&lat={LAT}&lon={LON}&timestamp=1795820536")
    assert r.status_code == 200 and len(almacen.posiciones) == 1


def test_osmand_post_form(cliente, almacen):
    r = cliente.post("/api/osmand", data={"id": "tel-07", "lat": LAT, "lon": LON, "timestamp": "1795820536"})
    assert r.status_code == 200 and len(almacen.posiciones) == 1


def test_osmand_post_json_nuevo(cliente, almacen):
    cuerpo = {
        "device_id": "tel-07",
        "location": {"timestamp": "2026-11-27T23:05:00Z", "coords": {"latitude": 19.36, "longitude": -99.34, "speed": 5}},
    }
    r = cliente.post("/api/osmand", json=cuerpo)
    assert r.status_code == 200 and almacen.posiciones[0].velocidad_kmh == 18.0


def test_reenvio_de_la_misma_posicion_no_duplica(cliente, almacen):
    params = {"id": "tel-07", "lat": LAT, "lon": LON, "timestamp": "1795820536"}
    cliente.get("/api/osmand", params=params)
    r = cliente.get("/api/osmand", params=params)
    assert r.status_code == 200 and len(almacen.posiciones) == 1


def test_dispositivo_desconocido_responde_200_sin_guardar(cliente, almacen):
    r = cliente.get("/api/osmand", params={"id": "otro", "lat": LAT, "lon": LON})
    assert r.status_code == 200 and almacen.posiciones == []


def test_osmand_invalido_responde_400(cliente):
    assert cliente.get("/api/osmand", params={"id": "tel-07"}).status_code == 400
    assert cliente.post("/api/osmand", content=b"{roto", headers={"content-type": "application/json"}).status_code == 400


def test_posiciones_del_simulador(cliente, almacen):
    r = cliente.post(
        "/api/posiciones",
        json={"dispositivo_id": "tel-07", "lat": 19.36, "lon": -99.34, "fecha_hora": "2026-11-27T17:05:00", "velocidad": 30},
    )
    assert r.json() == {"resultado": "guardada"}
    guardada = almacen.posiciones[0]
    assert guardada.fecha_hora.isoformat() == "2026-11-27T17:05:00-06:00"  # sin zona = hora de CDMX
    assert guardada.velocidad_kmh == 30


def test_posiciones_valida_rangos(cliente):
    r = cliente.post("/api/posiciones", json={"dispositivo_id": "tel-07", "lat": 95, "lon": -99.34, "fecha_hora": "2026-11-27T17:05:00"})
    assert r.status_code == 422
