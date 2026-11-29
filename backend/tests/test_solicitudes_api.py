"""Pruebas de las solicitudes de verde y gris (US7, US9) con una base en memoria.

Flujo real: la monitorista pide el verde de una celda (o el gris de un viaje) con un motivo,
el jefe de servicio lo ve en su lista, lo aprueba o rechaza, y la tabla lo muestra.
Los fixtures bd, base y como están en conftest.py.
"""
from sqlalchemy.orm import Session

from backend.app.models import Jornada
from backend.tests.conftest import nuevo_viaje, poner_hora


def _tabla(c, base):
    return c.get("/api/checadas", params={"jornada_id": base["jornada"], "sentido_id": base["ida"]}).json()


def _preparar(como, base):
    """Un viaje de las 15:40 con hora en ELEKTRA (+5). Regresa (cliente monitorista, fila)."""
    c = como()
    fila = nuevo_viaje(c, base, "15:40").json()
    poner_hora(c, fila["checadas"]["ELEKTRA"]["checada_id"], "1553")
    return c, fila


def _pedir_verde(c, fila, motivo="Choque en Arcos"):
    return c.post("/api/solicitudes", json={"tipo": "verde", "checada_id": fila["checadas"]["ELEKTRA"]["checada_id"],
                                            "motivo": motivo})


def test_pedir_verde_y_que_el_jefe_lo_apruebe(como, base):
    c, fila = _preparar(como, base)
    r = _pedir_verde(c, fila)
    assert r.status_code == 201
    pedida = r.json()
    assert pedida["estado"] == "pendiente" and pedida["pedida_por"] == "moni"
    assert (pedida["eco"], pedida["punto"], pedida["delta_min"]) == ("39", "ELEKTRA", 5)
    assert pedida["pedida_en"] == pedida["pedida_en"][:5]  # "HH:MM"

    # Mientras está pendiente, la tabla marca la celda (borde punteado en la pantalla de Lili).
    celda = _tabla(c, base)["filas"][0]["checadas"]["ELEKTRA"]
    assert celda["solicitud_pendiente"]["solicitud_id"] == pedida["solicitud_id"]
    assert celda["solicitud_pendiente"]["motivo"] == "Choque en Arcos"

    jefe = como("jefe")
    pendientes = jefe.get("/api/solicitudes", params={"jornada_id": base["jornada"], "estado": "pendiente"}).json()
    assert [s["solicitud_id"] for s in pendientes] == [pedida["solicitud_id"]]

    r = jefe.patch(f"/api/solicitudes/{pedida['solicitud_id']}", json={"decision": "aprobar", "comentario": "Visto en cámara"})
    assert r.status_code == 200
    resuelta = r.json()
    assert resuelta["estado"] == "aprobada" and resuelta["resuelta_por"] == "jefe"
    assert resuelta["comentario_jefe"] == "Visto en cámara"

    celda = _tabla(c, base)["filas"][0]["checadas"]["ELEKTRA"]
    assert celda["color"] == "verde" and celda["solicitud_pendiente"] is None


def test_gris_de_todo_el_viaje(como, base):
    c, fila = _preparar(como, base)
    r = c.post("/api/solicitudes", json={"tipo": "gris", "viaje_id": fila["viaje_id"], "motivo": "Unidad descompuesta"})
    assert r.status_code == 201 and r.json()["punto"] is None
    assert _tabla(c, base)["filas"][0]["solicitud_pendiente"]["tipo"] == "gris"
    como("jefe").patch(f"/api/solicitudes/{r.json()['solicitud_id']}", json={"decision": "aprobar"})
    assert _tabla(c, base)["filas"][0]["color_viaje"] == "gris"


def test_rechazar_y_volver_a_pedir(como, base):
    c, fila = _preparar(como, base)
    primera = _pedir_verde(c, fila).json()["solicitud_id"]
    r = como("jefe").patch(f"/api/solicitudes/{primera}", json={"decision": "rechazar", "comentario": "No hubo tráfico"})
    assert r.json()["estado"] == "rechazada"
    assert _tabla(c, base)["filas"][0]["checadas"]["ELEKTRA"]["color"] != "verde"
    assert _pedir_verde(c, fila, "Ahora sí: choque confirmado").status_code == 201  # tras un rechazo se puede volver a pedir


def test_no_se_duplica_ni_se_pide_lo_ya_aprobado(como, base):
    c, fila = _preparar(como, base)
    sid = _pedir_verde(c, fila).json()["solicitud_id"]
    assert _pedir_verde(c, fila).status_code == 409  # ya hay una pendiente
    como("jefe").patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"})
    assert _pedir_verde(c, fila).status_code == 409  # ya está aprobada
    assert como("jefe").patch(f"/api/solicitudes/{sid}", json={"decision": "rechazar"}).status_code == 409  # ya resuelta


def test_datos_incompletos(como, base):
    c, fila = _preparar(como, base)
    celda = fila["checadas"]["ELEKTRA"]["checada_id"]
    assert c.post("/api/solicitudes", json={"tipo": "verde", "checada_id": celda, "motivo": " "}).status_code == 422
    assert c.post("/api/solicitudes", json={"tipo": "verde", "viaje_id": fila["viaje_id"], "motivo": "tráfico"}).status_code == 422
    assert c.post("/api/solicitudes", json={"tipo": "gris", "checada_id": celda, "motivo": "descompuesta"}).status_code == 422
    assert c.post("/api/solicitudes", json={"tipo": "rojo", "checada_id": celda, "motivo": "x x x"}).status_code == 422
    assert c.post("/api/solicitudes", json={"tipo": "verde", "checada_id": 99999, "motivo": "tráfico"}).status_code == 404


def test_permisos(como, base):
    c, fila = _preparar(como, base)
    sid = _pedir_verde(c, fila).json()["solicitud_id"]
    lista = {"jornada_id": base["jornada"]}
    # Solo la monitorista pide; solo el jefe de servicio resuelve.
    assert _pedir_verde(como("jefe"), fila).status_code == 403
    assert c.patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"}).status_code == 403
    assert como("admin").patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"}).status_code == 403
    # Un jefe que no autorizaron hoy no ve ni resuelve.
    assert como("jefe2").get("/api/solicitudes", params=lista).status_code == 403
    assert como("jefe2").patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"}).status_code == 403
    # La monitorista y el admin sí ven la lista.
    assert len(c.get("/api/solicitudes", params=lista).json()) == 1
    assert len(como("admin").get("/api/solicitudes", params=lista).json()) == 1


def test_filtro_por_estado(como, base):
    c, fila = _preparar(como, base)
    sid = _pedir_verde(c, fila).json()["solicitud_id"]
    c.post("/api/solicitudes", json={"tipo": "gris", "viaje_id": fila["viaje_id"], "motivo": "corrida perdida"})
    como("jefe").patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"})
    jefe, lista = como("jefe"), {"jornada_id": base["jornada"]}
    assert [s["tipo"] for s in jefe.get("/api/solicitudes", params=lista).json()] == ["verde", "gris"]  # en orden de pedido
    assert [s["tipo"] for s in jefe.get("/api/solicitudes", params={**lista, "estado": "pendiente"}).json()] == ["gris"]
    assert [s["tipo"] for s in jefe.get("/api/solicitudes", params={**lista, "estado": "aprobada"}).json()] == ["verde"]


def test_dia_cerrado_no_deja_pedir_ni_resolver(como, base, bd):
    c, fila = _preparar(como, base)
    sid = _pedir_verde(c, fila).json()["solicitud_id"]
    with Session(bd) as s:
        s.get(Jornada, base["jornada"]).estado = "cerrada"
        s.commit()
    assert _pedir_verde(c, fila, "otra").status_code == 409
    assert como("jefe").patch(f"/api/solicitudes/{sid}", json={"decision": "aprobar"}).status_code == 409
