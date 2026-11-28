"""Pruebas del simulador (scripts/simulador.py) sin servidor: solo revisan las posiciones que genera."""
import csv
import io
from contextlib import redirect_stdout
from datetime import datetime, timedelta

import pytest

from scripts.simulador import ZONA, distancia_m, generar_viaje, leer_recorrido, main, paradas, plan_de_viaje

TARDE = datetime(2026, 11, 26, 15, 40, tzinfo=ZONA)
MAÑANA = datetime(2026, 11, 26, 6, 10, tzinfo=ZONA)


def _plan_por_nombre(sentido, codigo, salida, **kw):
    nombres = [p["nombre"] for p in paradas(sentido)]
    return {n: t for n, (t, _, _) in zip(nombres, plan_de_viaje(sentido, codigo, salida, **kw))}


def test_a_tiempo_pasa_por_cada_control_a_su_minuto_programado():
    plan = _plan_por_nombre("ida", "C", TARDE)
    esperado = {"ELEKTRA": 8, "EDAYO": 15, "MIRADOR": 23, "ARCOS": 26, "BACHO": 30, "OFICINA": 36, "MAQUINAS": 42, "CANOA": 44}
    for parada, minutos in esperado.items():
        assert plan[parada] == pytest.approx(minutos * 60)


def test_usa_la_franja_de_la_mañana():
    plan = _plan_por_nombre("regreso", "NORMAL", MAÑANA)
    assert plan["CALLE 3"] == pytest.approx(6 * 60)
    assert plan["ARCOS"] == pytest.approx(50 * 60)


def test_lentitud_y_retraso_hacen_llegar_tarde():
    plan = _plan_por_nombre("ida", "C", TARDE, lentitud=1.5, retraso_min=2)
    assert plan["CANOA"] == pytest.approx((44 * 1.5 + 2) * 60)


def test_bacho_termina_en_bachilleres():
    plan = plan_de_viaje("ida", "BACHO", TARDE)
    bacho = next(p for p in paradas("ida") if p["nombre"] == "BACHO")
    assert (plan[-1][1], plan[-1][2]) == (float(bacho["lat"]), float(bacho["lon"]))
    assert plan[-1][0] == pytest.approx(30 * 60)  # minutos de C en la tarde para BACHO


def test_posiciones_cada_10_segundos_y_por_la_ruta():
    puntos = generar_viaje("ida", "C", TARDE, intervalo_s=10)
    assert puntos[0].fecha_hora == TARDE
    assert all(b.fecha_hora - a.fecha_hora == timedelta(seconds=10) for a, b in zip(puntos, puntos[1:]))
    # Cada punto de control tiene una posición a menos de 60 m (el radio normal).
    for p in paradas("ida"):
        if p["es_punto_control"] == "si":
            cercania = min(distancia_m(x.lat, x.lon, float(p["lat"]), float(p["lon"])) for x in puntos)
            assert cercania < 60, p["nombre"]
    assert all(0 <= x.velocidad < 120 for x in puntos)


def test_ruido_es_repetible_con_semilla():
    a = generar_viaje("ida", "C", TARDE, ruido_m=15, semilla=1)
    b = generar_viaje("ida", "C", TARDE, ruido_m=15, semilla=1)
    assert a == b and a != generar_viaje("ida", "C", TARDE)


def test_modo_seco_imprime_csv_que_se_puede_repetir(tmp_path):
    salida = io.StringIO()
    with redirect_stdout(salida):
        main(["viaje", "--dispositivo", "tel-07", "--sentido", "ida", "--salida", "15:40", "--fecha", "2026-11-26", "--seco"])
    filas = list(csv.DictReader(io.StringIO(salida.getvalue())))
    assert filas[0]["dispositivo_id"] == "tel-07"
    assert filas[0]["fecha_hora"] == "2026-11-26T15:40:00-06:00"
    archivo = tmp_path / "viaje.csv"
    archivo.write_text(salida.getvalue(), encoding="utf-8")
    assert len(leer_recorrido(archivo)) == len(filas)
