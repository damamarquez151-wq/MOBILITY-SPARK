"""Conexión a PostgreSQL (Supabase). La URL sale de la variable DATABASE_URL (.env, no se sube)."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

load_dotenv()


@lru_cache
def obtener_motor() -> Engine:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Falta DATABASE_URL: ponla en el archivo .env")
    # Supabase entrega "postgresql://" o "postgres://"; SQLAlchemy necesita saber que es psycopg 3.
    for prefijo in ("postgresql://", "postgres://"):
        if url.startswith(prefijo):
            url = "postgresql+psycopg://" + url[len(prefijo):]
    return create_engine(url, pool_pre_ping=True)


def obtener_sesion():
    """Dependencia de FastAPI: una sesión por petición (las pruebas la cambian por una base en memoria)."""
    with Session(obtener_motor()) as sesion:
        yield sesion
