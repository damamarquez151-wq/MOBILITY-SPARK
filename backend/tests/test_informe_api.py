"""Pruebas del informe de turno y las notas (base en memoria; fixtures en conftest.py).

El reloj está a las 15:00 (turno de la tarde). Para simular otra hora se cambia seguridad.ahora.
"""
from datetime import datetime, time

from backend.app import seguridad
from backend.app.motor.calculo import ZONA
from backend.tests.conftest import HOY, nuevo_viaje, poner_hora


def _informe(c, base, **params):
    return c.get("/api/informe", params={"jornada_id": base["jornada"], **params})


def _a_las(monkeypatch, h, m=0):
    monkeypatch.setattr(seguridad, "ahora", lambda: datetime.combine(HOY, time(h, m), tzinfo=ZONA))


def _tres_con_amarillo(c, base):
    """+1, +5, +2 en ELEKTRA: el eco 264 (salida 15:50) queda en amarillo."""
    ids = [nuevo_viaje(c, base, s, eco=e).json()["checadas"]["ELEKTRA"]["checada_id"]
           for s, e in (("15:40", "39"), ("15:50", "264"), ("16:00", "106"))]
    for checada, valor in zip(ids, ("1549", "1603", "1610")):
        poner_hora(c, checada, valor)
    return ids


def test_informe_de_la_tarde_con_amarillo_verde_gris_y_notas(como, base):
    c = como()
    ids = _tres_con_amarillo(c, base)
    fila = nuevo_viaje(c, base, "16:10", eco="72").json()
    c.post("/api/solicitudes", json={"tipo": "verde", "checada_id": ids[0], "motivo": "Choque en Arcos"})
    gris = c.post("/api/solicitudes", json={"tipo": "gris", "viaje_id": fila["viaje_id"], "motivo": "Se descompuso"}).json()
    como("jefe").patch(f"/api/solicitudes/{gris['solicitud_id']}", json={"decision": "aprobar"})
    assert c.post("/api/notas", json={"jornada_id": base["jornada"], "texto": "Eco 205 fuera de geocerca"}).status_code == 201

    inf = _informe(c, base).json()  # sin turno: el actual (15:00 → tarde)
    assert inf["turno"] == {"clave": "tarde", "nombre": "Tarde", "inicio": "11:30", "fin": "18:00"}
    assert inf["usuario"]["nombre"] == "moni"
    assert [(u["eco"], u["salida"], u["puntos"]) for u in inf["amarillo"]] == [("264", "15:50", ["ELEKTRA"])]
    assert [(v["eco"], v["punto"], v["estado"]) for v in inf["verde"]] == [("39", "ELEKTRA", "pendiente")]
    assert [(g["eco"], g["estado"]) for g in inf["gris"]] == [("72", "aprobada")]
    assert [n["texto"] for n in inf["notas"]] == ["Eco 205 fuera de geocerca"]
    assert "264 1550 (ELEKTRA)" in inf["texto_whatsapp"]


def test_amarillo_quitado_a_mano_y_verde_rechazado_no_salen(como, base):
    c = como()
    ids = _tres_con_amarillo(c, base)
    c.patch(f"/api/checadas/{ids[1]}/color", json={"color_manual": "sin_color"})
    sid = c.post("/api/solicitudes", json={"tipo": "verde", "checada_id": ids[0], "motivo": "Tráfico"}).json()["solicitud_id"]
    como("jefe").patch(f"/api/solicitudes/{sid}", json={"decision": "rechazar"})
    inf = _informe(c, base, turno="tarde").json()
    assert inf["amarillo"] == [] and inf["verde"] == []


def test_solo_lo_de_esa_persona(como, base):
    _tres_con_amarillo(como("moni2"), base)  # lo capturó otra monitorista
    assert _informe(como(), base, turno="tarde").json()["amarillo"] == []
    assert len(_informe(como("moni2"), base, turno="tarde").json()["amarillo"]) == 1


def test_solo_lo_de_ese_turno(como, base, monkeypatch):
    c = como()
    _a_las(monkeypatch, 19, 0)  # ya es el turno de la noche
    ids = [nuevo_viaje(c, base, s, eco=e).json()["checadas"]["ELEKTRA"]["checada_id"]
           for s, e in (("18:40", "39"), ("18:50", "264"), ("19:00", "106"))]
    for checada, valor in zip(ids, ("1849", "1903", "1910")):
        poner_hora(c, checada, valor)
    assert _informe(c, base, turno="tarde").json()["amarillo"] == []
    noche = _informe(c, base).json()  # por defecto el turno actual: noche
    assert noche["turno"]["clave"] == "noche" and [u["eco"] for u in noche["amarillo"]] == ["264"]


def test_turnos_de_camaras(como, base):
    c = como()
    _tres_con_amarillo(c, base)  # capturado a las 15:00
    assert len(_informe(c, base, turno="camaras_tarde").json()["amarillo"]) == 1  # 12:30–20:00
    assert _informe(c, base, turno="camaras_manana").json()["amarillo"] == []  # 5:30–12:30
    lista = c.get("/api/informe/turnos").json()
    assert lista["actual"] == "tarde" and len(lista["turnos"]) == 5


def test_permisos_del_informe(como, base):
    assert _informe(como(), base, usuario_id=base["moni2"]["id"]).status_code == 403  # solo el propio
    assert _informe(como("jefe"), base).status_code == 422  # el jefe debe elegir de quién
    assert _informe(como("jefe"), base, usuario_id=base["moni"]["id"]).status_code == 200
    assert _informe(como("admin"), base, usuario_id=base["moni"]["id"]).status_code == 200
    assert _informe(como("jefe2"), base, usuario_id=base["moni"]["id"]).status_code == 403  # no autorizado hoy
    assert _informe(como(), base, turno="madrugada").status_code == 422


def test_notas(como, base):
    c = como()
    url = "/api/notas"
    assert c.post(url, json={"jornada_id": base["jornada"], "texto": " "}).status_code == 422
    nota = c.post(url, json={"jornada_id": base["jornada"], "texto": "Eco 91 fuera de geocerca"}).json()
    assert nota["hora"] == "15:00" and nota["autor"] == "moni"
    assert como("moni2").delete(f"{url}/{nota['nota_id']}").status_code == 403  # no es suya
    assert como("jefe").post(url, json={"jornada_id": base["jornada"], "texto": "hola jefe"}).status_code == 403
    assert c.delete(f"{url}/{nota['nota_id']}").status_code == 204
    assert _informe(c, base).json()["notas"] == []


def test_amarillo_quitado_a_mano_sale_con_hora_y_usuario(como, base, monkeypatch):
    c = como()
    ids = _tres_con_amarillo(c, base)
    _a_las(monkeypatch, 16, 12)
    c.patch(f"/api/checadas/{ids[1]}/color", json={"color_manual": "sin_color"})
    inf = _informe(c, base, turno="tarde").json()
    assert inf["amarillo"] == []
    assert [(q["eco"], q["punto"], q["delta_min"], q["hora"], q["por"]) for q in inf["amarillo_quitado"]] == [
        ("264", "ELEKTRA", 5, "16:12", "moni")
    ]
    assert "264 1550 ELEKTRA (+5) — 16:12 moni" in inf["texto_whatsapp"]
    # Lo quitó moni: en el informe de otra persona no aparece.
    assert _informe(como("moni2"), base, turno="tarde").json()["amarillo_quitado"] == []


def test_amarillo_puesto_a_mano_cuenta_para_quien_lo_puso(como, base):
    c = como()
    elektra = nuevo_viaje(c, base, "15:40").json()["checadas"]["ELEKTRA"]["checada_id"]
    poner_hora(c, elektra, "1549")
    como("moni2").patch(f"/api/checadas/{elektra}/color", json={"color_manual": "amarillo"})
    assert [u["eco"] for u in _informe(como("moni2"), base, turno="tarde").json()["amarillo"]] == ["39"]
