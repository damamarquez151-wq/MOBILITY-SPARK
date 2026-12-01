"""Pruebas de GET /api/pronostico (base en memoria; fixtures en conftest.py). El reloj está a las 15:00.

Ida C en la tarde: ELEKTRA +8, EDAYO +15, MIRADOR +23, ARCOS +26, BACHO +30, OFICINA +36, MAQUINAS +42, CANOA +44.
"""
from backend.app.routers import pronostico
from backend.tests.conftest import nuevo_viaje, poner_hora


def _pronostico(c, base, **params):
    return c.get("/api/pronostico", params={"jornada_id": base["jornada"], **params})


def _de(resp, viaje_id):
    return {p["punto"]: p for p in resp.json()["pronosticos"] if p["viaje_id"] == viaje_id}


def test_sin_viajes_no_hay_pronosticos(como, base):
    r = _pronostico(como(), base)
    assert r.status_code == 200
    datos = r.json()
    assert datos["pronosticos"] == [] and datos["generado_a_las"] == "15:00"
    assert 0 < datos["error_promedio_min"] < 10


def test_desde_la_ultima_checada(como, base):
    c = como()
    fila = nuevo_viaje(c, base, "14:40", eco="39").json()
    poner_hora(c, fila["checadas"]["ELEKTRA"]["checada_id"], "1458")  # programada 14:48 → +10
    puntos = _de(_pronostico(c, base), fila["viaje_id"])
    assert list(puntos) == ["EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"]
    canoa = puntos["CANOA"]
    assert canoa["eco"] == "39" and canoa["basado_en"] == "ultima_checada" and canoa["salida"] == "14:40"
    assert canoa["hora_programada"] == "15:24" and canoa["delta_pronosticado"] >= 5  # venía 10 min tarde
    h, m = map(int, canoa["hora_programada"].split(":"))
    total = h * 60 + m + canoa["delta_pronosticado"]
    assert canoa["hora_pronosticada"] == f"{total // 60:02d}:{total % 60:02d}"
    assert canoa["checada_id"] == fila["checadas"]["CANOA"]["checada_id"]


def test_mas_tarde_en_el_ultimo_punto_mas_tarde_el_pronostico(como, base):
    c = como()
    a = nuevo_viaje(c, base, "14:40", eco="39").json()
    b = nuevo_viaje(c, base, "14:42", eco="264").json()
    poner_hora(c, a["checadas"]["ELEKTRA"]["checada_id"], "1449")  # +1
    poner_hora(c, b["checadas"]["ELEKTRA"]["checada_id"], "1505")  # +15
    r = _pronostico(c, base)
    assert _de(r, b["viaje_id"])["CANOA"]["delta_pronosticado"] > _de(r, a["viaje_id"])["CANOA"]["delta_pronosticado"]


def test_viaje_sin_capturas_y_trafico(como, base):
    c = como()
    sin = nuevo_viaje(c, base, "14:55", eco="106").json()
    antes = _de(_pronostico(c, base), sin["viaje_id"])
    assert len(antes) == 8 and antes["ELEKTRA"]["basado_en"] == "sin_checadas"
    # Una unidad de adelante tardó 10 min de más entre MAQUINAS y CANOA hace un rato: ese tramo sube.
    adelante = nuevo_viaje(c, base, "13:50", eco="72").json()
    poner_hora(c, adelante["checadas"]["MAQUINAS"]["checada_id"], "1432")  # programada 14:32 → 0
    poner_hora(c, adelante["checadas"]["CANOA"]["checada_id"], "1444")     # programada 14:34 → +10
    despues = _de(_pronostico(c, base), sin["viaje_id"])
    assert despues["CANOA"]["delta_pronosticado"] >= antes["CANOA"]["delta_pronosticado"] + 5
    assert despues["MAQUINAS"]["delta_pronosticado"] == antes["MAQUINAS"]["delta_pronosticado"]


def test_quien_viene_tarde_sigue_tarde(como, base):
    # Lo que encontró Lili: con ELEKTRA +10, el pronóstico no puede "recuperar" 5 min en un tramo.
    c = como()
    fila = nuevo_viaje(c, base, "14:40", eco="39").json()
    poner_hora(c, fila["checadas"]["ELEKTRA"]["checada_id"], "1458")  # +10
    puntos = _de(_pronostico(c, base), fila["viaje_id"])
    assert puntos["EDAYO"]["delta_pronosticado"] >= 9


def test_que_viajes_entran(como, base):
    c = como()
    lejos = nuevo_viaje(c, base, "16:30", eco="39").json()       # sale en más de una hora
    viejo = nuevo_viaje(c, base, "11:00", eco="264").json()      # todo programado antes de las 14:30
    otro = nuevo_viaje(c, base, "14:50", eco="106", origen="OTRO").json()
    terminado = nuevo_viaje(c, base, "14:00", eco="72").json()
    poner_hora(c, terminado["checadas"]["CANOA"]["checada_id"], "1446")
    proximo = nuevo_viaje(c, base, "15:45", eco="85").json()      # sale en 45 min: sí entra
    ids = {p["viaje_id"] for p in _pronostico(c, base).json()["pronosticos"]}
    assert ids == {proximo["viaje_id"]}
    assert not ids & {lejos["viaje_id"], viejo["viaje_id"], otro["viaje_id"], terminado["viaje_id"]}


def test_por_sentido(como, base):
    c = como()
    ida = nuevo_viaje(c, base, "14:50", eco="39").json()
    reg = nuevo_viaje(c, base, "14:50", sentido="regreso", eco="264").json()
    solo_regreso = _pronostico(c, base, sentido_id=base["regreso"]).json()["pronosticos"]
    assert {p["viaje_id"] for p in solo_regreso} == {reg["viaje_id"]}
    assert solo_regreso[0]["punto"] == "CALLE 3" and solo_regreso[0]["sentido"] == "Toreo→Huixquilucan"
    assert {p["viaje_id"] for p in _pronostico(c, base).json()["pronosticos"]} == {ida["viaje_id"], reg["viaje_id"]}
    assert _pronostico(c, base, sentido_id=999).status_code == 404


def test_acceso(como, base):
    assert _pronostico(como("jefe"), base).status_code == 200
    assert _pronostico(como("admin"), base).status_code == 200
    assert _pronostico(como("jefe2"), base).status_code == 403  # no autorizado ese día
    assert como().get("/api/pronostico", params={"jornada_id": 999}).status_code == 404


def test_sin_modelo_responde_503(como, base, monkeypatch):
    def falta():
        raise OSError("no existe")
    monkeypatch.setattr(pronostico, "modelo", falta)
    r = _pronostico(como(), base)
    assert r.status_code == 503 and "pronóstico" in r.json()["detail"]
