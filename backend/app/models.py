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
    Index,
    String,
    Text,
    Time,
    UniqueConstraint,
    false,
    func,
    text,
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
    __table_args__ = (CheckConstraint("tipo IN ('camion','micro','combi')", name="ck_unidad_tipo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    eco: Mapped[str] = mapped_column(String(10), unique=True)  # número económico, ej. "42"
    # Las combis solo se monitorean en viajes BACHO. Un eco nuevo capturado por la monitorista entra como camion.
    tipo: Mapped[str] = mapped_column(String(10), server_default="camion")
    tipo_origen: Mapped[Optional[str]] = mapped_column(String(1))  # C o H
    dispositivo_id: Mapped[Optional[str]] = mapped_column(String(64), unique=True)  # FASE 2 (GPS): id del teléfono
    activa: Mapped[bool] = mapped_column(Boolean, server_default=true())


class RolViaje(Base):
    """Rol base de REFERENCIA (no se usa en esta entrega); los viajes reales del día van en `viaje`."""
    __tablename__ = "rol_viaje"
    __table_args__ = (CheckConstraint("tipo_dia IN ('LV','SAB','DOM','FEST','ESPECIAL')", name="ck_rol_tipo_dia"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    tipo_dia: Mapped[str] = mapped_column(String(10))
    eco: Mapped[str] = mapped_column(String(10))
    hora_salida: Mapped[time] = mapped_column(Time)


# ---------- Operación del día ----------

class Jornada(Base):
    """El "archivo del día": uno por día de operación (de 4:00 a 3:59). La abre la monitorista con "Nuevo día"."""
    __tablename__ = "jornada"
    __table_args__ = (CheckConstraint("estado IN ('abierta','cerrada')", name="ck_jornada_estado"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha_operacion: Mapped[date] = mapped_column(Date, unique=True)
    estado: Mapped[str] = mapped_column(String(10), server_default="abierta")
    creada_por: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    creada_en: Mapped[datetime] = mapped_column(ConZona, server_default=func.now())
    huella: Mapped[Optional[str]] = mapped_column(String(64))  # nivel 3: SHA-256 al cerrar el día
    huella_anterior: Mapped[Optional[str]] = mapped_column(String(64))


class JornadaAcceso(Base):
    """Jefes de servicio que la monitorista autorizó a ver una jornada (solo hasta las 4:00 del día siguiente)."""
    __tablename__ = "jornada_acceso"
    jornada_id: Mapped[int] = mapped_column(ForeignKey("jornada.id"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)


class Viaje(Base):
    """Una fila de la tabla tipo Excel: la salida que avisa el checador y captura la monitorista."""
    __tablename__ = "viaje"
    id: Mapped[int] = mapped_column(primary_key=True)
    jornada_id: Mapped[int] = mapped_column(ForeignKey("jornada.id"), index=True)
    sentido_id: Mapped[int] = mapped_column(ForeignKey("sentido.id"))
    unidad_id: Mapped[int] = mapped_column(ForeignKey("unidad.id"))
    origen: Mapped[str] = mapped_column(String(20))
    hora_salida_programada: Mapped[datetime] = mapped_column(ConZona)
    hora_salida_real: Mapped[Optional[datetime]] = mapped_column(ConZona)  # FASE 2 (GPS)
    rol_viaje_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rol_viaje.id"))
    # FASE 2 (GPS): True cuando el GPS creó el viaje sin que la monitorista lo capturara.
    sin_confirmar: Mapped[bool] = mapped_column(Boolean, server_default=false())


class Posicion(Base):
    """FASE 2 (GPS): se conserva, no se usa en esta entrega."""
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
            "color_manual IS NULL OR color_manual IN ('amarillo','sin_color')",
            name="ck_checada_color_manual",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    viaje_id: Mapped[int] = mapped_column(ForeignKey("viaje.id"))
    parada_id: Mapped[int] = mapped_column(ForeignKey("parada.id"))
    hora_programada: Mapped[Optional[datetime]] = mapped_column(ConZona)  # vacía si el origen es OTRO
    hora_real: Mapped[Optional[datetime]] = mapped_column(ConZona)  # vacía hasta que la monitorista la captura
    delta_min: Mapped[Optional[int]] = mapped_column(Integer)  # + tarde, − adelantado
    amarillo_auto: Mapped[bool] = mapped_column(Boolean, server_default=false())
    # Solo amarillo o sin_color (los pone la monitorista). Verde y gris llegan por solicitud_color aprobada.
    color_manual: Mapped[Optional[str]] = mapped_column(String(10))
    capturada_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"))
    capturada_en: Mapped[Optional[datetime]] = mapped_column(ConZona)
    # Quién y cuándo puso o quitó el amarillo a mano (sale en el informe de turno; Damaris, 29 nov).
    color_manual_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"))
    color_manual_en: Mapped[Optional[datetime]] = mapped_column(ConZona)


class SolicitudColor(Base):
    """La monitorista pide verde (una celda) o gris (todo el viaje); el jefe de servicio aprueba o rechaza."""
    __tablename__ = "solicitud_color"
    __table_args__ = (
        CheckConstraint("tipo IN ('verde','gris')", name="ck_solicitud_tipo"),
        CheckConstraint("estado IN ('pendiente','aprobada','rechazada')", name="ck_solicitud_estado"),
        CheckConstraint(
            "(tipo = 'verde' AND checada_id IS NOT NULL AND viaje_id IS NULL) OR "
            "(tipo = 'gris' AND viaje_id IS NOT NULL AND checada_id IS NULL)",
            name="ck_solicitud_destino",
        ),
        # Máximo una solicitud pendiente por celda y por viaje.
        Index("uq_solicitud_pendiente_checada", "checada_id", unique=True,
              postgresql_where=text("estado = 'pendiente'"), sqlite_where=text("estado = 'pendiente'")),
        Index("uq_solicitud_pendiente_viaje", "viaje_id", unique=True,
              postgresql_where=text("estado = 'pendiente'"), sqlite_where=text("estado = 'pendiente'")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))
    checada_id: Mapped[Optional[int]] = mapped_column(ForeignKey("checada.id"))  # verde
    viaje_id: Mapped[Optional[int]] = mapped_column(ForeignKey("viaje.id"))  # gris
    motivo: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(10), server_default="pendiente")
    pedida_por: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    pedida_en: Mapped[datetime] = mapped_column(ConZona, server_default=func.now())
    resuelta_por: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id"))
    resuelta_en: Mapped[Optional[datetime]] = mapped_column(ConZona)
    comentario_jefe: Mapped[Optional[str]] = mapped_column(Text)


class NotaTurno(Base):
    """Notas libres del informe de turno (p. ej. unidades fuera de geocerca)."""
    __tablename__ = "nota_turno"
    id: Mapped[int] = mapped_column(primary_key=True)
    jornada_id: Mapped[int] = mapped_column(ForeignKey("jornada.id"), index=True)
    texto: Mapped[str] = mapped_column(Text)
    autor: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    creada_en: Mapped[datetime] = mapped_column(ConZona, server_default=func.now())


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        CheckConstraint("rol IN ('monitorista','jefe_servicio','admin')", name="ck_usuario_rol"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), unique=True)
    rol: Mapped[str] = mapped_column(String(20))  # cámaras también entran como monitorista
    hash_password: Mapped[str] = mapped_column(String(255))  # nunca la contraseña en claro   
    # Una cuenta desactivada no entra. Se desactiva, nunca se borra: las capturas guardan quién las hizo.
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # True mientras la persona tenga una contraseña temporal (el frontend la manda a "Cambiar contraseña").
    debe_cambiar: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    