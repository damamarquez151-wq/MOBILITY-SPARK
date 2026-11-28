"""Pruebas del modelo de datos (models.py) en una base SQLite en memoria, sin Supabase."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from backend.app.formatos_gps import Lectura
from backend.app.models import Base
from backend.app.routers import ingesta

TABLAS = {
    "ruta", "sentido", "parada", "tiempo_programado", "unidad",
    "rol_viaje", "viaje", "posicion", "checada", "usuario",
}
HORA = datetime(2026, 11, 27, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def motor():
    motor = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    # SQLite no trae la función now() de PostgreSQL; se la damos para correr el SQL de la ingesta.
    @event.listens_for(motor, "connect")
    def _agregar_now(conexion, _registro):
        conexion.create_function("now", 0, lambda: datetime.now(timezone.utc).isoformat())

    Base.metadata.create_all(motor)
    with motor.begin() as con:
        con.execute(text("INSERT INTO unidad (eco, dispositivo_id) VALUES ('42', 'tel-07')"))
    return motor


def test_estan_las_10_tablas_del_contrato(motor):
    assert set(inspect(motor).get_table_names()) == TABLAS


def test_unidad_nueva_queda_activa(motor):
    with motor.connect() as con:
        activa = con.execute(text("SELECT activa FROM unidad WHERE eco = '42'")).scalar()
    assert bool(activa) is True


def test_ingesta_de_jesus_funciona_con_estas_tablas(motor, monkeypatch):
    monkeypatch.setattr(ingesta, "obtener_motor", lambda: motor)
    almacen = ingesta.AlmacenSQL()
    lectura = Lectura("tel-07", 19.360911, -99.349567, HORA, 30.0)

    assert almacen.guardar(lectura) == ingesta.GUARDADA
    assert almacen.guardar(lectura) == ingesta.DUPLICADA  # misma unidad y misma hora: no se repite
    desconocido = Lectura("tel-99", 19.360911, -99.349567, HORA, 30.0)
    assert almacen.guardar(desconocido) == ingesta.DESCONOCIDO


def test_color_manual_solo_acepta_valores_permitidos(motor):
    with pytest.raises(IntegrityError):
        with motor.begin() as con:
            con.execute(text(
                "INSERT INTO checada (viaje_id, parada_id, hora_real, color_manual) "
                "VALUES (1, 1, '2026-11-27 15:00:00', 'rojo')"
            ))