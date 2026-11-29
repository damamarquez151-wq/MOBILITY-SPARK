"""Carga los datos fijos de datos/*.csv a la base: ruta, sentidos, paradas, tiempos y unidades.

Se puede correr varias veces: si un dato ya existe lo actualiza, no lo duplica.
De las unidades que ya existen solo se actualiza el `tipo` (no se toca `activa`).
Uso (desde la raíz del repo): python -m scripts.cargar_datos
"""
import csv
from datetime import date, time
from pathlib import Path

from sqlalchemy import Date, Time, bindparam, text

DATOS = Path(__file__).resolve().parents[1] / "datos"
RUTA = "Ruta 04"
SENTIDOS = ["Huixquilucan→Toreo", "Toreo→Huixquilucan"]


def leer(nombre):
    with open(DATOS / nombre, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def si_no(valor):
    return valor.strip().lower() == "si"


def hora(hhmm):
    """'09:00' -> time(9, 0). Python no acepta 24:00, así que el fin del día se guarda como 23:59:59."""
    if hhmm == "24:00":
        return time(23, 59, 59)
    h, m = hhmm.split(":")
    return time(int(h), int(m))


def cargar(con):
    """Carga todo usando la conexión `con` (dentro de una transacción). Regresa cuántas filas leyó de cada CSV."""
    con.execute(text("INSERT INTO ruta (nombre) VALUES (:n) ON CONFLICT (nombre) DO NOTHING"), {"n": RUTA})
    ruta_id = con.execute(text("SELECT id FROM ruta WHERE nombre = :n"), {"n": RUTA}).scalar_one()

    sentido_id = {}
    for nombre in SENTIDOS:
        con.execute(
            text("INSERT INTO sentido (ruta_id, nombre) VALUES (:r, :n) ON CONFLICT (nombre) DO NOTHING"),
            {"r": ruta_id, "n": nombre},
        )
        sentido_id[nombre] = con.execute(text("SELECT id FROM sentido WHERE nombre = :n"), {"n": nombre}).scalar_one()

    paradas = leer("paradas.csv")
    for p in paradas:
        con.execute(
            text(
                "INSERT INTO parada (sentido_id, orden, nombre, lat, lon, radio_m, es_punto_control, es_base) "
                "VALUES (:s, :o, :n, :lat, :lon, :r, :pc, :b) "
                "ON CONFLICT (sentido_id, orden) DO UPDATE SET nombre = excluded.nombre, lat = excluded.lat, "
                "lon = excluded.lon, radio_m = excluded.radio_m, "
                "es_punto_control = excluded.es_punto_control, es_base = excluded.es_base"
            ),
            {
                "s": sentido_id[p["sentido"]], "o": int(p["orden"]), "n": p["nombre"],
                "lat": float(p["lat"]), "lon": float(p["lon"]), "r": int(p["radio_m"]),
                "pc": si_no(p["es_punto_control"]), "b": si_no(p["es_base"]),
            },
        )

    parada_id = {
        (sentido, nombre): pid
        for pid, sentido, nombre in con.execute(
            text("SELECT p.id, s.nombre, p.nombre FROM parada p JOIN sentido s ON s.id = p.sentido_id")
        )
    }

    tiempos = leer("tiempos_programados.csv")
    for t in tiempos:
        con.execute(
            text(
                "INSERT INTO tiempo_programado "
                "(sentido_id, origen, hora_desde, hora_hasta, parada_id, minutos, vigente_desde) "
                "VALUES (:s, :o, :hd, :hh, :p, :m, :v) "
                "ON CONFLICT (sentido_id, origen, hora_desde, parada_id, vigente_desde) "
                "DO UPDATE SET hora_hasta = excluded.hora_hasta, minutos = excluded.minutos"
            ).bindparams(bindparam("hd", type_=Time()), bindparam("hh", type_=Time()), bindparam("v", type_=Date())),
            {
                "s": sentido_id[t["sentido"]], "o": t["origen"],
                "hd": hora(t["hora_desde"]), "hh": hora(t["hora_hasta"]),
                "p": parada_id[(t["sentido"], t["parada"])], "m": int(t["minutos"]),
                "v": date.fromisoformat(t["vigente_desde"]),
            },
        )

    unidades = leer("unidades.csv")
    for u in unidades:
        con.execute(
            text("INSERT INTO unidad (eco, tipo) VALUES (:e, :t) ON CONFLICT (eco) DO UPDATE SET tipo = excluded.tipo"),
            {"e": u["eco"], "t": u["tipo"]},
        )

    return {"paradas": len(paradas), "tiempos": len(tiempos), "unidades": len(unidades)}


def main():
    from backend.app.db import obtener_motor

    with obtener_motor().begin() as con:
        leidos = cargar(con)
        print("Leídos de los CSV:", leidos)
        for tabla in ("ruta", "sentido", "parada", "tiempo_programado", "unidad"):
            total = con.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()
            print(f"  {tabla}: {total} filas en la base")


if __name__ == "__main__":
    main()