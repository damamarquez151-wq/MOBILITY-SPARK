"""Valida que los CSV semilla de datos/ sean coherentes con el contrato (CONTEXTO_IA.md, sección 5)."""
import csv
from collections import defaultdict
from pathlib import Path

DATOS = Path(__file__).resolve().parents[2] / "datos"
IDA = "Huixquilucan→Toreo"
REGRESO = "Toreo→Huixquilucan"

PUNTOS_IDA = ["ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"]
PUNTOS_REGRESO = ["CALLE 3", "L. LINDA", "CUARTOS", "CEBADA", "MAQUINAS", "OFICINA", "ARCOS"]


def leer(nombre):
    with open(DATOS / nombre, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def paradas_de(sentido):
    filas = [p for p in leer("paradas.csv") if p["sentido"] == sentido]
    return sorted(filas, key=lambda p: int(p["orden"]))


def a_minutos(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def test_puntos_de_control_en_orden():
    for sentido, esperados in ((IDA, PUNTOS_IDA), (REGRESO, PUNTOS_REGRESO)):
        puntos = [p["nombre"] for p in paradas_de(sentido) if p["es_punto_control"] == "si"]
        assert puntos == esperados, sentido


def test_cada_sentido_empieza_y_termina_en_base():
    for sentido, inicio, fin in ((IDA, "BASE C", "BASE A"), (REGRESO, "BASE A", "BASE C")):
        paradas = paradas_de(sentido)
        assert paradas[0]["nombre"] == inicio and paradas[0]["es_base"] == "si"
        assert paradas[-1]["nombre"] == fin and paradas[-1]["es_base"] == "si"


def test_coordenadas_dentro_de_la_zona_de_la_ruta():
    for p in leer("paradas.csv") + leer("paradas_ramales.csv"):
        assert 19.30 < float(p["lat"]) < 19.50, p["nombre"]
        assert -99.40 < float(p["lon"]) < -99.20, p["nombre"]
        assert int(p["radio_m"]) > 0


def test_tiempos_solo_en_puntos_de_control_de_su_sentido():
    control = {
        (p["sentido"], p["nombre"]) for p in leer("paradas.csv") if p["es_punto_control"] == "si"
    }
    for t in leer("tiempos_programados.csv"):
        assert (t["sentido"], t["parada"]) in control, t


def test_minutos_crecen_en_el_orden_de_la_ruta():
    orden = {(p["sentido"], p["nombre"]): int(p["orden"]) for p in leer("paradas.csv")}
    grupos = defaultdict(list)
    for t in leer("tiempos_programados.csv"):
        clave = (t["sentido"], t["origen"], t["hora_desde"], t["vigente_desde"])
        grupos[clave].append((orden[(t["sentido"], t["parada"])], int(t["minutos"])))
    for clave, filas in grupos.items():
        minutos = [m for _, m in sorted(filas)]
        assert minutos == sorted(set(minutos)), clave


def test_franjas_cubren_de_4_a_24_sin_huecos():
    franjas = defaultdict(set)
    for t in leer("tiempos_programados.csv"):
        franjas[(t["sentido"], t["origen"], t["vigente_desde"])].add(
            (a_minutos(t["hora_desde"]), a_minutos(t["hora_hasta"]))
        )
    for clave, rangos in franjas.items():
        if clave[1] == "CEBADA":
            continue  # solo primeras salidas (la última 5:52), ver test_cebada_solo_hasta_las_5_52
        rangos = sorted(rangos)
        assert rangos[0][0] == a_minutos("04:00"), clave
        assert rangos[-1][1] == a_minutos("24:00"), clave
        for (_, fin), (inicio, _) in zip(rangos, rangos[1:]):
            assert fin == inicio, clave


def test_minutos_vigentes_confirmados_por_damaris():
    tiempos = leer("tiempos_programados.csv")

    def minutos(sentido, origen, desde):
        filas = [t for t in tiempos if (t["sentido"], t["origen"], t["hora_desde"]) == (sentido, origen, desde)]
        return [int(t["minutos"]) for t in filas]

    assert minutos(IDA, "C", "04:00") == [6, 13, 20, 22, 25, 32, 38, 40]
    assert minutos(IDA, "C", "09:00") == [8, 15, 23, 26, 30, 36, 42, 44]
    assert minutos(REGRESO, "NORMAL", "04:00") == [6, 16, 22, 30, 37, 41, 50]
    assert minutos(REGRESO, "NORMAL", "09:00") == [8, 18, 24, 32, 39, 43, 52]


def test_codigos_y_puntos_por_codigo():
    puntos = defaultdict(set)
    for t in leer("tiempos_programados.csv"):
        puntos[(t["sentido"], t["origen"])].add(t["parada"])
    assert set(puntos) == {
        (IDA, "C"), (IDA, "H"), (IDA, "I"), (IDA, "BACHO"),
        (REGRESO, "NORMAL"), (REGRESO, "H"), (REGRESO, "I"), (REGRESO, "BACHO"), (REGRESO, "CEBADA"),
    }
    assert puntos[(IDA, "H")] == set(PUNTOS_IDA[3:])  # entra en ARCOS
    assert puntos[(IDA, "I")] == set(PUNTOS_IDA[1:])  # entra en EDAYO
    assert puntos[(IDA, "BACHO")] == set(PUNTOS_IDA[:5])  # hasta BACHO
    assert puntos[(REGRESO, "BACHO")] == set(PUNTOS_REGRESO[:5])  # hasta MAQUINAS
    assert puntos[(REGRESO, "CEBADA")] == {"MAQUINAS", "OFICINA", "ARCOS"}


def test_dos_franjas_mañana_y_tarde():
    franjas = {(t["hora_desde"], t["hora_hasta"]) for t in leer("tiempos_programados.csv")}
    assert franjas == {("04:00", "09:00"), ("09:00", "24:00"), ("04:00", "24:00"), ("04:00", "05:53")}


def test_cebada_solo_hasta_las_5_52():  # Damaris, 29 nov: la última cebada sale a las 5:52
    cebada = [t for t in leer("tiempos_programados.csv") if t["origen"] == "CEBADA"]
    assert {(t["hora_desde"], t["hora_hasta"]) for t in cebada} == {("04:00", "05:53")}
    assert [int(t["minutos"]) for t in cebada] == [7, 11, 21]
