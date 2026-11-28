"""Tablas de la base de datos (CONTEXTO_IA, sección 5). Cambiarlas solo vía PR aprobado por Carlos."""
from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


# Fechas con hora: siempre con zona horaria (timestamptz), como pide el contrato.
# Los valores por omisión van en la base (server_default) porque Jesús inserta con SQL directo.
ConZona = DateTime(timezone=True)


# ---------- Catálogos ----------

class Ruta(Base):
    __tablename__ = "ruta"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True)


class Sentido(Base):
    __tablename__ = "sentido"
    id: Mapped[int] = mapped_column(primary_key=True)
    ruta_id: Mapped[int] = mapped_column(ForeignKey("ruta.id"))
    nombre: Mapped[str] = mapped_column(String(50), unique=True)  # "Huixquilucan→Toreo", "Toreo→Huixquilucan"


class Parada(Base):
    __tablename__ = "parada"
    __table_args__ = (UniqueConstraint("sentido_id", "orden"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    orden: Mapped[int] = mapped_column(Integer)
    nombre: Mapped[str] = mapped_column(String(50))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    radio_m: Mapped[int] = mapped_column(Integer)
    es_punto_control: Mapped[bool] = mapped_column(Boolean, server_default=false())
    es_base: Mapped[bool] = mapped_column(Boolean, server_default=false())


class TiempoProgramado(Base):
    """Sustituye la hoja "tiempos" del Excel. Franja: incluye hora_desde y excluye hora_hasta."""
    __tablename__ = "tiempo_programado"
    __table_args__ = (UniqueConstraint("sentido_id", "origen", "hora_desde", "parada_id", "vigente_desde"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    origen: Mapped[str] = mapped_column(String(20))  # C, H, I, BACHO, NORMAL, CEBADA
    hora_desde: Mapped[time] = mapped_column(Time)
    hora_hasta: Mapped[time] = mapped_column(Time)
    parada_id: Mapped[int] = mapped_column(ForeignKey("parada.id"))
    minutos: Mapped[int] = mapped_column(Integer)
    vigente_desde: Mapped[date] = mapped_column(Date)


class Unidad(Base):
    __tablename__ = "unidad"
    id: Mapped[int] = mapped_column(primary_key=True)
    eco: Mapped[str] = mapped_column(String(10), unique=True)  # número económico, ej. "42"
    tipo_origen: Mapped[Optional[str]] = mapped_column(String(1))  # C o H
    dispositivo_id: Mapped[Optional[str]] = mapped_column(String(64), unique=True)  # id del teléfono en Traccar
    activa: Mapped[bool] = mapped_column(Boolean, server_default=true())


class RolViaje(Base):
    """Rol base de REFERENCIA; los viajes reales del día van en `viaje`."""
    __tablename__ = "rol_viaje"
    __table_args__ = (CheckConstraint("tipo_dia IN ('LV','SAB','DOM','FEST','ESPECIAL')", name="ck_rol_tipo_dia"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    tipo_dia: Mapped[str] = mapped_column(String(10))
    eco: Mapped[str] = mapped_column(String(10))
    hora_salida: Mapped[time] = mapped_column(Time)


# ---------- Operación del día ----------

class Viaje(Base):
    """Viaje REAL: la salida que avisa el checador (programada) y la que ve el GPS (real)."""
    __tablename__ = "viaje"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha_operacion: Mapped[date] = mapped_column(Date, index=True)  # día de 4:00 a 3:59
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidad.id"))
    origen: Mapped[str] = mapped_column(String(20))
    hora_salida_programada: Mapped[datetime] = mapped_column(ConZona)
    hora_salida_real: Mapped[Optional[datetime]] = mapped_column(ConZona)
    rol_viaje_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rol_viaje.id"))
    # True cuando el GPS creó el viaje sin que el monitorista lo capturara (debe revisarlo).
    sin_confirmar: Mapped[bool] = mapped_column(Boolean, server_default=false())


class Posicion(Base):
    __tablename__ = "posicion"
    # Esta restricción la usa la ingesta de Jesús: ON CONFLICT (unidad_id, fecha_hora_gps).
    __table_args__ = (UniqueConstraint("unidad_id", "fecha_hora_gps"),)
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidad.id"))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    velocidad: Mapped[Optional[float]] = mapped_column(Float)  # km/h
    fecha_hora_gps: Mapped[datetime] = mapped_column(ConZona)
    fecha_hora_recibida: Mapped[datetime] = mapped_column(ConZona, server_default=func.now())


class Checada(Base):
    __tablename__ = "checada"
    __table_args__ = (
        UniqueConstraint("viaje_id", "parada_id"),
        CheckConstraint(
            "color_manual IS NULL OR color_manual IN ('verde','gris','amarillo','sin_color')",
            name="ck_checada_color_manual",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    viaje_id: Mapped[int] = mapped_column(ForeignKey("viaje.id"))
    parada_id: Mapped[int] = mapped_column(ForeignKey("parada.id"))
    hora_programada: Mapped[Optional[datetime]] = mapped_column(ConZona)  # vacía si el origen es OTRO
    hora_real: Mapped[datetime] = mapped_column(ConZona)
    delta_min: Mapped[Optional[int]] = mapped_column(Integer)  # + tarde, − adelantado
    amarillo_auto: Mapped[bool] = mapped_column(Boolean, server_default=false())
    color_manual: Mapped[Optional[str]] = mapped_column(String(10))


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        CheckConstraint("rol IN ('monitorista','jefe','coordinador','admin')", name="ck_usuario_rol"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), unique=True)
    rol: Mapped[str] = mapped_column(String(20))
    hash_password: Mapped[str] = mapped_column(String(255))  # nunca la contraseña en claro