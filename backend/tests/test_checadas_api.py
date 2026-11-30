"""Pruebas de las direcciones de checadas con una base SQLite en memoria (sin Supabase).

Simulan a la monitorista: abre el día, agrega viajes, escribe horas (1432) y ve la tabla.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

import pytest
from fastapi.testclient import TestClient

from backend.app.db import obtener_sesion
from backend.app.main import app
from backend.app.models import Jornada, SolicitudColor, Unidad
from backend.tests.conftest import nuevo_viaje as viaje, poner_hora as hora

# Los fixtures bd, base y como están en conftest.py (base en memoria, usuarios, jornada de hoy y reloj a las 15:00).


# ---------- Agregar viaje ----------

def test_agregar_viaje_ida_c_calcula_las_8_horas(como, base):
    r = viaje(como(), base, "15:40")
    assert r.status_code == 201
    fila = r.json()
    assert fila["eco"] == "39" and fila["origen"] == "C" and fila["salida"] == "15:40"
    horas = {p: celda["hora_programada"] for p, celda in fila["checadas"].items()}
    assert horas == {
        "ELEKTRA": "15:48", "EDAYO": "15:55", "MIRADOR": "16:03", "ARCOS": "16:06",
        "BACHO": "16:10", "OFICINA": "16:16", "MAQUINAS": "16:22", "CANOA": "16:24",
    }


def test_salida_como_en_el_excel_y_regreso_por_defecto_normal(como, base):
    fila = viaje(como(), base, 1605, sentido="regreso").json()  # número, como 1605 en el Excel
    assert fila["origen"] == "NORMAL" and fila["salida"] == "16:05"
    assert fila["checadas"]["CALLE 3"]["hora_programada"] == "16:13"
    assert fila["checadas"]["ARCOS"]["hora_programada"] == "16:57"


def test_origen_h_no_tiene_elektra_ni_edayo(como, base):
    checadas = viaje(como(), base, "07:00", origen="H").json()["checadas"]
    assert checadas["ELEKTRA"] is None and checadas["MIRADOR"] is None
    assert checadas["ARCOS"]["hora_programada"] == "07:25"


def test_origen_otro_sin_hora_programada(como, base):
    checadas = viaje(como(), base, "15:00", origen="OTRO").json()["checadas"]
    assert all(c is not None and c["hora_programada"] is None for c in checadas.values())


def test_eco_nuevo_se_da_de_alta_como_camion(como, base, bd):
    assert viaje(como(), base, "15:40", eco="999").status_code == 201
    with Session(bd) as s:
        assert s.scalars(select(Unidad).where(Unidad.eco == "999")).one().tipo == "camion"


def test_combi_solo_en_bacho(como, base):
    c = como()
    r = viaje(c, base, "07:00", eco="11", origen="C")
    assert r.status_code == 422 and "combis" in r.json()["detail"]
    assert viaje(c, base, "07:00", eco="11", origen="BACHO").status_code == 201


@pytest.mark.parametrize("cambios, texto", [
    ({"origen": "NORMAL"}, "origen"),  # NORMAL es de regreso
    ({"salida": "1460"}, "hora"),
    ({"salida": "15:40", "origen": "manzana"}, "origen"),
])
def test_datos_invalidos_responden_422(como, base, cambios, texto):
    cuerpo = {"jornada_id": base["jornada"], "sentido_id": base["ida"], "eco": "39", "salida": "15:40", **cambios}
    r = como().post("/api/viajes", json=cuerpo)
    assert r.status_code == 422 and texto in r.json()["detail"]


def test_cebada_despues_de_las_5_52_no_tiene_horario(como, base):
    c = como()
    assert viaje(c, base, "05:30", sentido="regreso", origen="CEBADA").status_code == 201
    assert viaje(c, base, "05:52", sentido="regreso", origen="CEBADA").status_code == 201
    assert viaje(c, base, "05:55", sentido="regreso", origen="CEBADA").status_code == 422


# ---------- Capturar hora real ----------

def test_capturar_hora_calcula_el_delta_y_quien_la_capturo(como, base):
    c = como()
    elektra = viaje(c, base, "15:40").json()["checadas"]["ELEKTRA"]["checada_id"]
    r = hora(c, elektra, "1550")
    assert r.status_code == 200
    [celda] = r.json()["cambiadas"]
    assert celda["hora_real"] == "15:50" and celda["delta_min"] == 2 and celda["punto"] == "ELEKTRA"


def test_amarillo_con_el_ejemplo_de_damaris_y_regresa_la_vecina(como, base):
    c = como()
    ids = [viaje(c, base, s, eco=e).json()["checadas"]["ELEKTRA"]["checada_id"]
           for s, e in (("15:40", "39"), ("15:50", "264"), ("16:00", "106"))]
    hora(c, ids[0], "1549")  # +1
    r = hora(c, ids[1], "1603")  # +5: aún no hay vecina de abajo
    assert r.json()["cambiadas"][0]["color"] is None
    r = hora(c, ids[2], "1610")  # +2 → ahora el +5 queda en amarillo
    cambiadas = {x["checada_id"]: x for x in r.json()["cambiadas"]}
    assert set(cambiadas) == {ids[2], ids[1]}
    assert cambiadas[ids[1]]["color"] == "amarillo" and cambiadas[ids[2]]["color"] is None
    # Borrar la hora del de abajo quita el amarillo del +5.
    r = hora(c, ids[2], None)
    cambiadas = {x["checada_id"]: x for x in r.json()["cambiadas"]}
    assert cambiadas[ids[2]]["hora_real"] is None and cambiadas[ids[1]]["color"] is None


def test_orden_por_hora_de_paso_no_por_salida(como, base):
    c = como()
    ids = [viaje(c, base, s, eco=e).json()["checadas"]["ELEKTRA"]["checada_id"]
           for s, e in (("15:40", "1"), ("15:44", "3"), ("15:50", "4"))]
    # El de las 15:44 pasa ANTES que el de las 15:40: orden real de paso 3 (15:52), 1 (16:00), 4 (16:03).
    hora(c, ids[1], "1552")  # +0
    hora(c, ids[0], "1600")  # +12
    r = hora(c, ids[2], "1603")  # +5 → el +12 queda entre +0 y +5: amarillo
    assert {x["checada_id"]: x["color"] for x in r.json()["cambiadas"]}[ids[0]] == "amarillo"


def test_hora_despues_de_medianoche(como, base):
    c = como()
    calle3 = viaje(c, base, "23:50", sentido="regreso").json()["checadas"]["CALLE 3"]["checada_id"]
    [celda] = hora(c, calle3, "005").json()["cambiadas"]  # 0:05 del día siguiente; programada 23:58
    assert celda["hora_real"] == "00:05" and celda["delta_min"] == 7


def test_hora_invalida_responde_422(como, base):
    c = como()
    elektra = viaje(c, base, "15:40").json()["checadas"]["ELEKTRA"]["checada_id"]
    assert hora(c, elektra, "1575").status_code == 422


# ---------- Color manual ----------

def test_quitar_y_poner_amarillo(como, base):
    c = como()
    elektra = viaje(c, base, "15:40").json()["checadas"]["ELEKTRA"]["checada_id"]
    url = f"/api/checadas/{elektra}/color"
    assert c.patch(url, json={"color_manual": "amarillo"}).json()["color"] == "amarillo"
    assert c.patch(url, json={"color_manual": None}).json()["color"] is None
    assert c.patch(url, json={"color_manual": "verde"}).status_code == 422  # verde va por solicitud


# ---------- Ver la tabla ----------

def test_tabla_con_la_forma_del_demo_y_ordenada_por_salida(como, base):
    c = como()
    viaje(c, base, "16:00", eco="106")
    viaje(c, base, "15:40", eco="39")
    viaje(c, base, "16:05", sentido="regreso", eco="72")
    t = c.get("/api/checadas", params={"jornada_id": base["jornada"], "sentido_id": base["ida"]}).json()
    assert t["sentido"] == "Huixquilucan→Toreo" and t["fecha"] == "2026-11-30"
    assert t["puntos"] == ["ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"]
    assert [f["eco"] for f in t["filas"]] == ["39", "106"]  # el regreso no aparece aquí
    assert set(t["filas"][0]) == {"viaje_id", "eco", "origen", "salida", "color_viaje", "solicitud_pendiente", "checadas"}


def test_tabla_muestra_verde_aprobado_y_solicitudes_pendientes(como, base, bd):
    c = como()
    fila = viaje(c, base, "15:40").json()
    elektra, edayo = fila["checadas"]["ELEKTRA"]["checada_id"], fila["checadas"]["EDAYO"]["checada_id"]
    with Session(bd) as s:
        s.add_all([
            SolicitudColor(tipo="verde", checada_id=elektra, motivo="choque", estado="aprobada", pedida_por=base["moni"]["id"]),
            SolicitudColor(tipo="verde", checada_id=edayo, motivo="tráfico", estado="pendiente", pedida_por=base["moni"]["id"]),
            SolicitudColor(tipo="gris", viaje_id=fila["viaje_id"], motivo="se descompuso", estado="aprobada", pedida_por=base["moni"]["id"]),
        ])
        s.commit()
    f = c.get("/api/checadas", params={"jornada_id": base["jornada"], "sentido_id": base["ida"]}).json()["filas"][0]
    assert f["color_viaje"] == "gris"
    assert f["checadas"]["ELEKTRA"]["color"] == "verde"
    assert f["checadas"]["EDAYO"]["solicitud_pendiente"]["tipo"] == "verde"


# ---------- Corregir y borrar viaje ----------

def test_corregir_salida_recalcula_horas_y_delta(como, base):
    c = como()
    fila = viaje(c, base, "15:40").json()
    elektra = fila["checadas"]["ELEKTRA"]["checada_id"]
    hora(c, elektra, "1550")  # +2 contra 15:48
    nueva = c.patch(f"/api/viajes/{fila['viaje_id']}", json={"salida": "15:45"}).json()
    assert nueva["checadas"]["ELEKTRA"]["hora_programada"] == "15:53"
    assert nueva["checadas"]["ELEKTRA"]["delta_min"] == -3


def test_cambiar_origen_que_quitaria_horas_capturadas_responde_409(como, base):
    c = como()
    fila = viaje(c, base, "07:00").json()
    hora(c, fila["checadas"]["ELEKTRA"]["checada_id"], "706")
    assert c.patch(f"/api/viajes/{fila['viaje_id']}", json={"origen": "H"}).status_code == 409


def test_borrar_viaje(como, base):
    c = como()
    vacio = viaje(c, base, "15:40").json()
    assert c.delete(f"/api/viajes/{vacio['viaje_id']}").status_code == 204
    capturado = viaje(c, base, "15:50").json()
    hora(c, capturado["checadas"]["ELEKTRA"]["checada_id"], "1558")
    assert c.delete(f"/api/viajes/{capturado['viaje_id']}").status_code == 409


# ---------- Permisos y día cerrado ----------

def test_el_jefe_ve_pero_no_captura(como, base):
    tabla = {"jornada_id": base["jornada"], "sentido_id": base["ida"]}
    jefe = como("jefe")
    assert viaje(jefe, base, "15:40").status_code == 403
    assert jefe.get("/api/checadas", params=tabla).status_code == 200
    assert como("jefe2").get("/api/checadas", params=tabla).status_code == 403  # no lo autorizaron hoy
    assert como("admin").get("/api/checadas", params=tabla).status_code == 200


def test_dia_cerrado_no_deja_capturar(como, base, bd):
    c = como()
    elektra = viaje(c, base, "15:40").json()["checadas"]["ELEKTRA"]["checada_id"]
    with Session(bd) as s:
        s.get(Jornada, base["jornada"]).estado = "cerrada"
        s.commit()
    assert viaje(c, base, "15:50").status_code == 409  # mensaje claro: día cerrado
    assert hora(c, elektra, "1550").status_code == 409
    tabla = {"jornada_id": base["jornada"], "sentido_id": base["ida"]}
    assert como("admin").get("/api/checadas", params=tabla).status_code == 200  # el admin ve el historial


def test_sin_login_responde_401(bd, base):
    def sesion():
        with Session(bd) as s:
            yield s

    app.dependency_overrides[obtener_sesion] = sesion
    try:
        r = TestClient(app).get("/api/checadas", params={"jornada_id": base["jornada"], "sentido_id": base["ida"]})
        assert r.status_code == 401
    finally:
        app.dependency_overrides.clear()
