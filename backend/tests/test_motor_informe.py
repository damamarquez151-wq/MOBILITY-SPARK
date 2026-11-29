"""Pruebas de la parte pura del informe de turno (backend/app/motor/informe.py)."""
from datetime import date, datetime, time

import pytest

from backend.app.motor.calculo import ZONA
from backend.app.motor.informe import TURNOS, catalogo, texto_whatsapp, turno, turno_actual

HOY = date(2026, 11, 30)


def _a(h, m=0):
    return datetime.combine(HOY, time(h, m), tzinfo=ZONA)


def test_los_5_turnos_de_damaris():
    assert [(t["clave"], t["inicio"], t["fin"]) for t in catalogo()] == [
        ("manana", "05:00", "11:30"), ("tarde", "11:30", "18:00"), ("noche", "18:00", "22:30"),
        ("camaras_manana", "05:30", "12:30"), ("camaras_tarde", "12:30", "20:00"),
    ]
    assert len(TURNOS) == 5


def test_ventana_del_turno_incluye_el_inicio_y_no_el_fin():
    t = turno(HOY, "tarde")
    assert t.contiene(_a(11, 30)) and t.contiene(_a(17, 59))
    assert not t.contiene(_a(18, 0)) and not t.contiene(_a(11, 29)) and not t.contiene(None)


def test_turno_no_valido():
    with pytest.raises(ValueError):
        turno(HOY, "madrugada")


@pytest.mark.parametrize("hora, esperado", [
    ((5, 0), "manana"), ((11, 29), "manana"), ((11, 30), "tarde"), ((15, 0), "tarde"),
    ((18, 0), "noche"), ((22, 29), "noche"), ((23, 10), "noche"), ((4, 30), "manana"),
])
def test_turno_actual(hora, esperado):
    assert turno_actual(_a(*hora)) == esperado


def test_texto_para_whatsapp_como_la_hoja_del_excel():
    texto = texto_whatsapp(
        HOY, turno(HOY, "tarde"), "damaris",
        amarillo=[{"eco": "85", "salida": "20:45", "puntos": ["ELEKTRA", "ARCOS"]}],
        verde=[{"eco": "39", "salida": "15:40", "punto": "ARCOS", "motivo": "Choque", "estado": "aprobada"}],
        gris=[],
        notas=[{"texto": "Eco 205 fuera de geocerca 16:10-16:25"}],
    )
    assert texto.splitlines()[:2] == ["*Informe de turno* 30/11/2026", "Tarde 11:30–18:00 · damaris"]
    assert "*Se marcaron por tiempo de más las sig. unidades:*\n85 2045 (ELEKTRA, ARCOS)" in texto
    assert "39 1540 ARCOS — Choque (aprobada)" in texto
    assert "*Gris (descompuesta o corrida perdida):*\nNinguna" in texto
    assert "- Eco 205 fuera de geocerca 16:10-16:25" in texto


def test_texto_con_amarillo_quitado_a_mano():
    quitados = [{"eco": "264", "salida": "15:50", "punto": "ELEKTRA", "delta_min": 5, "hora": "16:12", "por": "damaris"}]
    texto = texto_whatsapp(HOY, turno(HOY, "tarde"), "damaris", [], [], [], [], quitados)
    assert "*Amarillo quitado a mano:*\n264 1550 ELEKTRA (+5) — 16:12 damaris" in texto
    assert "Amarillo quitado" not in texto_whatsapp(HOY, turno(HOY, "tarde"), "damaris", [], [], [], [])
