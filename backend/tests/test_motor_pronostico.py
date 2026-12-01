"""Pruebas de la parte pura del pronóstico, versión 2 por tramos (sin base de datos ni servidor)."""
import csv
from pathlib import Path

import pytest

from backend.app.motor.pronostico import Lineal, Modelo, rasgos_inicio, rasgos_tramo, trafico

RAIZ = Path(__file__).resolve().parents[2]
IDA, REGRESO = "Huixquilucan→Toreo", "Toreo→Huixquilucan"
ORDEN_IDA = ["ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"]
SIN = lambda *_: None  # noqa: E731  (sin tráfico reciente)


def test_rasgos():
    assert rasgos_tramo(IDA, "ARCOS", "BACHO", True, 6.0) == {
        f"tramo:{IDA}:ARCOS>BACHO": 1.0, "tarde": 1.0, "reciente": 6.0, "sin_reciente": 0.0}
    assert rasgos_tramo(IDA, "ARCOS", "BACHO", False, None)["sin_reciente"] == 1.0
    assert rasgos_inicio(IDA, "ELEKTRA", True, None) == {
        f"punto:{IDA}:ELEKTRA": 1.0, "tarde": 1.0, "trafico": 0.0, "sin_trafico": 1.0}


def test_trafico_toma_las_ultimas_tres_de_la_ventana():
    pasadas = [(10, 99), (60, 1), (70, 2), (80, 3), (90, 6), (101, 50)]
    assert trafico(pasadas, 100, 45) == pytest.approx((2 + 3 + 6) / 3)  # la de las 10 ya salió de la ventana; la de 101 aún no pasa
    assert trafico(pasadas, 30, 15) is None


def _fijo(de_mas=1.0, primero=4.0):
    """Modelo de juguete: cada tramo suma `de_mas` (+ lo reciente); el primer punto vale `primero`."""
    return Modelo(Lineal(de_mas, {"reciente": 1.0}), Lineal(primero, {}))


def test_conserva_el_retraso_y_suma_cada_tramo():
    m = _fijo()
    faltan = ["BACHO", "OFICINA", "CANOA"]  # MAQUINAS no se checa en este viaje, pero el tramo cuenta
    r = m.pronosticar(IDA, ORDEN_IDA, True, {"EDAYO": 1, "ARCOS": 10}, faltan, SIN, SIN)
    assert r == [("BACHO", 11, "ultima_checada"), ("OFICINA", 12, "ultima_checada"), ("CANOA", 14, "ultima_checada")]


def test_tramo_con_trafico_reciente():
    m = _fijo()
    reciente = lambda a, b: 6.0 if (a, b) == ("ARCOS", "BACHO") else None  # noqa: E731
    r = m.pronosticar(IDA, ORDEN_IDA, True, {"ARCOS": 0}, ["BACHO", "OFICINA"], reciente, SIN)
    assert r == [("BACHO", 7, "ultima_checada"), ("OFICINA", 8, "ultima_checada")]


def test_sin_capturas_empieza_en_su_primer_punto():
    m = _fijo()
    assert m.pronosticar(IDA, ORDEN_IDA, True, {}, ["ARCOS", "BACHO"], SIN, SIN) == [  # origen H: entra en ARCOS
        ("ARCOS", 4, "sin_checadas"), ("BACHO", 5, "sin_checadas")]
    assert m.pronosticar(IDA, ORDEN_IDA, True, {"CANOA": 2}, [], SIN, SIN) == []
    assert m.pronosticar(IDA, ORDEN_IDA, True, {}, [], SIN, SIN) == []


# ---------- El modelo entrenado (ia/pronostico_coeficientes.json) ----------

@pytest.fixture(scope="module")
def modelo():
    return Modelo.cargar()


def test_el_modelo_conoce_todos_los_tramos_y_puntos(modelo):
    puntos = {}
    with open(RAIZ / "datos" / "paradas.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["es_punto_control"] == "si":
                puntos.setdefault(r["sentido"], []).append((int(r["orden"]), r["nombre"]))
    orden = {s: [n for _, n in sorted(l)] for s, l in puntos.items()}
    tramos = {f"tramo:{s}:{a}>{b}" for s, o in orden.items() for a, b in zip(o, o[1:])}
    assert {k for k in modelo.tramo.coeficientes if k.startswith("tramo:")} == tramos
    assert {k for k in modelo.inicio.coeficientes if k.startswith("punto:")} == {
        f"punto:{s}:{p}" for s, o in orden.items() for p in o}


def test_el_modelo_es_mejor_que_lo_simple(modelo):
    error = modelo.info["error_promedio_min"]
    assert error["con_dato"]["modelo"] < error["con_dato"]["mismo_retraso"]
    assert error["sin_dato"]["modelo"] < error["sin_dato"]["promedio_del_punto"]


def test_quien_viene_tarde_sigue_tarde(modelo):
    # El caso que encontró Lili: ELEKTRA +10 sin tráfico reciente. Antes salía EDAYO +5 (tramo imposible).
    r = dict((p, d) for p, d, _ in modelo.pronosticar(IDA, ORDEN_IDA, True, {"ELEKTRA": 10}, ORDEN_IDA[1:], SIN, SIN))
    assert all(r[b] - r[a] >= -1 for a, b in zip(ORDEN_IDA[1:], ORDEN_IDA[2:]))  # ningún tramo "se recupera"
    assert r["EDAYO"] >= 9 and r["CANOA"] >= 9


def test_el_trafico_del_tramo_sube_el_pronostico(modelo):
    lento = lambda a, b: 6.0 if (a, b) == ("ARCOS", "BACHO") else None  # noqa: E731
    con = dict((p, d) for p, d, _ in modelo.pronosticar(IDA, ORDEN_IDA, True, {"ARCOS": 0}, ["BACHO"], lento, SIN))
    sin = dict((p, d) for p, d, _ in modelo.pronosticar(IDA, ORDEN_IDA, True, {"ARCOS": 0}, ["BACHO"], SIN, SIN))
    assert con["BACHO"] >= sin["BACHO"] + 4
