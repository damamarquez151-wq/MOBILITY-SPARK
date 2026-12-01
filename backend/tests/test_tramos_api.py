"""Pruebas de GET /api/tramos (base en memoria; fixtures en conftest.py). El reloj está a las 15:00.

Ida C en la tarde: ELEKTRA +8, EDAYO +15, MIRADOR +23, ARCOS +26, BACHO +30, OFICINA +36, MAQUINAS +42, CANOA +44.
Regreso NORMAL en la tarde: CALLE 3 +8, L. LINDA +18, …
"""
from backend.app.routers import pronostico
from backend.tests.conftest import nuevo_viaje, poner_hora


def _tramos(c, base, **params):
    return c.get("/api/tramos", params={"jornada_id": base["jornada"], **params})


def _tramo(datos, sentido, desde):
    s = next(x for x in datos["sentidos"] if x["sentido"] == sentido)
    return next(t for t in s["tramos"] if t["desde"] == desde)


IDA, REGRESO = "Huixquilucan→Toreo", "Toreo→Huixquilucan"


def test_forma_sin_viajes(como, base):
    r = _tramos(como(), base)
    assert r.status_code == 200
    datos = r.json()
    assert datos["generado_a_las"] == "15:00" and datos["umbrales_min"] == {"normal": 2, "trafico": 5}
    assert 0 < datos["error_promedio_min"] < 3  # el de la IA, para el texto de "¿De dónde sale?"
    por_nombre = {x["sentido"]: x for x in datos["sentidos"]}
    ida, reg = por_nombre[IDA], por_nombre[REGRESO]
    assert ida["puntos"][0] == "ELEKTRA" and len(ida["tramos"]) == 7
    assert reg["puntos"][0] == "CALLE 3" and len(reg["tramos"]) == 6
    t = _tramo(datos, IDA, "ARCOS")
    assert t["hasta"] == "BACHO" and t["minutos_programados"] == 4
    assert t["ahora"] == {"minutos": None, "extra_min": None, "estado": "sin_datos", "unidades": 0}
    assert t["proxima_hora"]["estado"] == "sin_datos"
    assert _tramo(datos, REGRESO, "CALLE 3")["minutos_programados"] == 10


def test_ahora_con_horas_capturadas(como, base):
    c = como()
    # Tres unidades hicieron ARCOS → BACHO en 10 min (programado 4): +6 → tráfico.
    for salida, arcos, bacho in (("14:00", "1426", "1436"), ("14:05", "1431", "1441"), ("14:10", "1436", "1446")):
        fila = nuevo_viaje(c, base, salida).json()
        poner_hora(c, fila["checadas"]["ARCOS"]["checada_id"], arcos)
        poner_hora(c, fila["checadas"]["BACHO"]["checada_id"], bacho)
    # Una anterior que fue a tiempo: ya no es de las últimas 3.
    vieja = nuevo_viaje(c, base, "13:55").json()
    poner_hora(c, vieja["checadas"]["ARCOS"]["checada_id"], "1421")
    poner_hora(c, vieja["checadas"]["BACHO"]["checada_id"], "1425")
    t = _tramo(_tramos(c, base).json(), IDA, "ARCOS")
    assert t["ahora"] == {"minutos": 10, "extra_min": 6, "estado": "trafico", "unidades": 3}


def test_proxima_hora_sale_del_pronostico(como, base):
    c = como()
    fila = nuevo_viaje(c, base, "14:40").json()
    poner_hora(c, fila["checadas"]["ELEKTRA"]["checada_id"], "1458")  # +10
    pron = {p["punto"]: p["delta_pronosticado"]
            for p in c.get("/api/pronostico", params={"jornada_id": base["jornada"]}).json()["pronosticos"]}
    datos = _tramos(c, base).json()
    elektra, edayo = _tramo(datos, IDA, "ELEKTRA"), _tramo(datos, IDA, "EDAYO")
    assert elektra["proxima_hora"]["extra_min"] == pron["EDAYO"] - 10 and elektra["proxima_hora"]["unidades"] == 1
    assert edayo["proxima_hora"]["extra_min"] == pron["MIRADOR"] - pron["EDAYO"]
    assert elektra["ahora"]["estado"] == "sin_datos"  # nadie ha terminado ese tramo todavía


def test_por_sentido_y_acceso(como, base, monkeypatch):
    solo = _tramos(como(), base, sentido_id=base["regreso"]).json()["sentidos"]
    assert [s["sentido"] for s in solo] == [REGRESO]
    assert _tramos(como(), base, sentido_id=999).status_code == 404
    assert _tramos(como("jefe"), base).status_code == 200
    assert _tramos(como("jefe2"), base).status_code == 403
    assert como().get("/api/tramos", params={"jornada_id": 999}).status_code == 404

    def falta():
        raise OSError("no existe")
    monkeypatch.setattr(pronostico, "modelo", falta)
    assert _tramos(como(), base).status_code == 503
