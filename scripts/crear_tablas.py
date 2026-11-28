"""Crea en la base de datos las tablas del contrato que todavía no existan.

No borra ni modifica tablas que ya existen, así que se puede correr varias veces.
Uso (desde la raíz del repo): python -m scripts.crear_tablas
"""
from sqlalchemy import inspect

from backend.app.db import obtener_motor
from backend.app.models import Base


def main():
    motor = obtener_motor()
    Base.metadata.create_all(motor)
    nombres = sorted(inspect(motor).get_table_names())
    print(f"{len(nombres)} tablas en la base:", ", ".join(nombres))


if __name__ == "__main__":
    main()