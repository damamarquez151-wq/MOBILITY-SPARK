"""El motor contra los Excel reales de Damaris: tarde del 3, 4 y 5 de noviembre y el 26 de octubre completo.

`datos/excel_nov_tarde.csv` se sacó de las hojas "checadas" (hora real que capturó la
monitorista) y "tiempos" (hora programada y delta que calcularon las fórmulas). Solo trae
eco, horas y deltas: nada de nombres. Es la evidencia de que el sistema calcula igual
que el Excel (Definición de Terminado, US3 y US24).

`datos/excel_oct26.csv` (Lili) es el 26 de octubre completo: mañana y tarde, con CEBADA, BACHO,
H (San José) e I (Canales). Mismas columnas, sin nombres.
"""
import csv
from datetime import date, time
from pathlib import Path

import pytest

from backend.app.motor.calculo import (
    Tiempo, delta_min, en_jornada, horas_programadas, leer_hora, minutos_por_parada, texto_hora,
)

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]

# Celdas del Excel cuyo delta NO cuadra ni con sus propias horas (real − programada):
# se escribieron a mano encima de la fórmula o se corrompieron. Es el problema que resuelve
# el sistema; se documenta como evidencia. En las 5, el motor da real − programada.
CELDAS_CORROMPIDAS_EN_EXCEL = {
    ("2026-11-03", "Toreo→Huixquilucan", "102", "16:40", "CUARTOS"),  # Excel +7, real 17:20 − 17:04 = +16
    ("2026-11-04", "Huixquilucan→Toreo", "18", "10:06", "ARCOS"),  # Excel +1, 10:34 − 10:32 = +2
    ("2026-11-04", "Huixquilucan→Toreo", "26", "14:08", "CANOA"),  # Excel +4, 15:05 − 14:52 = +13
    ("2026-11-04", "Toreo→Huixquilucan", "205", "13:36", "CALLE 3"),  # Excel −3, 13:47 − 13:44 = +3
    ("2026-11-05", "Toreo→Huixquilucan", "100", "15:10", "OFICINA"),  # Excel +11, 16:17 − 15:53 = +24
}


def _t(texto):
    return time(23, 59, 59) if texto == "24:00" else time(*map(int, texto.split(":")))


@pytest.fixture(scope="module")
def tiempos():
    with open(RAIZ / "datos" / "tiempos_programados.csv", encoding="utf-8", newline="") as f:
        return [
            Tiempo(r["sentido"], r["origen"], _t(r["hora_desde"]), _t(r["hora_hasta"]), r["parada"],
                   int(r["minutos"]), date.fromisoformat(r["vigente_desde"]))
            for r in csv.DictReader(f)
        ]


@pytest.fixture(scope="module")
def casos():
    with open(AQUI / "datos" / "excel_nov_tarde.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _calcular(tiempos, c):
    fecha, salida = date.fromisoformat(c["fecha"]), leer_hora(c["salida"])
    minutos = minutos_por_parada(tiempos, c["sentido"], c["origen"], salida, fecha)
    programada = horas_programadas(fecha, salida, minutos)[c["punto"]]
    return programada, delta_min(en_jornada(fecha, leer_hora(c["hora_real"])), programada)


def test_hay_suficientes_casos(casos):
    assert len(casos) > 3000
    assert {c["fecha"] for c in casos} == {"2026-11-03", "2026-11-04", "2026-11-05"}


def test_hora_programada_igual_que_el_excel(tiempos, casos):
    distintas = [c for c in casos if texto_hora(_calcular(tiempos, c)[0]) != c["programada_excel"]]
    assert distintas == []


def _clave(c):
    return (c["fecha"], c["sentido"], c["eco"], c["salida"], c["punto"])


def test_delta_igual_que_el_excel_salvo_celdas_corrompidas(tiempos, casos):
    distintos = {_clave(c) for c in casos if _calcular(tiempos, c)[1] != int(c["delta_excel"])}
    assert distintos == CELDAS_CORROMPIDAS_EN_EXCEL  # 5 de más de 3,000


def test_en_las_celdas_corrompidas_el_motor_da_real_menos_programada(tiempos, casos):
    for c in casos:
        if _clave(c) in CELDAS_CORROMPIDAS_EN_EXCEL:
            fecha = date.fromisoformat(c["fecha"])
            esperado = delta_min(en_jornada(fecha, leer_hora(c["hora_real"])), en_jornada(fecha, leer_hora(c["programada_excel"])))
            assert _calcular(tiempos, c)[1] == esperado


# ---------- 26 de octubre completo (mañana y tarde) ----------

# El horario vigente empezó el 26 de octubre (Damaris, 29 nov): el 26-oct se calcula con su propia fecha.

# Celdas donde el Excel está mal (encontradas por Lili, revisadas una por una):
PROGRAMADA_MAL_EN_EXCEL_OCT = {
    # Escrita a mano encima de la fórmula (tiempos!L10 = 4:40 fijo); el motor da 4:39.
    ("Huixquilucan→Toreo", "12", "04:02", "BACHO"),
    # La fórmula de MIRADOR no tiene el caso "bachilleres": usa +23 (tarde) en lugar de +20 (mañana).
    # Damaris confirmó +20 (29 nov): con +23 MIRADOR quedaría programado después de ARCOS (+22).
    ("Huixquilucan→Toreo", "49", "06:02", "MIRADOR"),
    ("Huixquilucan→Toreo", "55", "06:20", "MIRADOR"),
    ("Huixquilucan→Toreo", "16", "06:27", "MIRADOR"),
    ("Huixquilucan→Toreo", "67", "06:47", "MIRADOR"),
    ("Huixquilucan→Toreo", "210", "08:00", "MIRADOR"),
    ("Huixquilucan→Toreo", "65", "08:30", "MIRADOR"),
}
# Delta que no cuadra ni con su propia resta (real − programada del Excel).
DELTA_CORROMPIDO_EN_EXCEL_OCT = {
    ("Toreo→Huixquilucan", "119", "13:04", "CUARTOS"),  # Excel +8, 13:34 − 13:28 = +6
    ("Toreo→Huixquilucan", "98", "13:52", "MAQUINAS"),  # Excel +1, 14:40 − 14:31 = +9
}


@pytest.fixture(scope="module")
def casos_oct():
    with open(AQUI / "datos" / "excel_oct26.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _calcular_oct(tiempos, c):
    return _calcular(tiempos, c)


def _clave_oct(c):
    return (c["sentido"], c["eco"], c["salida"], c["punto"])


def test_oct_cubre_el_dia_completo(casos_oct):
    assert len(casos_oct) > 1700
    salidas = [leer_hora(c["salida"]) for c in casos_oct]
    assert min(salidas) < time(5, 0) and max(salidas) > time(20, 0)  # mañana y tarde
    assert {c["origen"] for c in casos_oct} >= {"C", "NORMAL", "BACHO", "H", "I", "CEBADA"}


def test_oct_hora_programada_igual_que_el_excel(tiempos, casos_oct):
    distintas = {_clave_oct(c) for c in casos_oct if texto_hora(_calcular_oct(tiempos, c)[0]) != c["programada_excel"]}
    assert distintas == PROGRAMADA_MAL_EN_EXCEL_OCT  # 7 de 1,706


def test_oct_delta_igual_que_el_excel_salvo_sus_errores(tiempos, casos_oct):
    distintos = {_clave_oct(c) for c in casos_oct if _calcular_oct(tiempos, c)[1] != int(c["delta_excel"])}
    assert distintos == PROGRAMADA_MAL_EN_EXCEL_OCT | DELTA_CORROMPIDO_EN_EXCEL_OCT  # 9 de 1,706


def test_oct_en_los_errores_el_motor_da_lo_correcto(tiempos, casos_oct):
    for c in casos_oct:
        programada, delta = _calcular_oct(tiempos, c)
        fecha = date.fromisoformat(c["fecha"])
        real = en_jornada(fecha, leer_hora(c["hora_real"]))
        if _clave_oct(c) in DELTA_CORROMPIDO_EN_EXCEL_OCT:
            # Con la misma programada que el Excel, el motor sí hace bien la resta.
            assert texto_hora(programada) == c["programada_excel"]
            assert delta == delta_min(real, programada)
        if _clave_oct(c) in PROGRAMADA_MAL_EN_EXCEL_OCT and c["punto"] == "MIRADOR":
            # BACHO usa los minutos de C: en la mañana MIRADOR es salida + 20.
            salida = en_jornada(fecha, leer_hora(c["salida"]))
            assert (programada - salida).total_seconds() == 20 * 60
