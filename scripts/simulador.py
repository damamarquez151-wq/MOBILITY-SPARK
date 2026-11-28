"""Simulador de camiones: manda posiciones GPS falsas al backend para probar y para la demo.

Dos modos:
  viaje   Inventa un viaje por la ruta usando las paradas (datos/paradas.csv) y los
          minutos programados (datos/tiempos_programados.csv). Con --lentitud y
          --retraso se hace llegar tarde (o temprano) a propósito.
  csv     Repite un recorrido grabado en campo: columnas dispositivo_id, fecha_hora,
          lat, lon, velocidad.

Ejemplos (desde la raíz del repo, con el backend corriendo en otra terminal):
  python scripts/simulador.py viaje --dispositivo tel-07 --sentido ida --salida 15:40
  python scripts/simulador.py viaje --dispositivo tel-08 --sentido regreso --salida 16:05 --lentitud 1.3
  python scripts/simulador.py viaje --dispositivo tel-07 --sentido ida --salida 15:40 --seco > viaje.csv
  python scripts/simulador.py csv recorridos/martes.csv --tiempo-real --acelerar 10

Solo usa la librería estándar de Python.
"""
import argparse
import csv
import json
import math
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "datos"
ZONA = ZoneInfo("America/Mexico_City")
SENTIDOS = {"ida": "Huixquilucan→Toreo", "regreso": "Toreo→Huixquilucan"}
CODIGOS = {"ida": ("C", "BACHO"), "regreso": ("NORMAL", "H", "I", "BACHO")}
CODIGO_DEFECTO = {"ida": "C", "regreso": "NORMAL"}
CORTE_TARDE = "09:00"  # franjas: mañana 4:00-8:59, tarde 9:00-23:59


@dataclass(frozen=True)
class Punto:
    fecha_hora: datetime
    lat: float
    lon: float
    velocidad: float  # km/h


def distancia_m(lat1, lon1, lat2, lon2):
    r = 6371000
    a, b = math.radians(lat1), math.radians(lat2)
    da, db = b - a, math.radians(lon2 - lon1)
    h = math.sin(da / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(db / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _leer(nombre):
    with open(DATOS / nombre, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def paradas(sentido):
    filas = [p for p in _leer("paradas.csv") if p["sentido"] == SENTIDOS[sentido]]
    return sorted(filas, key=lambda p: int(p["orden"]))


def minutos_programados(sentido, codigo, salida):
    """{parada: minutos} para el código y la franja de la hora de salida."""
    hora = salida.strftime("%H:%M")
    if hora < "04:00":  # de 0:00 a 3:59 cuenta como tarde del día anterior
        hora = "23:59"
    resultado = {}
    for t in _leer("tiempos_programados.csv"):
        if t["sentido"] == SENTIDOS[sentido] and t["origen"] == codigo and t["hora_desde"] <= hora < t["hora_hasta"]:
            resultado[t["parada"]] = int(t["minutos"])
    if not resultado:
        raise ValueError(f"No hay minutos para {codigo} ({sentido}) a las {hora}")
    return resultado


def plan_de_viaje(sentido, codigo, salida, lentitud=1.0, retraso_min=0.0):
    """Lista de (segundos desde la salida, lat, lon) para cada parada del recorrido.

    Las paradas de control quedan a sus minutos programados × lentitud (+ retraso);
    las demás se reparten por distancia entre las de control. El viaje termina en la
    última parada de control (BACHO llega hasta su último punto) o en la base final.
    """
    lista = paradas(sentido)
    minutos = minutos_programados(sentido, codigo, salida)
    ultimo_control = max(i for i, p in enumerate(lista) if p["nombre"] in minutos)
    if codigo == "BACHO":
        lista = lista[: ultimo_control + 1]
    acumulado = [0.0]
    for a, b in zip(lista, lista[1:]):
        acumulado.append(acumulado[-1] + distancia_m(float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])))
    anclas = {0: 0.0}
    for i, p in enumerate(lista):
        if p["nombre"] in minutos:
            anclas[i] = (minutos[p["nombre"]] * lentitud + retraso_min) * 60
    indices = sorted(anclas)
    tiempos = [0.0] * len(lista)
    for i0, i1 in zip(indices, indices[1:]):
        for i in range(i0, i1 + 1):
            fraccion = (acumulado[i] - acumulado[i0]) / ((acumulado[i1] - acumulado[i0]) or 1)
            tiempos[i] = anclas[i0] + fraccion * (anclas[i1] - anclas[i0])
    # Después del último control (hasta la base): misma velocidad del último tramo.
    i0, i1 = indices[-2], indices[-1]
    velocidad = (acumulado[i1] - acumulado[i0]) / max(anclas[i1] - anclas[i0], 1)
    for i in range(i1 + 1, len(lista)):
        tiempos[i] = anclas[i1] + (acumulado[i] - acumulado[i1]) / velocidad
    return [(t, float(p["lat"]), float(p["lon"])) for t, p in zip(tiempos, lista)]


def generar_viaje(sentido, codigo, salida, intervalo_s=10, lentitud=1.0, retraso_min=0.0, ruido_m=0.0, semilla=None):
    """Posiciones cada `intervalo_s` segundos sobre la ruta (líneas rectas entre paradas)."""
    plan = plan_de_viaje(sentido, codigo, salida, lentitud, retraso_min)
    azar = random.Random(semilla)
    puntos, t, tramo = [], 0.0, 0
    fin = plan[-1][0]
    while t <= fin:
        while tramo < len(plan) - 2 and t > plan[tramo + 1][0]:
            tramo += 1
        (t0, la0, lo0), (t1, la1, lo1) = plan[tramo], plan[tramo + 1]
        f = 0.0 if t1 == t0 else min(max((t - t0) / (t1 - t0), 0.0), 1.0)
        lat, lon = la0 + f * (la1 - la0), lo0 + f * (lo1 - lo0)
        kmh = distancia_m(la0, lo0, la1, lo1) / max(t1 - t0, 1) * 3.6
        if ruido_m:
            lat += azar.gauss(0, ruido_m) / 111_320
            lon += azar.gauss(0, ruido_m) / (111_320 * math.cos(math.radians(lat)))
        puntos.append(Punto(salida + timedelta(seconds=t), round(lat, 6), round(lon, 6), round(kmh, 1)))
        t += intervalo_s
    return puntos


def leer_recorrido(ruta_csv):
    """Recorrido grabado: dispositivo_id, fecha_hora (ISO; sin zona = hora de CDMX), lat, lon, velocidad."""
    filas = []
    with open(ruta_csv, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            fecha = datetime.fromisoformat(fila["fecha_hora"])
            if fecha.tzinfo is None:
                fecha = fecha.replace(tzinfo=ZONA)
            vel = fila.get("velocidad") or ""
            filas.append((fila["dispositivo_id"], Punto(fecha, float(fila["lat"]), float(fila["lon"]), float(vel) if vel else 0.0)))
    return sorted(filas, key=lambda x: x[1].fecha_hora)


def enviar(url_base, dispositivo, punto, formato="posiciones"):
    """Manda una posición. formato 'posiciones' = JSON propio; 'osmand' = como Traccar Client."""
    if formato == "osmand":
        consulta = urllib.parse.urlencode({
            "id": dispositivo,
            "lat": punto.lat,
            "lon": punto.lon,
            "timestamp": int(punto.fecha_hora.timestamp()),
            "speed": round(punto.velocidad / 1.852, 2),  # Traccar manda nudos
        })
        peticion = urllib.request.Request(f"{url_base}/api/osmand?{consulta}", method="GET")
    else:
        cuerpo = json.dumps({
            "dispositivo_id": dispositivo,
            "lat": punto.lat,
            "lon": punto.lon,
            "fecha_hora": punto.fecha_hora.isoformat(),
            "velocidad": punto.velocidad,
        }).encode()
        peticion = urllib.request.Request(
            f"{url_base}/api/posiciones", data=cuerpo, headers={"Content-Type": "application/json"}, method="POST"
        )
    with urllib.request.urlopen(peticion, timeout=10) as respuesta:
        return respuesta.status, respuesta.read().decode()


def _hora(texto):
    return datetime.strptime(texto, "%H:%M").time()


def _argumentos(argv):
    ap = argparse.ArgumentParser(description="Simulador de camiones para Mobility Spark")
    sub = ap.add_subparsers(dest="modo", required=True)

    v = sub.add_parser("viaje", help="inventa un viaje por la ruta")
    v.add_argument("--dispositivo", required=True, help="dispositivo_id de la unidad (tabla unidad)")
    v.add_argument("--sentido", choices=SENTIDOS, required=True)
    v.add_argument("--codigo", help="C/BACHO (ida) o NORMAL/H/I/BACHO (regreso); por defecto C o NORMAL")
    v.add_argument("--salida", type=_hora, required=True, help="hora de salida HH:MM")
    v.add_argument("--fecha", type=date.fromisoformat, default=None, help="AAAA-MM-DD (por defecto hoy)")
    v.add_argument("--lentitud", type=float, default=1.0, help="1.0 = a tiempo; 1.3 = 30%% más lento")
    v.add_argument("--retraso", type=float, default=0.0, help="minutos de retraso desde la salida")
    v.add_argument("--intervalo", type=int, default=10, help="segundos entre posiciones (como el teléfono)")
    v.add_argument("--ruido", type=float, default=0.0, help="error GPS en metros (0 = exacto)")
    v.add_argument("--semilla", type=int, default=None)

    c = sub.add_parser("csv", help="repite un recorrido grabado")
    c.add_argument("archivo", type=Path)

    for p in (v, c):
        p.add_argument("--url", default="http://localhost:8000", help="dirección del backend")
        p.add_argument("--formato", choices=("posiciones", "osmand"), default="posiciones")
        p.add_argument("--seco", action="store_true", help="no envía: imprime el recorrido como CSV")
        p.add_argument("--tiempo-real", action="store_true", help="espera entre posiciones como en la vida real")
        p.add_argument("--acelerar", type=float, default=1.0, help="con --tiempo-real: 10 = diez veces más rápido")
    return ap.parse_args(argv)


def main(argv=None):
    args = _argumentos(argv)
    if args.modo == "viaje":
        codigo = args.codigo or CODIGO_DEFECTO[args.sentido]
        if codigo not in CODIGOS[args.sentido]:
            sys.exit(f"Código {codigo} no válido para {args.sentido}: usa {', '.join(CODIGOS[args.sentido])}")
        fecha = args.fecha or datetime.now(ZONA).date()
        salida = datetime.combine(fecha, args.salida, tzinfo=ZONA)
        puntos = generar_viaje(args.sentido, codigo, salida, args.intervalo, args.lentitud, args.retraso, args.ruido, args.semilla)
        envios = [(args.dispositivo, p) for p in puntos]
    else:
        envios = leer_recorrido(args.archivo)

    if args.seco:
        escritor = csv.writer(sys.stdout)
        escritor.writerow(["dispositivo_id", "fecha_hora", "lat", "lon", "velocidad"])
        for dispositivo, p in envios:
            escritor.writerow([dispositivo, p.fecha_hora.isoformat(), p.lat, p.lon, p.velocidad])
        return 0

    url = args.url.rstrip("/")
    anterior = None
    for n, (dispositivo, p) in enumerate(envios, 1):
        if args.tiempo_real and anterior is not None:
            time.sleep(max((p.fecha_hora - anterior).total_seconds() / args.acelerar, 0))
        anterior = p.fecha_hora
        try:
            estado, texto = enviar(url, dispositivo, p, args.formato)
        except urllib.error.HTTPError as error:
            estado, texto = error.code, error.read().decode()
        except urllib.error.URLError as error:
            sys.exit(f"No se pudo conectar a {url}: {error.reason}. ¿Está corriendo el backend?")
        print(f"{n:4d}/{len(envios)} {dispositivo} {p.fecha_hora:%H:%M:%S} {p.lat:.6f},{p.lon:.6f} → {estado} {texto}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
