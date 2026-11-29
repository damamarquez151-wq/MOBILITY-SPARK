"""Pruebas de la parte pura del pronóstico (sin base de datos ni servidor)."""
import csv
from pathlib import Path

import pytest

from backend.app.motor.pronostico import (
    Modelo, Situacion, nombres_rasgos, pendientes, rasgos, trafico,
)

RAIZ = Path(__file__).resolve().parents[2]
IDA, REGRESO = "Huixquilucan→Toreo", "Toreo→Huixquilucan"
ORDEN_IDA = ["ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"]


def test_rasgos_con_y_sin_dato():
    con = rasgos(Situacion(IDA, "CANOA", True, 5, 3, 8.0))
    assert con["delta_ultimo"] == 5 and con["tiene_dato"] == 1 and con["delta_x_pasos"] == 15
    assert con["trafico"] == 8 and con["sin_trafico"] == 0 and con["trafico_sin_dato"] == 0
    assert con[f"punto:{IDA}:CANOA"] == 1 and con["tarde"] == 1
    sin = rasgos(Situacion(IDA, "CANOA", False, None, 8, None))
    assert sin["delta_ultimo"] == 0 and sin["tiene_dato"] == 0 and sin["sin_trafico"] == 1 and sin["tarde"] == 0


def test_trafico_toma_las_ultimas_tres_de_la_ventana():
    pasadas = [(10, 99), (60, 1), (70, 2), (80, 3), (90, 6), (101, 50)]
    assert trafico(pasadas, 100, 45) == pytest.approx((2 + 3 + 6) / 3)  # la de las 10 ya salió de la ventana; la de 101 aún no pasa
    assert trafico(pasadas, 30, 15) is None


def test_pendientes_desde_el_ultimo_capturado():
    faltan = ["ELEKTRA", "MIRADOR", "BACHO", "OFICINA", "CANOA"]
    # Capturó EDAYO y ARCOS (+4): se pronostica de ARCOS en adelante; ELEKTRA y MIRADOR se brincaron.
    assert pendientes(ORDEN_IDA, {"EDAYO": 1, "ARCOS": 4}, faltan) == [("BACHO", 4, 1), ("OFICINA", 4, 2), ("CANOA", 4, 4)]
    assert pendientes(ORDEN_IDA, {}, ["ARCOS", "BACHO"]) == [("ARCOS", None, 4), ("BACHO", None, 5)]  # origen H
    assert pendientes(ORDEN_IDA, {"CANOA": 2}, []) == []


def test_predecir_suma_los_coeficientes():
    m = Modelo.desde_dict({"intercepto": 1, "coeficientes": {"delta_ultimo": 0.5, "pasos": 1, f"punto:{IDA}:CANOA": 2},
                           "error_promedio_min": {}})
    assert m.predecir(Situacion(IDA, "CANOA", True, 6, 2, None)) == 1 + 3 + 2 + 2
    assert m.info == {"error_promedio_min": {}}


# ---------- El modelo entrenado (ia/pronostico_coeficientes.json) ----------

@pytest.fixture(scope="module")
def modelo():
    return Modelo.cargar()


def test_el_modelo_conoce_todos_los_puntos_de_control(modelo):
    puntos = {}
    with open(RAIZ / "datos" / "paradas.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["es_punto_control"] == "si":
                puntos.setdefault(r["sentido"], []).append((int(r["orden"]), r["nombre"]))
    por_sentido = {s: [n for _, n in sorted(l)] for s, l in puntos.items()}
    assert set(modelo.coeficientes) == set(nombres_rasgos(por_sentido))


def test_el_modelo_es_mejor_que_lo_simple(modelo):
    error = modelo.info["error_promedio_min"]
    assert error["con_dato"]["modelo"] < error["con_dato"]["mismo_retraso"]
    assert error["sin_dato"]["modelo"] < error["sin_dato"]["promedio_del_punto"]


def test_el_modelo_tiene_sentido(modelo):
    # Quien viene tarde sigue tarde; quien viene a tiempo pronostica poco retraso.
    tarde = modelo.predecir(Situacion(IDA, "CANOA", True, 12, 4, None))
    a_tiempo = modelo.predecir(Situacion(IDA, "CANOA", True, 0, 4, None))
    assert tarde >= a_tiempo + 5
    # Si las unidades de adelante pasaron tarde por ese punto, el pronóstico sube.
    con_trafico = modelo.predecir(Situacion(REGRESO, "OFICINA", True, None, 6, 15.0))
    sin_trafico = modelo.predecir(Situacion(REGRESO, "OFICINA", True, None, 6, 0.0))
    assert con_trafico > sin_trafico
