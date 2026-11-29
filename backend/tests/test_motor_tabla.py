"""Pruebas del armado de la tabla (backend/app/motor/tabla.py), sin base de datos."""
from datetime import datetime, timedelta, timezone

from backend.app.motor.calculo import ZONA
from backend.app.motor.tabla import DatoCelda, a_local, celda_json, fila_json, recalcular_amarillos

T = datetime(2026, 11, 30, 15, 48, tzinfo=ZONA)
PUNTOS = ["ELEKTRA", "EDAYO", "MIRADOR"]


def _celda(cid, punto="ELEKTRA", real=None, delta=None, **kw):
    return DatoCelda(cid, 7, punto, T, real, delta, kw.pop("amarillo", False), kw.pop("manual", None), **kw)


def test_a_local_con_y_sin_zona():
    assert a_local(datetime(2026, 11, 30, 15, 48)) == T  # SQLite regresa sin zona
    assert a_local(datetime(2026, 11, 30, 21, 48, tzinfo=timezone.utc)) == T  # PostgreSQL en UTC
    assert a_local(None) is None


def test_celda_con_la_forma_del_demo_de_lili():
    c = _celda(1, real=T + timedelta(minutes=5), delta=5, amarillo=True)
    assert celda_json(c) == {
        "checada_id": 1, "viaje_id": 7, "punto": "ELEKTRA", "hora_programada": "15:48", "hora_real": "15:53",
        "delta_min": 5, "color": "amarillo", "solicitud_pendiente": None,
    }


def test_celda_vacia_y_con_solicitud_pendiente():
    c = _celda(2, solicitud_pendiente={"solicitud_id": 9, "tipo": "verde"})
    j = celda_json(c)
    assert j["hora_real"] is None and j["delta_min"] is None and j["color"] is None
    assert j["solicitud_pendiente"] == {"solicitud_id": 9, "tipo": "verde"}


def test_verde_aprobado_y_amarillo_quitado():
    assert celda_json(_celda(3, amarillo=True, verde_aprobado=True))["color"] == "verde"
    assert celda_json(_celda(4, amarillo=True, manual="sin_color"))["color"] is None


def test_fila_pone_null_en_los_puntos_que_no_le_tocan():
    f = fila_json(7, 205, "H", T, False, None, [_celda(1, "MIRADOR")], PUNTOS)
    assert f["eco"] == "205"  # siempre texto
    assert f["salida"] == "15:48"
    assert f["color_viaje"] is None
    assert f["checadas"]["ELEKTRA"] is None and f["checadas"]["EDAYO"] is None
    assert f["checadas"]["MIRADOR"]["checada_id"] == 1


def test_fila_gris_aprobado():
    assert fila_json(7, "39", "C", T, True, None, [], PUNTOS)["color_viaje"] == "gris"


def test_recalcular_amarillos_de_un_punto():
    celdas = [
        _celda(1, real=T, delta=1),
        _celda(2, real=T + timedelta(minutes=10), delta=5),
        _celda(3, real=T + timedelta(minutes=20), delta=2),
        _celda(4),  # todavía sin hora real
    ]
    assert recalcular_amarillos(celdas) == {1: False, 2: True, 3: False, 4: False}
