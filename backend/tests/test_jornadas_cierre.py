"""Pruebas de cambiar jefes, cerrar y reabrir el día (SQLite en memoria, sin Supabase)."""
from datetime import datetime, time, timedelta

from backend.tests.test_cuentas_y_jornadas import (  # noqa: F401  (las fixtures se reutilizan)
    ADMIN, HOY, JEFE, JEFE2, ZONA, cliente, entrar, motor, reloj,
)


def abrir_dia(cliente, jefes):
    respuesta = cliente.post("/api/jornadas", json={"jefes": jefes}, headers=entrar(cliente, "damaris"))
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()["id"]


def test_cambiar_jefes_a_media_jornada(cliente):
    jornada_id = abrir_dia(cliente, [JEFE])
    respuesta = cliente.patch(f"/api/jornadas/{jornada_id}", json={"jefes": [JEFE2]}, headers=entrar(cliente, "damaris"))
    assert respuesta.status_code == 200
    assert respuesta.json()["jefes"] == [{"id": JEFE2, "nombre": "jefe2"}]
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "jefe")).status_code == 403
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "jefe2")).status_code == 200


def test_el_jefe_no_cambia_jefes_ni_autoriza_a_otros_roles(cliente):
    jornada_id = abrir_dia(cliente, [JEFE])
    assert cliente.patch(f"/api/jornadas/{jornada_id}", json={"jefes": [JEFE2]}, headers=entrar(cliente, "jefe")).status_code == 403
    assert cliente.patch(f"/api/jornadas/{jornada_id}", json={"jefes": [ADMIN]}, headers=entrar(cliente, "damaris")).status_code == 422


def test_cerrar_el_dia(cliente):
    jornada_id = abrir_dia(cliente, [JEFE])
    damaris = entrar(cliente, "damaris")
    cerrada = cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=damaris)
    assert cerrada.status_code == 200 and cerrada.json()["estado"] == "cerrada"

    hoy = cliente.get("/api/jornadas/hoy", headers=damaris)
    assert hoy.status_code == 404 and hoy.json()["detail"] == "El día de hoy ya se cerró"
    assert cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=damaris).status_code == 409  # ya estaba cerrado
    # Con el día cerrado la monitorista ya no puede cambiar jefes.
    assert cliente.patch(f"/api/jornadas/{jornada_id}", json={"jefes": []}, headers=damaris).status_code == 403


def test_el_jefe_no_cierra_el_dia(cliente):
    jornada_id = abrir_dia(cliente, [JEFE])
    assert cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=entrar(cliente, "jefe")).status_code == 403


def test_solo_el_admin_reabre_y_antes_de_las_4(cliente, reloj):
    jornada_id = abrir_dia(cliente, [JEFE])
    cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=entrar(cliente, "damaris"))

    assert cliente.post(f"/api/jornadas/{jornada_id}/reabrir", headers=entrar(cliente, "damaris")).status_code == 403
    admin = entrar(cliente, "admin")
    reabierta = cliente.post(f"/api/jornadas/{jornada_id}/reabrir", headers=admin)
    assert reabierta.status_code == 200 and reabierta.json()["estado"] == "abierta"
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "damaris")).status_code == 200
    assert cliente.post(f"/api/jornadas/{jornada_id}/reabrir", headers=admin).status_code == 409  # ya estaba abierta

    cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=admin)
    reloj["ahora"] = datetime.combine(HOY + timedelta(days=1), time(4, 0), tzinfo=ZONA)
    assert cliente.post(f"/api/jornadas/{jornada_id}/reabrir", headers=admin).status_code == 409


def test_jornada_que_no_existe(cliente):
    assert cliente.post("/api/jornadas/999/cerrar", headers=entrar(cliente, "admin")).status_code == 404

    # ---------- Reabrir el día de hoy sin saber su id (botón de Lili) ----------

def test_el_admin_reabre_el_dia_de_hoy(cliente):
    jornada_id = abrir_dia(cliente, [JEFE])
    cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=entrar(cliente, "damaris"))
    admin = entrar(cliente, "admin")
    r = cliente.post("/api/jornadas/hoy/reabrir", headers=admin)
    assert r.status_code == 200
    assert r.json()["id"] == jornada_id and r.json()["estado"] == "abierta"
    assert cliente.post("/api/jornadas/hoy/reabrir", headers=admin).status_code == 409  # ya estaba abierto


def test_reabrir_hoy_solo_admin_y_404_si_no_hay_dia(cliente):
    assert cliente.post("/api/jornadas/hoy/reabrir", headers=entrar(cliente, "admin")).status_code == 404
    jornada_id = abrir_dia(cliente, [JEFE])
    damaris = entrar(cliente, "damaris")
    cliente.post(f"/api/jornadas/{jornada_id}/cerrar", headers=damaris)
    assert cliente.post("/api/jornadas/hoy/reabrir", headers=damaris).status_code == 403