# CONTEXTO_IA.md — Mobility Spark (reinicio, nov 2026)

> Pega este archivo completo al inicio de cada conversación con tu IA (Claude, ChatGPT, Copilot, etc.) y súbelo también a la raíz del repositorio. Si una respuesta de la IA contradice este archivo, gana este archivo.

## 1. Qué estamos construyendo

Dashboard web para **monitoristas** de la Ruta 04 APAH (eje Huixquilucan ↔ Metro Toreo) que **reemplaza la tabla de Excel de "checadas"**: calcula automáticamente, por unidad y por punto de control, la hora real de paso y el delta contra el horario programado (+ tarde / − adelantado), con colores tipo Excel/semáforo. Usuaria principal y validadora: Damaris (monitorista real). Si el dashboard no le ahorra trabajo, no sirve.

## 2. Alcance (no salirse de aquí)

SÍ (MVP): US23 BD centralizada · US26/US27 posición desde teléfono → backend · US28/US29 segundo plano y offline (resuelto con la app Traccar Client, NO construimos APK) · US1 mapa · US2 última posición · US3 delta vs horario · US4 semáforo · US22 login mínimo · US24 pruebas. SI SOBRA TIEMPO: reporte para WhatsApp, US5 detección de tipo de día, US18 modelo IA de retrasos (aparte, no bloquea). NO (futuro, ya documentado): portal de pasajeros (US14–16), alertas avanzadas (US7–10), correteamiento (US6), IoT botón de pánico (US20–21), app nativa propia.

## 3. Stack fijo (no proponer otro)

- Backend: Python 3.11 + FastAPI + SQLAlchemy/psycopg. Un solo servicio.
- Base de datos: PostgreSQL en Supabase (una sola BD compartida; nadie usa BD local).
- Frontend: HTML + JavaScript sin framework + Leaflet/OpenStreetMap, servido como archivos estáticos por FastAPI (carpeta `frontend/`). Nada de React, Node ni build steps.
- Captura GPS: app Traccar Client (Android) apuntando a `POST/GET /api/osmand`. Simulador Python para pruebas y demo.
- Entorno: GitHub Codespaces (o venv local con `requirements.txt`). Despliegue: Render (o equivalente).
- Prohibido: Anaconda/Spyder para el código de la app, Capacitor/APK, librerías no listadas en `requirements.txt` sin aprobación en un PR.

## 4. Estructura del repositorio

```
backend/app/main.py            # arranque FastAPI, monta frontend/
backend/app/db.py              # conexión (lee DATABASE_URL de variable de entorno)
backend/app/models.py          # tablas
backend/app/routers/           # ingesta.py, monitoreo.py, catalogos.py, auth.py
backend/app/motor/checadas.py  # geocerca + cálculo de deltas (núcleo del negocio)
frontend/                      # index.html (tabla), mapa.html, js/, css/
datos/                         # CSV semilla: paradas, puntos de control, rol de viajes (sin datos personales)
scripts/simulador.py           # reproduce recorridos para pruebas/demo
ia/                            # notebooks y modelo (Jesús); nunca importado por backend en el MVP
docs/                          # contrato API, decisiones, evidencias de prueba
```

## 5. Modelo de datos (contrato; cambiarlo solo vía PR aprobado por Carlos)

- `ruta(id, nombre)` · `sentido(id, ruta_id, nombre)` → "Huixquilucan→Toreo", "Toreo→Huixquilucan"
- `parada(id, sentido_id, orden, nombre, lat, lon, radio_m, es_punto_control)` — 36 paradas reales = solo para GPS/mapa. Los PUNTOS DE CONTROL (los del Excel) son:
  - Huixquilucan→Toreo: ELEKTRA, EDAYO, MIRADOR, ARCOS, BACHO, OFICINA, MAQUINAS, CANOA
  - Toreo→Huixquilucan: CALLE 3, L. LINDA, MAQUINAS, OFICINA, ARCOS
- `tiempo_programado(sentido_id, origen, hora_desde, hora_hasta, parada_id, minutos)` — sustituye la hoja "tiempos" del Excel. Hora programada = SALIDA + minutos, y los minutos dependen del ORIGEN (C, H, I, SNTA, manzana…) y de la franja horaria de la salida. Ejemplo real (Huixquilucan→Toreo, origen C): salida antes de 9:00 → 6,13,20,22,25,31,36,38 min; desde 9:00 → 8,15,23,26,30,35,40,42 min. Origen H solo se checa desde ARCOS. Solo se opera el rol de LUNES A VIERNES.
- `unidad(id, eco, tipo_origen[C|H], dispositivo_id, activa)`
- `rol_viaje(id, sentido_id, tipo_dia[LV|SAB|DOM|FEST|ESPECIAL], eco, hora_salida)`
- `posicion(id, unidad_id, lat, lon, velocidad, fecha_hora_gps, fecha_hora_recibida)` — único (unidad_id, fecha_hora_gps)
- `checada(id, rol_viaje_id, fecha, parada_id, hora_programada, hora_real, delta_min)`
- `usuario(id, nombre, rol[monitorista|jefe|coordinador|admin], hash_password)`

Zona horaria: America/Mexico_City. Guardar en BD con zona horaria (timestamptz).

## 6. Contrato de API (el frontend solo usa esto)

- `GET|POST /api/osmand` — recibe de Traccar Client: id, lat, lon, timestamp, speed (query, form o JSON). Responde 200.
- `POST /api/posiciones` — mismo dato en JSON propio (simulador). `{dispositivo_id, lat, lon, fecha_hora, velocidad}`
- `GET /api/unidades/ultima-posicion` — lista para el mapa (eco, lat, lon, fecha_hora, minutos_sin_transmitir).
- `GET /api/checadas?sentido_id=&fecha=` — filas tipo Excel: eco, origen, salida, y por punto de control `{hora_real, delta_min, color}`.
- `GET /api/catalogos/paradas?sentido_id=` · `GET /api/catalogos/rol?sentido_id=&tipo_dia=`
- `POST /api/auth/login`

Reglas de color (según Damaris):

- Delta = hora real − hora programada, en minutos (+ tarde, − adelantado).
- AMARILLO automático (confirmado por Damaris): en un mismo punto de control, la unidad cuyo delta supera por 3 min o más TANTO al de la unidad anterior (arriba) COMO al de la siguiente (abajo). Ej. +2, +5, +1 → el +5 va en amarillo. El monitorista puede quitar/poner el color con un clic.
- Franjas horarias: 4:00–8:59 y 9:00–23:59 tienen tiempos programados distintos.
- Prioridad del MVP: turno de la TARDE y origen C. Origen H (San José, no pasa por Mirador) queda en segundo plano.
- VERDE (retraso por tráfico) lo marca el monitorista a mano: NO se automatiza.
- En el Excel las horas reales se capturan como número HHMM (447 = 4:47).

## 7. Reglas de trabajo para la IA

1. Toca solo los archivos de la tarea que te pido. Si necesitas cambiar el contrato (sección 5 o 6), dilo y detente.
2. Código en español para nombres de dominio (unidad, parada, checada), comentarios breves.
3. Nunca escribas contraseñas ni la DATABASE_URL en el código: usa variables de entorno (`.env`, no se sube).
4. Cada cambio debe poder probarse: incluye cómo probarlo (comando o pasos) y, en backend, una prueba con pytest.
5. Nada de datos personales de conductores en el repo (protección de datos personales).
6. Si no sabes un dato operativo (horarios, umbrales, paradas), NO lo inventes: márcalo `# TODO confirmar con Damaris`.

## 8. Reglas de trabajo para el equipo

- Rama `main` protegida. Una rama por tarea: `tarea/T41-motor-checadas`. PR pequeño, revisado por otra persona.
- Antes de empezar: `git pull` de main. Al terminar: PR con captura o evidencia. Main siempre debe arrancar.
- Tablero: GitHub Projects (Por hacer → En proceso → Revisión → Hecho). Si no está en el tablero, no existe.
- Definición de Terminado: funciona en el despliegue (no "en mi compu"), tiene prueba/evidencia, PR aprobado.
