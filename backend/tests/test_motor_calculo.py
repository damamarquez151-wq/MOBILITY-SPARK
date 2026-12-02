"""Pruebas del motor de cálculo (backend/app/motor/calculo.py), sin base de datos."""
import csv
from datetime import date, datetime, time
from pathlib import Path

import pytest

from backend.app.motor.calculo import (
    IDA, REGRESO, ZONA, DatoInvalido, Paso, Tiempo, amarillos, color_celda, delta_min, en_jornada,
    horas_programadas, leer_hora, minutos_por_parada, normalizar_origen, texto_hora,
)

DATOS = Path(__file__).resolve().parents[2] / "datos"
HOY = date(2026, 11, 30)


def _t(texto):
    h, m = texto.split(":")
    return time(23, 59, 59) if texto == "24:00" else time(int(h), int(m))


@pytest.fixture(scope="module")
def tiempos():
    with open(DATOS / "tiempos_programados.csv", encoding="utf-8", newline="") as f:
        return [
            Tiempo(r["sentido"], r["origen"], _t(r["hora_desde"]), _t(r["hora_hasta"]), r["parada"],
                   int(r["minutos"]), date.fromisoformat(r["vigente_desde"]))
            for r in csv.DictReader(f)
        ]


# ---------- Horas ----------

@pytest.mark.parametrize("texto, esperado", [
    ("447", time(4, 47)), ("1432", time(14, 32)), ("0015", time(0, 15)),
    ("4:47", time(4, 47)), ("14:32", time(14, 32)), (" 905 ", time(9, 5)),
])
def test_leer_hora_como_en_el_excel(texto, esperado):
    assert leer_hora(texto) == esperado


@pytest.mark.parametrize("texto", ["", "15", "14321", "1460", "2500", "ab", "14:3x", "14-32"])
def test_leer_hora_invalida(texto):
    with pytest.raises(DatoInvalido):
        leer_hora(texto)


def test_despues_de_medianoche_es_el_dia_siguiente():
    assert en_jornada(HOY, time(23, 50)) == datetime(2026, 11, 30, 23, 50, tzinfo=ZONA)
    assert en_jornada(HOY, time(0, 15)) == datetime(2026, 12, 1, 0, 15, tzinfo=ZONA)
    assert en_jornada(HOY, time(4, 0)) == datetime(2026, 11, 30, 4, 0, tzinfo=ZONA)


# ---------- Códigos ----------

def test_codigos_por_defecto_y_sinonimos_del_excel():
    assert normalizar_origen(IDA, None) == "C"
    assert normalizar_origen(REGRESO, "") == "NORMAL"
    assert normalizar_origen(IDA, "snta") == "I"
    assert normalizar_origen(IDA, "bachilleres") == "BACHO"
    assert normalizar_origen(IDA, "otro") == "OTRO"


@pytest.mark.parametrize("sentido, origen", [(IDA, "NORMAL"), (IDA, "CEBADA"), (REGRESO, "C"), (IDA, "manzana")])
def test_codigo_que_no_es_del_sentido(sentido, origen):
    with pytest.raises(DatoInvalido):
        normalizar_origen(sentido, origen)


def test_combis_solo_en_bacho():
    assert normalizar_origen(IDA, "BACHO", "combi") == "BACHO"
    with pytest.raises(DatoInvalido):
        normalizar_origen(IDA, "C", "combi")


# ---------- Hora programada ----------

def test_ida_c_en_la_tarde(tiempos):
    minutos = minutos_por_parada(tiempos, IDA, "C", time(15, 40), HOY)
    horas = {p: texto_hora(h) for p, h in horas_programadas(HOY, time(15, 40), minutos).items()}
    assert horas == {
        "ELEKTRA": "15:48", "EDAYO": "15:55", "MIRADOR": "16:03", "ARCOS": "16:06",
        "BACHO": "16:10", "OFICINA": "16:16", "MAQUINAS": "16:22", "CANOA": "16:24",
    }


def test_corte_de_franja_a_las_9(tiempos):
    assert minutos_por_parada(tiempos, IDA, "C", time(8, 59), HOY)["ELEKTRA"] == 6  # mañana
    assert minutos_por_parada(tiempos, IDA, "C", time(9, 0), HOY)["ELEKTRA"] == 8  # tarde
    assert minutos_por_parada(tiempos, REGRESO, "NORMAL", time(8, 57), HOY)["CALLE 3"] == 6
    assert minutos_por_parada(tiempos, REGRESO, "NORMAL", time(9, 0), HOY)["CALLE 3"] == 8


def test_salida_a_medianoche_usa_la_tarde_y_cruza_el_dia(tiempos):
    minutos = minutos_por_parada(tiempos, REGRESO, "NORMAL", time(0, 0), HOY)
    assert minutos["CALLE 3"] == 8
    assert horas_programadas(HOY, time(0, 0), minutos)["CALLE 3"] == datetime(2026, 12, 1, 0, 8, tzinfo=ZONA)


def test_puntos_segun_el_codigo(tiempos):
    assert set(minutos_por_parada(tiempos, IDA, "H", time(7, 0), HOY)) == {"ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"}
    assert set(minutos_por_parada(tiempos, IDA, "BACHO", time(7, 0), HOY)) == {"ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO"}
    assert set(minutos_por_parada(tiempos, REGRESO, "BACHO", time(15, 0), HOY)) == {"CALLE 3", "L. LINDA", "CUARTOS", "CEBADA", "MAQUINAS"}
    assert minutos_por_parada(tiempos, REGRESO, "CEBADA", time(5, 30), HOY) == {"MAQUINAS": 7, "OFICINA": 11, "ARCOS": 21}
    assert minutos_por_parada(tiempos, REGRESO, "CEBADA", time(5, 52), HOY) == {"MAQUINAS": 7, "OFICINA": 11, "ARCOS": 21}
    assert minutos_por_parada(tiempos, REGRESO, "CEBADA", time(5, 53), HOY) == {}  # la última cebada sale a las 5:52
    assert minutos_por_parada(tiempos, IDA, "OTRO", time(15, 0), HOY) == {}


def test_usa_los_tiempos_vigentes_mas_recientes(tiempos):
    viejo = Tiempo(IDA, "C", time(9, 0), time(23, 59, 59), "ELEKTRA", 99, date(2026, 8, 1))
    nuevo = Tiempo(IDA, "C", time(9, 0), time(23, 59, 59), "ELEKTRA", 11, date(2026, 12, 15))
    assert minutos_por_parada(tiempos + [viejo], IDA, "C", time(15, 0), HOY)["ELEKTRA"] == 8
    assert minutos_por_parada(tiempos + [nuevo], IDA, "C", time(15, 0), date(2026, 12, 20)) == {"ELEKTRA": 11}


def test_delta():
    prog = datetime(2026, 11, 30, 15, 48, tzinfo=ZONA)
    assert delta_min(datetime(2026, 11, 30, 15, 53, tzinfo=ZONA), prog) == 5
    assert delta_min(datetime(2026, 11, 30, 15, 46, tzinfo=ZONA), prog) == -2
    assert delta_min(None, prog) is None and delta_min(prog, None) is None


# ---------- Amarillo ----------

def _pasos(*deltas):
    return [Paso(i, datetime(2026, 11, 30, 15, i, tzinfo=ZONA), d) for i, d in enumerate(deltas, 1)]


def test_ejemplo_de_damaris():
    assert amarillos(_pasos(1, 5, 2)) == {2}  # +1, +5, +2 → el +5


def test_tambien_cuando_va_muy_adelantado():
    assert amarillos(_pasos(2, -2, 1)) == {2}  # va adelantada y 3+ abajo de las dos
    assert amarillos(_pasos(6, -2, 11)) == {2}  # caso 1 de Damaris (2 dic): adelantada entre dos tarde


def test_por_abajo_solo_si_va_adelantada():
    # Eco 13 en BACHO (Damaris, 2 dic): +1 entre +6 y +11 va a su tiempo, no se marca.
    assert amarillos(_pasos(6, 1, 11)) == set()
    assert amarillos(_pasos(4, 0, 3)) == set()  # con 0 tampoco


def test_por_arriba_aunque_las_vecinas_vayan_adelantadas():
    assert amarillos(_pasos(-1, 4, -2)) == {2}  # caso 2 de Damaris (2 dic)


def test_grupo_de_hasta_tres_entre_dos_orillas():
    # Damaris (2 dic): +1, +5, +5, +1 → los dos +5; hasta 3 unidades seguidas.
    assert amarillos(_pasos(1, 5, 5, 1)) == {2, 3}
    assert amarillos(_pasos(1, 5, 5, 5, 1)) == {2, 3, 4}
    assert amarillos(_pasos(1, 5, 4, 1)) == {2, 3}  # cada una 3+ arriba de las dos orillas
    assert amarillos(_pasos(1, 5, 3, 1)) == set()  # el +3 va solo 2 arriba de las orillas: el grupo no cuenta


def test_cuatro_o_mas_seguidas_ya_no_se_marcan():
    assert amarillos(_pasos(1, 5, 5, 5, 5, 1)) == set()


def test_grupo_por_abajo_solo_si_van_adelantadas():
    assert amarillos(_pasos(2, -2, -3, 1)) == {2, 3}
    assert amarillos(_pasos(6, 1, 1, 11)) == set()  # a su tiempo


def test_menos_de_3_no_se_marca():
    assert amarillos(_pasos(2, 4, 2)) == set()  # solo 2 más
    assert amarillos(_pasos(1, 5, 6)) == set()  # mayor que uno y menor que otro


def test_la_primera_y_la_ultima_no_se_marcan_solas():
    assert amarillos(_pasos(1, 5)) == set()
    assert amarillos(_pasos(9, 1, 2)) == set()


def test_orden_de_paso_y_no_de_salida():
    # La checada 2 se capturó con hora más temprana que la 1: el orden real es 2, 1, 3.
    pasos = [
        Paso(1, datetime(2026, 11, 30, 15, 10, tzinfo=ZONA), 6),
        Paso(2, datetime(2026, 11, 30, 15, 5, tzinfo=ZONA), 1),
        Paso(3, datetime(2026, 11, 30, 15, 20, tzinfo=ZONA), 2),
    ]
    assert amarillos(pasos) == {1}


def test_sin_delta_no_cuenta_como_vecina():
    pasos = _pasos(1, 5, None, 2)  # la 3 es origen OTRO: no tiene delta
    assert amarillos(pasos) == {2}


def test_varios_en_el_dia():
    assert amarillos(_pasos(0, 4, 0, 1, -3, 1, 1)) == {2, 5}


# ---------- Color ----------

def test_prioridad_de_colores():
    assert color_celda(True, None, False) == "amarillo"
    assert color_celda(True, "sin_color", False) is None  # la monitorista lo quitó
    assert color_celda(False, "amarillo", False) == "amarillo"  # la monitorista lo puso
    assert color_celda(True, None, True) == "verde"  # verde aprobado gana
    assert color_celda(False, None, False) is None
