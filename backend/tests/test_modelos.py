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
    "ruta", "sentido", "parada", "tiempo_programado", "unidad", "rol_viaje",
    "jornada", "jornada_acceso", "viaje", "posicion", "checada",
    "solicitud_color", "nota_turno", "usuario",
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


def ejecutar(motor, sql):
    with motor.begin() as con:
        con.execute(text(sql))


def test_estan_las_14_tablas_del_contrato_v3(motor):
    assert set(inspect(motor).get_table_names()) == TABLAS


def test_unidad_nueva_queda_activa_y_como_camion(motor):
    with motor.connect() as con:
        activa, tipo = con.execute(text("SELECT activa, tipo FROM unidad WHERE eco = '42'")).one()
    assert bool(activa) is True
    assert tipo == "camion"


def test_ingesta_gps_fase2_sigue_funcionando(motor, monkeypatch):
    monkeypatch.setattr(ingesta, "obtener_motor", lambda: motor)
    almacen = ingesta.AlmacenSQL()
    lectura = Lectura("tel-07", 19.360911, -99.349567, HORA, 30.0)

    assert almacen.guardar(lectura) == ingesta.GUARDADA
    assert almacen.guardar(lectura) == ingesta.DUPLICADA  # misma unidad y misma hora: no se repite
    desconocido = Lectura("tel-99", 19.360911, -99.349567, HORA, 30.0)
    assert almacen.guardar(desconocido) == ingesta.DESCONOCIDO


def test_checada_se_crea_vacia_y_color_manual_solo_amarillo_o_sin_color(motor):
    ejecutar(motor, "INSERT INTO checada (viaje_id, parada_id) VALUES (1, 1)")  # sin hora real: permitido
    ejecutar(motor, "INSERT INTO checada (viaje_id, parada_id, color_manual) VALUES (1, 2, 'amarillo')")
    for color in ("verde", "gris", "rojo"):  # verde y gris llegan por solicitud, no aquí
        with pytest.raises(IntegrityError):
            ejecutar(motor, f"INSERT INTO checada (viaje_id, parada_id, color_manual) VALUES (1, 3, '{color}')")


def test_una_jornada_por_dia(motor):
    ejecutar(motor, "INSERT INTO jornada (fecha_operacion, creada_por) VALUES ('2026-11-30', 1)")
    with pytest.raises(IntegrityError):
        ejecutar(motor, "INSERT INTO jornada (fecha_operacion, creada_por) VALUES ('2026-11-30', 1)")


def test_solo_una_solicitud_pendiente_por_celda(motor):
    nueva = "INSERT INTO solicitud_color (tipo, checada_id, motivo, pedida_por) VALUES ('verde', 7, 'choque en Mirador', 1)"
    ejecutar(motor, nueva)
    with pytest.raises(IntegrityError):
        ejecutar(motor, nueva)
    # Ya resuelta la primera, se puede pedir otra para la misma celda.
    ejecutar(motor, "UPDATE solicitud_color SET estado = 'rechazada' WHERE checada_id = 7")
    ejecutar(motor, nueva)


def test_verde_es_de_celda_y_gris_de_viaje(motor):
    with pytest.raises(IntegrityError):  # verde sin celda
        ejecutar(motor, "INSERT INTO solicitud_color (tipo, viaje_id, motivo, pedida_por) VALUES ('verde', 3, 'x', 1)")
    ejecutar(motor, "INSERT INTO solicitud_color (tipo, viaje_id, motivo, pedida_por) VALUES ('gris', 3, 'descompuesta', 1)")


def test_roles_de_usuario(motor):
    for rol in ("monitorista", "jefe_servicio", "admin"):
        ejecutar(motor, f"INSERT INTO usuario (nombre, rol, hash_password) VALUES ('u_{rol}', '{rol}', 'x')")
    with pytest.raises(IntegrityError):
        ejecutar(motor, "INSERT INTO usuario (nombre, rol, hash_password) VALUES ('otro', 'jefe', 'x')")