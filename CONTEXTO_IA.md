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
- `parada(id, sentido_id, orden, nombre, lat, lon, radio_m, es_punto_control, es_base)` — semilla en `datos/paradas.csv` (coordenadas confirmadas por Damaris, nov 2026). Radios (propuesta de Carlos, ajustables tras la prueba en ruta): 60 m normal; 50 m en ESCAPE, CALLE 3 y LA PALMA (están a menos de 210 m entre sí); 100 m en CUARTOS, CASTILLO y CEBADA (autopista). Los PUNTOS DE CONTROL (formato vigente de lunes a viernes, Excel desde el 03-11-2026) son:
  - Huixquilucan→Toreo (8): ELEKTRA, EDAYO, MIRADOR, ARCOS, BACHO, OFICINA, MAQUINAS, CANOA. ELEKTRA y EDAYO solo existen en este sentido.
  - Toreo→Huixquilucan (7): CALLE 3, L. LINDA (geocerca "LOMA"), CUARTOS, CEBADA, MAQUINAS, OFICINA, ARCOS. El regreso se checa solo hasta ARCOS.
  - Bases (`es_base`): BASE C (salida a Toreo) y BASE A (salida a Huixquilucan). Los ramales San José y Canales están en `datos/paradas_ramales.csv`, con sus bases PLAN SANTA (origen H) y BASE CANALES (origen I); en la tarde no hay salidas de ida desde ahí, así que el MVP solo detecta salidas en BASE C y BASE A.
- `tiempo_programado(id, sentido_id, origen, hora_desde, hora_hasta, parada_id, minutos, vigente_desde)` — semilla en `datos/tiempos_programados.csv`; sustituye la hoja "tiempos" del Excel. Hora programada = SALIDA + minutos. Los minutos salen de las constantes de las fórmulas del Excel (vigentes desde 03-11-2026), con la lógica corregida que pidió Damaris (nov 2026):
  - Dos franjas en AMBOS sentidos, según la hora de salida: MAÑANA de 4:00 a 8:59 y TARDE de 9:00 a 23:59 (la franja incluye `hora_desde` y excluye `hora_hasta`). Las salidas de 0:00 a 3:59 pertenecen al día de operación anterior.
  - Códigos de IDA (`origen`):
    - C: mañana 6, 13, 20, 22, 25, 32, 38, 40 min; tarde 8, 15, 23, 26, 30, 36, 42, 44 min (ELEKTRA … CANOA).
    - H (San José, entra en ARCOS): 25, 28, 35, 41, 43 min (ARCOS … CANOA), todo el día.
    - I (Canales; el Excel lo llama también SNTA, es el mismo código): 25, 32, 34, 37, 44, 50, 52 min (EDAYO … CANOA), todo el día. Se corrigió el error "SANTA" de la columna BACHO.
    - BACHO (en el Excel "bacho" o "bachilleres"; transporte escolar hasta Bachilleres): minutos de C según la franja, solo ELEKTRA … BACHO.
  - Códigos de REGRESO (`origen`):
    - NORMAL, H e I: mañana 6, 16, 22, 30, 37, 41, 50 min; tarde 8, 18, 24, 32, 39, 43, 52 min (CALLE 3 … ARCOS).
    - BACHO (de Toreo a Bachilleres): minutos de NORMAL según la franja, se checa solo CALLE 3 … MAQUINAS.
    - CEBADA (sale de Cebada; solo las primeras salidas, la última a las 5:30; después ya son salidas normales de Toreo): 7, 11, 21 min (MAQUINAS, OFICINA, ARCOS). En la tabla: franja 4:00 a 5:31.
  - Se ELIMINAN manzana/MNZ/IXP. Cualquier otro código (yeto, escobal, canchas…) queda como OTRO: se registra la hora real pero sin hora programada ni delta. Solo se opera LUNES A VIERNES.
- `unidad(id, eco, tipo_origen[C|H], dispositivo_id, activa)`
- `rol_viaje(id, sentido_id, tipo_dia[LV|SAB|DOM|FEST|ESPECIAL], eco, hora_salida)` — rol base de REFERENCIA. El checador de base decide las salidas cada día (tráfico, unidades en base), así que el rol no define los viajes reales.
- `viaje(id, fecha_operacion, sentido_id, unidad_id, origen, hora_salida_programada, hora_salida_real, rol_viaje_id?, sin_confirmar)` — viaje REAL del día. El checador de base decide cada salida y la avisa por mensaje ("eco 24 10:32" = sale a las 10:32 en punto); el monitorista la captura en el sistema igual que hoy en el Excel (`POST /api/viajes`), y eso llena `hora_salida_programada`. Cuando el GPS detecta que esa unidad sale de la geocerca de su base (BASE C → ida, BASE A → regreso), llena `hora_salida_real` en ese viaje. Si el GPS detecta una salida sin viaje capturado, crea el viaje con programada = real y lo marca "sin confirmar" para que el monitorista lo revise. Las checadas se miden contra `hora_salida_programada`, así que un camión que sale tarde SÍ se ve tarde; la diferencia real − programada se muestra aparte. En regreso, el código por defecto es NORMAL (H e I tienen los mismos minutos hasta ARCOS). Los códigos se eligen de una lista cerrada (los de `tiempo_programado` + OTRO), así no hay errores de captura como "213" o ".".
- `posicion(id, unidad_id, lat, lon, velocidad, fecha_hora_gps, fecha_hora_recibida)` — único (unidad_id, fecha_hora_gps)
- `checada(id, viaje_id, parada_id, hora_programada, hora_real, delta_min, amarillo_auto, color_manual[verde|gris|amarillo|sin_color]?)` — único (viaje_id, parada_id). Color mostrado = `color_manual` si existe; si no, amarillo cuando `amarillo_auto`.
- `usuario(id, nombre, rol[monitorista|jefe|coordinador|admin], hash_password)`

Zona horaria: America/Mexico_City. Guardar en BD con zona horaria (timestamptz).
Día de operación: de 4:00 a 3:59 del día siguiente; lo que sale después de medianoche pertenece al día anterior (`fecha_operacion`).
`# TODO confirmar con Lili`: salida de Toreo a las 0:00 (propuesta: pertenece al día anterior y usa la franja de la TARDE) y días festivos entre semana (propuesta: el monitorista elige el tipo de día; US5 automática queda para después).

## 6. Contrato de API (el frontend solo usa esto)

- `GET|POST /api/osmand` — recibe de Traccar Client: id, lat, lon, timestamp, speed (query, form o JSON). Responde 200.
- `POST /api/posiciones` — mismo dato en JSON propio (simulador). `{dispositivo_id, lat, lon, fecha_hora, velocidad}`
- `GET /api/unidades/ultima-posicion` — lista para el mapa (eco, lat, lon, fecha_hora, minutos_sin_transmitir).
- `GET /api/checadas?sentido_id=&fecha=` — filas tipo Excel (un viaje por fila): eco, origen, salida, y por punto de control `{checada_id, hora_programada, hora_real, delta_min, color}`.
- `PATCH /api/checadas/{id}/color` — `{color_manual: "verde"|"gris"|"amarillo"|"sin_color"|null}` (null = volver al color automático).
- `POST /api/viajes` — el monitorista captura la salida que avisó el checador: `{eco, sentido_id, hora_salida_programada, origen?}`.
- `PATCH /api/viajes/{id}` — el monitorista corrige `hora_salida_programada` u `origen`; se recalculan sus checadas.
- `GET /api/catalogos/paradas?sentido_id=` · `GET /api/catalogos/rol?sentido_id=&tipo_dia=`
- `POST /api/auth/login`

Reglas de color (confirmadas por Damaris, nov 2026):

- Delta = hora real − hora programada, en minutos (+ tarde, − adelantado).
- AMARILLO automático: en un mismo punto de control y sentido, se compara cada unidad con la que pasó JUSTO ANTES y la que pasó JUSTO DESPUÉS por ese punto (orden real de paso, no orden de salida). Se marca si su delta es 3 min o más MAYOR que el de las dos, o 3 min o más MENOR que el de las dos. Ej. +1, +5, +2 → el +5 va en amarillo. La primera y la última del día se comparan solo con la vecina que tienen. El amarillo de una unidad se decide cuando pasa la siguiente. El monitorista puede quitarlo o ponerlo con un clic.
- VERDE (retraso por tráfico) y GRIS (unidad reportada como descompuesta): los marca el monitorista a mano. NO se automatizan.
- Hora real en un punto = primer paso por su geocerca durante el viaje (H e I de regreso pasan dos veces por ARCOS: cuenta la primera). El paso se detecta con el TRAMO entre dos posiciones consecutivas (punto del tramo más cercano a la parada, hora interpolada), no solo con posiciones dentro del radio; así un radio de 50–60 m no pierde pasos aunque el teléfono reporte cada 10 s.
- Prioridad del MVP: turno de la TARDE. Ida: origen C (desde las 9:00 todas son C). Regreso: NORMAL, H (San José) e I (Canales). BACHO, CEBADA y OTRO se soportan pero son casi solo de la mañana.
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
