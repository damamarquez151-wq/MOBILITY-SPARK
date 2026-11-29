"""Entrena el pronóstico de retraso y guarda sus coeficientes en ia/pronostico_coeficientes.json.

Correr desde la raíz del repo (necesita scikit-learn, ver ia/requirements.txt):
    pip install -r ia/requirements.txt
    python ia/entrenar_pronostico.py                       # con ia/datos/checadas_historial.csv
    python ia/entrenar_pronostico.py otro_historial.csv    # p. ej. el CSV del historial del sistema

Datos: una fila por checada capturada, SIN nombres de personas:
    fecha, sentido, eco, origen, salida, punto, hora_real, hora_programada, delta_min
El CSV inicial salió de los Excels de Damaris del 3 al 7 de noviembre (horario vigente desde el 3).

Cómo se arma cada ejemplo (igual que en el servidor, con backend/app/motor/pronostico.py):
para cada viaje se simula el momento en que la monitorista lleva capturados 0, 1, 2… puntos; desde ahí
se pronostica cada punto que falta. "Ahora" es la hora del último punto capturado (o la salida).

Evaluación: se deja fuera un día completo, se entrena con los demás y se mide el error en ese día;
se repite con cada día. Se compara contra lo más simple: "sigue con el mismo retraso que traía".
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
    UNIDADES_TRAFICO, VENTANA_TRAFICO_MIN, Situacion, nombres_rasgos, pendientes, rasgos, trafico,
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


def ejemplos(filas: list) -> list:
    """[(fecha, situacion, delta_real, delta_ultimo_o_None)] para cada punto pronosticable."""
    por_dia = defaultdict(list)
    for f in filas:
        por_dia[(f["fecha"], f["sentido"])].append(f)
    salida = []
    for (fecha, sentido), lista in por_dia.items():
        pasadas = defaultdict(list)  # punto → [(minuto real, delta)]
        viajes = defaultdict(dict)   # viaje → {punto: fila}
        for f in lista:
            pasadas[f["punto"]].append((minuto(f["hora_real"]), int(f["delta_min"])))
            viajes[(f["eco"], f["salida"], f["origen"])][f["punto"]] = f
        puntos = PUNTOS[sentido]
        for (_, sal, _), por_punto in viajes.items():
            capturados = sorted(por_punto, key=puntos.index)
            # Momentos: sin nada capturado, y después de cada punto capturado.
            for k in range(len(capturados) + 1):
                hechos = capturados[:k]
                capturas = {p: int(por_punto[p]["delta_min"]) for p in hechos}
                ahora = minuto(por_punto[hechos[-1]]["hora_real"]) if hechos else minuto(sal)
                for punto, delta, pasos in pendientes(puntos, capturas, capturados[k:]):
                    s = Situacion(sentido, punto, es_tarde(sal), delta, pasos,
                                  trafico(pasadas[punto], ahora, VENTANA_TRAFICO_MIN))
                    salida.append((fecha, s, int(por_punto[punto]["delta_min"])))
    return salida


def matriz(lista: list, columnas: list) -> np.ndarray:
    idx = {c: i for i, c in enumerate(columnas)}
    X = np.zeros((len(lista), len(columnas)))
    for fila, (_, s, _) in enumerate(lista):
        for k, v in rasgos(s).items():
            X[fila, idx[k]] = v
    return X


def main(archivo: Path) -> None:
    with open(archivo, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    datos = ejemplos(filas)
    columnas = nombres_rasgos(PUNTOS)
    X = matriz(datos, columnas)
    y = np.array([d for _, _, d in datos], dtype=float)
    fechas = np.array([f for f, _, _ in datos])
    tiene = np.array([s.delta_ultimo is not None for _, s, _ in datos])

    # Evaluación dejando fuera un día a la vez.
    err = {"con_dato": {"modelo": [], "mismo_retraso": []}, "sin_dato": {"modelo": [], "promedio_del_punto": []}}
    por_dia = []
    for dia in sorted(set(fechas)):
        tr, te = fechas != dia, fechas == dia
        pred = Ridge(alpha=ALFA).fit(X[tr], y[tr]).predict(X[te])
        e_mod = np.abs(y[te] - pred)
        # Lo simple: con dato, el mismo retraso que traía; sin dato, el promedio de ese punto en los otros días.
        promedio = defaultdict(list)
        for (_, s, d), usar in zip(datos, tr):
            if usar:
                promedio[(s.sentido, s.punto)].append(d)
        simple = np.array([s.delta_ultimo if s.delta_ultimo is not None else np.mean(promedio[(s.sentido, s.punto)])
                           for (_, s, _), usar in zip(datos, te) if usar])
        e_simple = np.abs(y[te] - simple)
        t = tiene[te]
        err["con_dato"]["modelo"] += list(e_mod[t]); err["con_dato"]["mismo_retraso"] += list(e_simple[t])
        err["sin_dato"]["modelo"] += list(e_mod[~t]); err["sin_dato"]["promedio_del_punto"] += list(e_simple[~t])
        por_dia.append({"dia": dia, "error_modelo_min": round(float(e_mod.mean()), 2),
                        "error_simple_min": round(float(e_simple.mean()), 2), "ejemplos": int(te.sum())})
    evaluacion = {caso: {k: round(float(np.mean(v)), 2) for k, v in d.items()} for caso, d in err.items()}
    dentro_3 = float(np.mean(np.array(err["con_dato"]["modelo"]) <= 3))

    final = Ridge(alpha=ALFA).fit(X, y)
    resultado = {
        "descripcion": "Pronóstico de retraso por punto (regresión lineal Ridge). Ver ia/README.md.",
        "entrenado_el": date.today().isoformat(),
        "datos": {"archivo": archivo.name, "dias": sorted(set(fechas)), "checadas": len(filas), "ejemplos": len(datos)},
        "ventana_trafico_min": VENTANA_TRAFICO_MIN,
        "unidades_trafico": UNIDADES_TRAFICO,
        "error_promedio_min": evaluacion,
        "con_dato_acierta_a_3_min_o_menos": round(dentro_3, 3),
        "por_dia": por_dia,
        "intercepto": round(float(final.intercept_), 4),
        "coeficientes": {c: round(float(v), 4) for c, v in zip(columnas, final.coef_)},
    }
    destino = RAIZ / "ia" / "pronostico_coeficientes.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(filas)} checadas → {len(datos)} ejemplos de {len(set(fechas))} días")
    print("Error promedio (minutos), dejando fuera un día a la vez:")
    for caso, d in evaluacion.items():
        print(f"  {caso}: " + ", ".join(f"{k} {v}" for k, v in d.items()))
    print(f"  con dato, a 3 min o menos: {dentro_3:.0%}")
    print(f"Guardado en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "ia" / "datos" / "checadas_historial.csv")
