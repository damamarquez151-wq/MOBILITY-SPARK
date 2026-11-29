"""Crea en la base de datos las tablas del contrato que todavía no existan.

Uso normal (desde la raíz del repo): python -m scripts.crear_tablas
  No borra ni modifica tablas que ya existen, así que se puede correr varias veces.

Uso para empezar de cero: python -m scripts.crear_tablas --desde-cero
  BORRA todas las tablas (y sus datos) y las vuelve a crear. Pide confirmación.
  Solo se usa cuando cambia el contrato y todavía no hay datos reales;
  después hay que volver a correr: python -m scripts.cargar_datos
"""
import sys

from sqlalchemy import inspect

from backend.app.db import obtener_motor
from backend.app.models import Base


def main():
    motor = obtener_motor()
    if "--desde-cero" in sys.argv:
        respuesta = input("Esto BORRA todas las tablas y sus datos. Escribe BORRAR para continuar: ")
        if respuesta.strip() != "BORRAR":
            print("Cancelado. No se borró nada.")
            return
        Base.metadata.drop_all(motor)
        print("Tablas borradas.")
    Base.metadata.create_all(motor)
    nombres = sorted(inspect(motor).get_table_names())
    print(f"{len(nombres)} tablas en la base:", ", ".join(nombres))


if __name__ == "__main__":
    main()