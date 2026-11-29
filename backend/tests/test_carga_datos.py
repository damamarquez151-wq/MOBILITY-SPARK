"""Pruebas de scripts/cargar_datos.py en una base SQLite en memoria, sin Supabase."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from backend.app.models import Base
from scripts.cargar_datos import cargar


@pytest.fixture
def motor():
    motor = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(motor)
    with motor.begin() as con:
        cargar(con)
    return motor


def contar(motor, tabla):
    with motor.connect() as con:
        return con.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()


def test_carga_todas_las_filas(motor):
    assert contar(motor, "ruta") == 1
    assert contar(motor, "sentido") == 2
    assert contar(motor, "parada") == 40
    assert contar(motor, "tiempo_programado") == 93
    assert contar(motor, "unidad") == 107


def test_correrla_dos_veces_no_duplica(motor):
    with motor.begin() as con:
        cargar(con)
    assert contar(motor, "parada") == 40
    assert contar(motor, "tiempo_programado") == 93
    assert contar(motor, "unidad") == 107


def test_elektra_origen_c_son_6_en_la_manana_y_8_en_la_tarde(motor):
    with motor.connect() as con:
        minutos = con.execute(text(
            "SELECT t.minutos FROM tiempo_programado t "
            "JOIN parada p ON p.id = t.parada_id JOIN sentido s ON s.id = t.sentido_id "
            "WHERE s.nombre = 'Huixquilucan→Toreo' AND t.origen = 'C' AND p.nombre = 'ELEKTRA'"
        )).scalars().all()
    assert sorted(minutos) == [6, 8]


def test_puntos_de_control_por_sentido(motor):
    with motor.connect() as con:
        filas = con.execute(text(
            "SELECT s.nombre, count(*) FROM parada p JOIN sentido s ON s.id = p.sentido_id "
            "WHERE p.es_punto_control GROUP BY s.nombre"
        )).all()
    assert dict(filas) == {"Huixquilucan→Toreo": 8, "Toreo→Huixquilucan": 7}


def test_las_combis_quedan_como_combi(motor):
    with motor.connect() as con:
        combis = con.execute(text("SELECT eco FROM unidad WHERE tipo = 'combi'")).scalars().all()
    assert sorted(combis, key=int) == ["2", "11", "66", "91", "210"]