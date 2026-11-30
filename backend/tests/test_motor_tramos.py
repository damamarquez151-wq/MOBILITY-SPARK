"""Pruebas de la parte pura del estado por tramos (sin base de datos ni servidor). Horas en minutos."""
from backend.app.motor.tramos import Paso, estado, extras_ahora, extras_proximos, resumen


def test_estados():
    assert [estado(x) for x in (None, -3, 0, 1, 2, 4, 5, 12)] == [
        "sin_datos", "libre", "libre", "libre", "normal", "normal", "trafico", "trafico"]


def test_ahora_ultimas_tres_en_la_ventana():
    viajes = {
        1: {"A": Paso(10, 0), "B": Paso(20, 9)},     # fuera de la ventana (100 − 45 = 55)
        2: {"A": Paso(60, 0), "B": Paso(65, 1)},     # dentro, pero no es de las últimas 3
        3: {"A": Paso(70, 2), "B": Paso(75, 4)},
        4: {"A": Paso(80, 0), "B": Paso(85, 6)},
        5: {"A": Paso(90, 1), "B": Paso(95, 1)},
        6: {"A": Paso(92, 0), "B": Paso(99, 9, pronostico=True)},  # pronóstico: no cuenta en "ahora"
        7: {"A": Paso(96, 0)},                                      # no ha terminado el tramo
    }
    assert extras_ahora(viajes, "A", "B", 100, 45) == [2, 6, 0]


def test_proxima_hora_solo_pronosticos_del_horizonte():
    viajes = {
        1: {"A": Paso(95, 3), "B": Paso(105, 8, pronostico=True)},                     # A real, B pronosticado
        2: {"A": Paso(110, 1, pronostico=True), "B": Paso(150, 2, pronostico=True)},   # los dos pronosticados
        3: {"A": Paso(150, 0, pronostico=True), "B": Paso(170, 9, pronostico=True)},   # después del horizonte
        4: {"A": Paso(80, 0), "B": Paso(90, 9)},                                       # ya pasó (real)
        5: {"A": Paso(85, 2), "B": Paso(100, 4, pronostico=True)},  # pronosticado para "ya", sin capturar: cuenta
    }
    assert extras_proximos(viajes, "A", "B", 100, 60) == [5, 1, 2]


def test_resumen():
    assert resumen([], 4) == {"minutos": None, "extra_min": None, "estado": "sin_datos", "unidades": 0}
    assert resumen([6, 5, 6], 4) == {"minutos": 10, "extra_min": 6, "estado": "trafico", "unidades": 3}
    assert resumen([1, 2], None) == {"minutos": None, "extra_min": 2, "estado": "normal", "unidades": 2}
    assert resumen([-9], 4)["minutos"] == 0  # nunca minutos negativos
