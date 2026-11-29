"""Pruebas del login, los permisos y "Nuevo día" con una base SQLite en memoria (sin Supabase)."""
from datetime import datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from backend.app import seguridad
from backend.app.main import app
from backend.app.models import Base
from backend.app.seguridad import ZONA, dia_operacion, hash_password, motor_bd, puede_ver_jornada
from scripts.crear_usuarios import guardar_usuarios

CLAVE = "prueba123"
HOY = datetime.now(ZONA).date()
TARDE = datetime.combine(HOY, time(15, 0), tzinfo=ZONA)  # se usa la fecha real para que los tokens no venzan
USUARIOS = [("damaris", "monitorista"), ("jefe", "jefe_servicio"), ("jefe2", "jefe_servicio"), ("admin", "admin")]
DAMARIS, JEFE, JEFE2, ADMIN = 1, 2, 3, 4


@pytest.fixture
def reloj(monkeypatch):
    """Permite mover la hora "actual" del sistema dentro de una prueba."""
    actual = {"ahora": TARDE}
    monkeypatch.setattr(seguridad, "ahora", lambda: actual["ahora"])
    return actual


@pytest.fixture
def motor(monkeypatch, reloj):
    monkeypatch.setenv("JWT_SECRET", "secreto-solo-para-pruebas-0123456789")
    # bcrypt es lento a propósito; en pruebas se usa menos trabajo para que corran rápido.
    gensalt_original = seguridad.bcrypt.gensalt
    monkeypatch.setattr(seguridad.bcrypt, "gensalt", lambda: gensalt_original(rounds=4))
    motor = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    with motor.begin() as con:
        guardar_usuarios(con, CLAVE, USUARIOS)
    app.dependency_overrides[motor_bd] = lambda: motor
    yield motor
    app.dependency_overrides.pop(motor_bd, None)


@pytest.fixture
def cliente(motor):
    return TestClient(app)


def entrar(cliente, nombre):
    respuesta = cliente.post("/api/auth/login", json={"nombre": nombre, "password": CLAVE})
    assert respuesta.status_code == 200, respuesta.text
    return {"Authorization": "Bearer " + respuesta.json()["token"]}


# ---------- Login ----------

def test_login_correcto_responde_token_rol_y_nombre(cliente):
    respuesta = cliente.post("/api/auth/login", json={"nombre": "Damaris", "password": CLAVE})
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["rol"] == "monitorista" and datos["nombre"] == "damaris" and datos["token"]


def test_login_incorrecto_responde_401(cliente):
    assert cliente.post("/api/auth/login", json={"nombre": "damaris", "password": "mal"}).status_code == 401
    assert cliente.post("/api/auth/login", json={"nombre": "nadie", "password": CLAVE}).status_code == 401


def test_la_contrasena_se_guarda_revuelta(motor):
    with motor.connect() as con:
        guardada = con.execute(text("SELECT hash_password FROM usuario WHERE nombre = 'damaris'")).scalar_one()
    assert guardada != CLAVE and guardada.startswith("$2")


def test_sin_token_o_con_token_falso_responde_401(cliente):
    assert cliente.get("/api/jornadas/hoy").status_code == 401
    falso = {"Authorization": "Bearer esto-no-es-un-token"}
    assert cliente.get("/api/jornadas/hoy", headers=falso).status_code == 401


# ---------- Nuevo día ----------

def test_antes_de_abrir_el_dia_hoy_responde_404(cliente):
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "damaris")).status_code == 404


def test_nuevo_dia_crea_la_jornada_y_la_segunda_vez_regresa_la_misma(cliente):
    damaris = entrar(cliente, "damaris")
    primera = cliente.post("/api/jornadas", json={"jefes": [JEFE]}, headers=damaris)
    assert primera.status_code == 201
    datos = primera.json()
    assert datos["fecha_operacion"] == HOY.isoformat() and datos["estado"] == "abierta"
    assert datos["jefes"] == [{"id": JEFE, "nombre": "jefe"}]

    segunda = cliente.post("/api/jornadas", json={"jefes": []}, headers=damaris)  # doble clic
    assert segunda.status_code == 200 and segunda.json()["id"] == datos["id"]

    hoy = cliente.get("/api/jornadas/hoy", headers=damaris)
    assert hoy.status_code == 200 and hoy.json()["id"] == datos["id"]


def test_solo_la_monitorista_abre_el_dia(cliente):
    assert cliente.post("/api/jornadas", json={"jefes": []}, headers=entrar(cliente, "jefe")).status_code == 403


def test_solo_se_autorizan_jefes_de_servicio(cliente):
    respuesta = cliente.post("/api/jornadas", json={"jefes": [ADMIN]}, headers=entrar(cliente, "damaris"))
    assert respuesta.status_code == 422


def test_el_jefe_ve_el_dia_solo_si_lo_autorizaron(cliente):
    cliente.post("/api/jornadas", json={"jefes": [JEFE]}, headers=entrar(cliente, "damaris"))
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "jefe")).status_code == 200
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "jefe2")).status_code == 403
    assert cliente.get("/api/jornadas/hoy", headers=entrar(cliente, "admin")).status_code == 200


def test_el_acceso_del_jefe_termina_a_las_4_del_dia_siguiente(cliente, motor, reloj):
    cliente.post("/api/jornadas", json={"jefes": [JEFE]}, headers=entrar(cliente, "damaris"))
    jefe = {"id": JEFE, "nombre": "jefe", "rol": "jefe_servicio"}
    manana = HOY + timedelta(days=1)
    with motor.connect() as con:
        jornada = con.execute(text("SELECT id, fecha_operacion, estado FROM jornada")).one()
        reloj["ahora"] = datetime.combine(manana, time(3, 59), tzinfo=ZONA)
        assert puede_ver_jornada(jefe, jornada, con) is True
        reloj["ahora"] = datetime.combine(manana, time(4, 0), tzinfo=ZONA)
        assert puede_ver_jornada(jefe, jornada, con) is False


def test_lista_de_jefes_para_nuevo_dia(cliente):
    respuesta = cliente.get("/api/usuarios/jefes", headers=entrar(cliente, "damaris"))
    assert respuesta.status_code == 200
    assert [j["nombre"] for j in respuesta.json()] == ["jefe", "jefe2"]
    assert cliente.get("/api/usuarios/jefes", headers=entrar(cliente, "jefe")).status_code == 403


def test_antes_de_las_4_cuenta_como_el_dia_anterior():
    assert dia_operacion(datetime.combine(HOY, time(3, 59), tzinfo=ZONA)) == HOY - timedelta(days=1)
    assert dia_operacion(datetime.combine(HOY, time(4, 0), tzinfo=ZONA)) == HOY


def test_puede_ver_jornada_tambien_acepta_objetos_de_jesus(cliente, motor):
    """Jesús llama puede_ver_jornada(usuario, jornada) con un objeto Jornada de su sesión, sin `con`."""
    from sqlalchemy.orm import Session

    from backend.app.models import Jornada

    cliente.post("/api/jornadas", json={"jefes": [JEFE]}, headers=entrar(cliente, "damaris"))
    with Session(motor) as sesion:
        jornada = sesion.query(Jornada).one()
        assert puede_ver_jornada({"id": JEFE, "nombre": "jefe", "rol": "jefe_servicio"}, jornada) is True
        assert puede_ver_jornada({"id": JEFE2, "nombre": "jefe2", "rol": "jefe_servicio"}, jornada) is False