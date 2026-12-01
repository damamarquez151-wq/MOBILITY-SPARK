"""Entrena el pronóstico de retraso (versión 2, por tramos) y guarda sus coeficientes en ia/pronostico_coeficientes.json.

Correr desde la raíz del repo (necesita scikit-learn, ver ia/requirements.txt):
    pip install -r ia/requirements.txt
    python ia/entrenar_pronostico.py                       # con ia/datos/checadas_historial.csv
    python ia/entrenar_pronostico.py otro_historial.csv    # p. ej. el CSV del historial del sistema

Datos: una fila por checada capturada, SIN nombres de personas:
    fecha, sentido, eco, origen, salida, punto, hora_real, hora_programada, delta_min
El CSV inicial salió de los Excels de Damaris del 3 al 7 de noviembre.

Dos regresiones lineales (Ridge), con los rasgos de backend/app/motor/pronostico.py:
- tramo: lo de más entre dos puntos seguidos (diferencia en B − diferencia en A).
- inicio: la diferencia en el primer punto de un viaje (para viajes sin capturas).

Evaluación: se deja fuera un día completo, se entrena con los demás y se pronostica ese día simulando que
la monitorista lleva capturados 0, 1, 2… puntos de cada viaje; se repite con cada día. Se compara contra
lo simple: "sigue con el mismo retraso que traía" (con checadas) y "el promedio de ese punto" (sin checadas).
"""
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from backend.app.motor.pronostico import (  # noqa: E402
    UNIDADES_TRAFICO, VENTANA_TRAFICO_MIN, Lineal, Modelo, rasgos_inicio, rasgos_tramo, trafico,
)

PUNTOS = {  # puntos de control en orden de ruta (datos/paradas.csv)
    "Huixquilucan→Toreo": ["ELEKTRA", "EDAYO", "MIRADOR", "ARCOS", "BACHO", "OFICINA", "MAQUINAS", "CANOA"],
    "Toreo→Huixquilucan": ["CALLE 3", "L. LINDA", "CUARTOS", "CEBADA", "MAQUINAS", "OFICINA", "ARCOS"],
}
ALFA = 1.0  # regularización (Ridge): evita coeficientes exagerados con pocos datos


def minuto(texto: str) -> int:
    """Minuto del día de operación (4:00–3:59): 0:30 va después de 23:59."""
    h, m = map(int, texto.split(":"))
    return h * 60 + m + (1440 if h < 4 else 0)


def es_tarde(salida: str) -> bool:
    return not (4 * 60 <= minuto(salida) < 9 * 60)


def leer_viajes(filas: list) -> dict:
    """{(fecha, sentido, eco, salida, origen): {punto: (minuto real, delta)}}"""
    viajes = defaultdict(dict)
    for f in filas:
        viajes[(f["fecha"], f["sentido"], f["eco"], f["salida"], f["origen"])][f["punto"]] = (
            minuto(f["hora_real"]), int(f["delta_min"]))
    return viajes


def historial(viajes: dict):
    """Pasadas por punto y por tramo de cada (fecha, sentido), para el tráfico de ahorita."""
    por_punto, por_tramo = defaultdict(list), defaultdict(list)
    for (fecha, sentido, *_), pasos in viajes.items():
        orden = PUNTOS[sentido]
        for p, (t, d) in pasos.items():
            por_punto[(fecha, sentido, p)].append((t, d))
        for a, b in zip(orden, orden[1:]):
            if a in pasos and b in pasos:
                por_tramo[(fecha, sentido, a, b)].append((pasos[b][0], pasos[b][1] - pasos[a][1]))
    return por_punto, por_tramo


def columnas_tramo() -> list:
    base = ["tarde", "reciente", "sin_reciente"]
    return base + [f"tramo:{s}:{a}>{b}" for s, o in PUNTOS.items() for a, b in zip(o, o[1:])]


def columnas_inicio() -> list:
    base = ["tarde", "trafico", "sin_trafico"]
    return base + [f"punto:{s}:{p}" for s, o in PUNTOS.items() for p in o]


def matriz(rasgos: list, columnas: list) -> np.ndarray:
    idx = {c: i for i, c in enumerate(columnas)}
    X = np.zeros((len(rasgos), len(columnas)))
    for fila, r in enumerate(rasgos):
        for k, v in r.items():
            X[fila, idx[k]] = v
    return X


def entrenar(viajes: dict, claves: list, por_punto: dict, por_tramo: dict) -> Modelo:
    rt, yt, ri, yi = [], [], [], []
    for k in claves:
        fecha, sentido, _, salida, _ = k
        pasos, orden, tarde = viajes[k], PUNTOS[sentido], es_tarde(salida)
        for a, b in zip(orden, orden[1:]):
            if a in pasos and b in pasos:
                rec = trafico(por_tramo[(fecha, sentido, a, b)], pasos[a][0], VENTANA_TRAFICO_MIN)
                rt.append(rasgos_tramo(sentido, a, b, tarde, rec))
                yt.append(pasos[b][1] - pasos[a][1])
        primero = next(p for p in orden if p in pasos)
        traf = trafico(por_punto[(fecha, sentido, primero)], minuto(salida), VENTANA_TRAFICO_MIN)
        ri.append(rasgos_inicio(sentido, primero, tarde, traf))
        yi.append(pasos[primero][1])
    ct, ci = columnas_tramo(), columnas_inicio()
    mt = Ridge(alpha=ALFA).fit(matriz(rt, ct), yt)
    mi = Ridge(alpha=ALFA).fit(matriz(ri, ci), yi)
    return Modelo(Lineal(float(mt.intercept_), dict(zip(ct, map(float, mt.coef_)))),
                  Lineal(float(mi.intercept_), dict(zip(ci, map(float, mi.coef_)))))


def evaluar(modelo: Modelo, viajes: dict, claves: list, por_punto: dict, por_tramo: dict, promedio: dict) -> dict:
    """Errores absolutos (min) del modelo y de lo simple, simulando 0, 1, 2… puntos capturados."""
    err = {"con_dato": {"modelo": [], "mismo_retraso": []}, "sin_dato": {"modelo": [], "promedio_del_punto": []}}
    for k in claves:
        fecha, sentido, _, salida, _ = k
        pasos, orden = viajes[k], PUNTOS[sentido]
        capturados = [p for p in orden if p in pasos]
        for n in range(len(capturados)):
            hechos = capturados[:n]
            ahora = pasos[hechos[-1]][0] if hechos else minuto(salida)
            pron = modelo.pronosticar(
                sentido, orden, es_tarde(salida), {p: pasos[p][1] for p in hechos}, capturados[n:],
                lambda a, b: trafico(por_tramo[(fecha, sentido, a, b)], ahora, VENTANA_TRAFICO_MIN),
                lambda p: trafico(por_punto[(fecha, sentido, p)], ahora, VENTANA_TRAFICO_MIN))
            for punto, delta, _ in pron:
                real = pasos[punto][1]
                if hechos:
                    err["con_dato"]["modelo"].append(abs(real - delta))
                    err["con_dato"]["mismo_retraso"].append(abs(real - pasos[hechos[-1]][1]))
                else:
                    err["sin_dato"]["modelo"].append(abs(real - delta))
                    err["sin_dato"]["promedio_del_punto"].append(abs(real - promedio[(sentido, punto)]))
    return err


def main(archivo: Path) -> None:
    with open(archivo, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    viajes = leer_viajes(filas)
    por_punto, por_tramo = historial(viajes)
    dias = sorted({k[0] for k in viajes})

    total = {"con_dato": defaultdict(list), "sin_dato": defaultdict(list)}
    por_dia = []
    for dia in dias:
        entrena = [k for k in viajes if k[0] != dia]
        prueba = [k for k in viajes if k[0] == dia]
        promedio = defaultdict(list)
        for k in entrena:
            for p, (_, d) in viajes[k].items():
                promedio[(k[1], p)].append(d)
        promedio = {c: float(np.mean(v)) for c, v in promedio.items()}
        err = evaluar(entrenar(viajes, entrena, por_punto, por_tramo), viajes, prueba, por_punto, por_tramo, promedio)
        for caso, d in err.items():
            for nombre, lista in d.items():
                total[caso][nombre] += lista
        por_dia.append({"dia": dia, "error_modelo_con_dato_min": round(float(np.mean(err["con_dato"]["modelo"])), 2),
                        "error_simple_con_dato_min": round(float(np.mean(err["con_dato"]["mismo_retraso"])), 2)})
    evaluacion = {caso: {n: round(float(np.mean(v)), 2) for n, v in d.items()} for caso, d in total.items()}
    dentro_3 = float(np.mean(np.array(total["con_dato"]["modelo"]) <= 3))

    final = entrenar(viajes, list(viajes), por_punto, por_tramo)
    redondo = lambda lin: {"intercepto": round(lin.intercepto, 4),  # noqa: E731
                           "coeficientes": {c: round(v, 4) for c, v in lin.coeficientes.items()}}
    resultado = {
        "descripcion": "Pronóstico de retraso por tramos (2 regresiones lineales Ridge). Ver ia/README.md.",
        "version": 2,
        "entrenado_el": date.today().isoformat(),
        "datos": {"archivo": archivo.name, "dias": dias, "checadas": len(filas), "viajes": len(viajes)},
        "ventana_trafico_min": VENTANA_TRAFICO_MIN,
        "unidades_trafico": UNIDADES_TRAFICO,
        "error_promedio_min": evaluacion,
        "con_dato_acierta_a_3_min_o_menos": round(dentro_3, 3),
        "por_dia": por_dia,
        "tramo": redondo(final.tramo),
        "inicio": redondo(final.inicio),
    }
    destino = RAIZ / "ia" / "pronostico_coeficientes.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(filas)} checadas, {len(viajes)} viajes, {len(dias)} días")
    print("Error promedio (minutos), dejando fuera un día a la vez:")
    for caso, d in evaluacion.items():
        print(f"  {caso}: " + ", ".join(f"{k} {v}" for k, v in d.items()))
    print(f"  con dato, a 3 min o menos: {dentro_3:.0%}")
    print(f"Guardado en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "ia" / "datos" / "checadas_historial.csv")
