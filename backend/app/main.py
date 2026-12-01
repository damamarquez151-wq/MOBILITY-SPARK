"""Arranque de la app. Correr desde la raíz del repo: uvicorn backend.app.main:app --reload"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .routers import auth, checadas, informe, ingesta, jornadas, pronostico, solicitudes, tramos, usuarios

app = FastAPI(title="Mobility Spark")
app.include_router(auth.router)
app.include_router(jornadas.router)
app.include_router(usuarios.router)  # administración de usuarios (Carlos)
app.include_router(checadas.router)
app.include_router(solicitudes.router)
app.include_router(informe.router)
app.include_router(pronostico.router)  # nivel 3: IA de pronóstico
app.include_router(tramos.router)  # nivel 3: estado de la ruta por tramos
app.include_router(ingesta.router)  # FASE 2 (GPS)


@app.get("/api/salud")
def salud():
    return {"estado": "ok"}


# El frontend (Lili) se sirve como archivos estáticos cuando exista frontend/index.html.
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
if (FRONTEND / "index.html").exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
