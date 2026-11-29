"""Informe de turno (CONTEXTO_IA v3): uno por turno y por persona, como la hoja "Informe de Turno" del Excel.

Lógica pura (sin base de datos): turnos, ventana de horas y el texto para WhatsApp.
El router (routers/informe.py) junta los datos de la base y llama a estas funciones.
"""
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Optional

from .calculo import en_jornada

# Confirmados por Damaris (29 nov). Las de cámaras entran con rol monitorista, por eso se elige el turno.
TURNOS = {
    "manana": ("Mañana", time(5, 0), time(11, 30)),
    "tarde": ("Tarde", time(11, 30), time(18, 0)),
    "noche": ("Noche", time(18, 0), time(22, 30)),
    "camaras_manana": ("Cámaras mañana", time(5, 30), time(12, 30)),
    "camaras_tarde": ("Cámaras tarde", time(12, 30), time(20, 0)),
}
MONITOREO = ("manana", "tarde", "noche")


@dataclass(frozen=True)
class Turno:
    clave: str
    nombre: str
    inicio: datetime
    fin: datetime

    def contiene(self, momento: Optional[datetime]) -> bool:
        return momento is not None and self.inicio <= momento < self.fin

    def json(self) -> dict:
        return {"clave": self.clave, "nombre": self.nombre,
                "inicio": self.inicio.strftime("%H:%M"), "fin": self.fin.strftime("%H:%M")}


def turno(fecha: date, clave: str) -> Turno:
    if clave not in TURNOS:
        raise ValueError(f"turno no válido: {clave!r}; usa {', '.join(TURNOS)}")
    nombre, inicio, fin = TURNOS[clave]
    return Turno(clave, nombre, en_jornada(fecha, inicio), en_jornada(fecha, fin))


def turno_actual(momento: datetime) -> str:
    """Turno de monitoreo en el que cae una hora (antes de las 5:00 → mañana; después de 22:30 → noche)."""
    hora = momento.time()
    for clave in MONITOREO:
        _, inicio, fin = TURNOS[clave]
        if inicio <= hora < fin:
            return clave
    return "manana" if hora < time(5, 0) and hora >= time(4, 0) else "noche"


def catalogo() -> list:
    return [{"clave": c, "nombre": n, "inicio": i.strftime("%H:%M"), "fin": f.strftime("%H:%M")}
            for c, (n, i, f) in TURNOS.items()]


def _hhmm(texto: Optional[str]) -> str:
    return (texto or "").replace(":", "")  # "20:45" → "2045", como en el Excel


def texto_whatsapp(fecha: date, t: Turno, nombre: str, amarillo: list, verde: list, gris: list, notas: list,
                   quitados: list = ()) -> str:
    """Texto listo para pegar en WhatsApp. Sigue el formato de la hoja "Informe de Turno" del Excel."""
    lineas = [
        f"*Informe de turno* {fecha:%d/%m/%Y}",
        f"{t.nombre} {t.inicio:%H:%M}–{t.fin:%H:%M} · {nombre}",
        "",
        "*Se marcaron por tiempo de más las sig. unidades:*",
    ]
    lineas += [f"{u['eco']} {_hhmm(u['salida'])} ({', '.join(u['puntos'])})" for u in amarillo] or ["Ninguna"]
    if quitados:
        lineas += ["", "*Amarillo quitado a mano:*"]
        lineas += [f"{q['eco']} {_hhmm(q['salida'])} {q['punto']} ({q['delta_min']:+d}) — {q['hora']} {q['por']}"
                   if q["delta_min"] is not None else f"{q['eco']} {_hhmm(q['salida'])} {q['punto']} — {q['hora']} {q['por']}"
                   for q in quitados]
    lineas += ["", "*Verde (tráfico):*"]
    lineas += [f"{u['eco']} {_hhmm(u['salida'])} {u['punto']} — {u['motivo']} ({u['estado']})" for u in verde] or ["Ninguna"]
    lineas += ["", "*Gris (descompuesta o corrida perdida):*"]
    lineas += [f"{u['eco']} {_hhmm(u['salida'])} — {u['motivo']} ({u['estado']})" for u in gris] or ["Ninguna"]
    lineas += ["", "*Fuera de geocerca / notas:*"]
    lineas += [f"- {n['texto']}" for n in notas] or ["Ninguna"]
    return "\n".join(lineas)
