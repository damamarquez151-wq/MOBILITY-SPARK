"""Preparación compartida para las pruebas de checadas y solicitudes (Jesús).

Base SQLite en memoria con los datos reales de datos/, usuarios de cada rol, la jornada
abierta de HOY y el reloj fijo a las 15:00 (seguridad.puede_ver_jornada usa la hora actual).
Los nombres (bd, base, como) no chocan con los fixtures de las pruebas de Carlos.
"""
from datetime import date, datetime, time

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app import seguridad
from backend.app.db import obtener_sesion
from backend.app.main import app
from backend.app.models import Base, Jornada, JornadaAcceso, Sentido, Usuario
from backend.app.motor.calculo import ZONA
from scripts.cargar_datos import cargar

HOY = date(2026, 11, 30)


@pytest.fixture
def reloj_tarde(monkeypatch):
    """Ahora son las 15:00 del día de HOY."""
    monkeypatch.setattr(seguridad, "ahora", lambda: datetime.combine(HOY, time(15, 0), tzinfo=ZONA))


@pytest.fixture
def bd(reloj_tarde):
    motor = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    with motor.begin() as con:
        cargar(con)  # paradas, tiempos y unidades reales
    return motor


@pytest.fixture
def base(bd):
    """Usuarios, jornada abierta de HOY (con el jefe autorizado) e ids de los sentidos."""
    with Session(bd) as s:
        usuarios = {
            clave: Usuario(nombre=clave, rol=rol, hash_password="x")
            for clave, rol in (("moni", "monitorista"), ("moni2", "monitorista"), ("jefe", "jefe_servicio"),
                               ("jefe2", "jefe_servicio"), ("admin", "admin"))
        }
        s.add_all(usuarios.values())
        s.flush()
        jornada = Jornada(fecha_operacion=HOY, estado="abierta", creada_por=usuarios["moni"].id)
        s.add(jornada)
        s.flush()
        s.add(JornadaAcceso(jornada_id=jornada.id, usuario_id=usuarios["jefe"].id))  # jefe2 NO está autorizado
        s.commit()
        datos = {clave: {"id": u.id, "nombre": u.nombre, "rol": u.rol} for clave, u in usuarios.items()}
        sentidos = {x.nombre: x.id for x in s.scalars(select(Sentido))}
        datos.update(jornada=jornada.id, ida=sentidos["Huixquilucan→Toreo"], regreso=sentidos["Toreo→Huixquilucan"])
        return datos


@pytest.fixture
def como(bd, base):
    """como('moni'), como('jefe'), …: un cliente con ese usuario ya identificado (sin pasar por el login)."""
    def sesion():
        with Session(bd) as s:
            yield s

    def usuario_de_prueba(request: Request):
        # Cada cliente manda su usuario en un encabezado; así se pueden mezclar clientes en una prueba.
        return base[request.headers.get("x-usuario-prueba", "moni")]

    app.dependency_overrides[obtener_sesion] = sesion
    app.dependency_overrides[seguridad.usuario_actual] = usuario_de_prueba

    def cliente(quien="moni"):
        return TestClient(app, headers={"x-usuario-prueba": quien})

    yield cliente
    app.dependency_overrides.clear()


def nuevo_viaje(c, base, salida, sentido="ida", eco="39", origen=None):
    cuerpo = {"jornada_id": base["jornada"], "sentido_id": base[sentido], "eco": eco, "salida": salida}
    if origen is not None:
        cuerpo["origen"] = origen
    return c.post("/api/viajes", json=cuerpo)


def poner_hora(c, checada_id, valor):
    return c.patch(f"/api/checadas/{checada_id}", json={"hora_real": valor})
