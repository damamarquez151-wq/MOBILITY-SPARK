# CONTEXTO_IA.md — Mobility Spark (v4, administración de usuarios, 1 dic 2026)

> Cambios de la v4 (1 dic, Jesús): administración de usuarios (US34–US37), versión mínima. Tabla `usuario` + `activo` y `debe_cambiar`; login devuelve `debe_cambiar` y rechaza cuentas desactivadas (403); 5 direcciones nuevas para el admin y cambiar contraseña; `GET /api/usuarios/jefes` devuelve solo jefes activos. Antes: v3, alcance final, 28 nov 2026.

> Pega este archivo completo al inicio de cada conversación con tu IA (Claude, ChatGPT, Copilot, etc.) y súbelo también a la raíz del repositorio. Si una respuesta de la IA contradice este archivo, gana este archivo. El detalle de prioridades y fechas está en "Mobility Spark — Plan final de entrega" (Lili, 28 nov).

## 1. Qué estamos construyendo

Sistema web PRIVADO que **reemplaza el Excel de "checadas"** de la Ruta 04 APAH (eje Huixquilucan ↔ Metro Toreo) **sin quitarle el trabajo a la monitorista**: ella sigue capturando la hora real de cada punto de control (como hoy, 447 = 4:47) y el sistema calcula la hora programada, el delta (+ tarde / − adelantado), el amarillo automático y los colores, sin fórmulas que se corrompan. Además hace lo que el Excel no puede: (1) el jefe de servicio aprueba o rechaza verdes y grises con un motivo, (2) informe de turno automático, (3) historial privado por día con registro de quién capturó qué, (4) IA que pronostica retrasos. Usuaria principal y validadora: Damaris (monitorista real).

Frase del proyecto: "Digitalizamos el control de tiempos sin quitarle el trabajo a la monitorista. El cálculo ya no se corrompe, el jefe ve los retrasos al instante, y ningún retraso se justifica sin su aprobación y una evidencia."

El GPS por celular (Traccar Client) pasa a FASE 2: el aval lo probó y lo descartó por batería y señal. Su código (ingesta, simulador, tabla `posicion`) se conserva en el repo, pero no es parte de esta entrega.

## 2. Alcance (no salirse de aquí)

- NIVEL 1 (sin esto no hay entrega, lunes 30): login con 3 roles (US22) · "Nuevo día" (jornada) · agregar viaje y calcular horas programadas · capturar hora real y calcular delta (US3) · amarillo automático que la monitorista puede quitar o poner (US4) · vista "Diferencias" con colores · publicado en Render con Supabase (US23).
- NIVEL 2 (martes 1): solicitudes de verde y gris con aprobación del jefe (US7, US9) · vista del jefe en celular que se actualiza sola · informe de turno con notas y botón "Compartir por WhatsApp" (abre WhatsApp con el texto escrito) · historial por día y descarga CSV · modo oscuro y zoom.
- NIVEL 3 (miércoles 2, 12:00; solo si 1 y 2 están): IA de pronóstico de retraso (US17–US19) · bitácora con huella SHA-256 encadenada al cerrar el día · foto de evidencia · pantalla de admin para puntos de control y tiempos.
- Administración de usuarios (US34–US37), versión mínima: el admin crea cuentas, restablece contraseñas y desactiva cuentas; cada quien cambia su contraseña. Si no está en `main` el martes 1 a las 20:00, pasa al siguiente sprint.
- FASE 2 (documentado, NO se hace): GPS por celular (US1, US2, US26–US29), envío automático por WhatsApp/Telegram, portal de pasajeros (US14–16), asistente con modelo de lenguaje.
- Congelamiento: desde el miércoles 2 a las 12:00 solo se corrigen errores.

## 3. Stack fijo (no proponer otro)

- Backend: Python 3.11 + FastAPI + SQLAlchemy/psycopg. Un solo servicio.
- Base de datos: PostgreSQL en Supabase (una sola BD compartida; nadie usa BD local). La `DATABASE_URL` llega como secreto de Codespaces / variable de entorno de Render.
- Frontend: HTML + JavaScript sin framework, servido como archivos estáticos por FastAPI (carpeta `frontend/`). Nada de React, Node ni build steps. Mientras el backend no esté, usa `frontend/demo/*.json` con la forma exacta del contrato.
- Contraseñas con bcrypt (ya en `requirements.txt`). IA: scikit-learn SOLO en notebooks de `ia/`; el backend solo lee coeficientes de un JSON.
- Entorno: GitHub Codespaces. Despliegue: Render.
- Prohibido: Anaconda/Spyder para el código de la app, Capacitor/APK, APIs de paga (WhatsApp Business, modelos de lenguaje), librerías no listadas en `requirements.txt` sin aprobación en un PR.

## 4. Estructura del repositorio

```
backend/app/main.py              # arranque FastAPI, monta frontend/
backend/app/db.py                # conexión (DATABASE_URL de variable de entorno)
backend/app/models.py            # tablas (Carlos)
backend/app/seguridad.py         # login, token, usuario_actual(), requiere_rol(), puede_ver_jornada() (Carlos)
backend/app/motor/calculo.py     # hora programada, delta, amarillo (Jesús; núcleo del negocio, sin BD)
backend/app/routers/             # auth.py y jornadas.py (Carlos) · checadas.py y solicitudes.py (Jesús)
                                 # informe.py (Jesús) · ingesta.py (FASE 2, no se toca)
frontend/                        # index.html, js/, css/, demo/ (Lili)
datos/                           # CSV semilla: paradas, tiempos (sin datos personales)
scripts/                         # crear_tablas.py, cargar_datos.py (Carlos), simulador.py (FASE 2)
ia/                              # notebook y coeficientes del pronóstico (Jesús); el backend solo lee el JSON
docs/                            # decisiones, cambio de alcance, evidencias de prueba
```

## 5. Modelo de datos (contrato; cambiarlo solo vía PR aprobado por Carlos)

- `ruta(id, nombre)` · `sentido(id, ruta_id, nombre)` → "Huixquilucan→Toreo", "Toreo→Huixquilucan"
- `parada(id, sentido_id, orden, nombre, lat, lon, radio_m, es_punto_control, es_base)` — semilla en `datos/paradas.csv` (coordenadas confirmadas por Damaris, nov 2026). Radios (propuesta de Carlos, ajustables tras la prueba en ruta): 60 m normal; 50 m en ESCAPE, CALLE 3 y LA PALMA (están a menos de 210 m entre sí); 100 m en CUARTOS, CASTILLO y CEBADA (autopista). Los PUNTOS DE CONTROL (formato vigente de lunes a viernes, Excel desde el 26-10-2026) son:
  - Huixquilucan→Toreo (8): ELEKTRA, EDAYO, MIRADOR, ARCOS, BACHO, OFICINA, MAQUINAS, CANOA. ELEKTRA y EDAYO solo existen en este sentido.
  - Toreo→Huixquilucan (7): CALLE 3, L. LINDA (geocerca "LOMA"), CUARTOS, CEBADA, MAQUINAS, OFICINA, ARCOS. El regreso se checa solo hasta ARCOS.
  - Bases (`es_base`): BASE C (salida a Toreo) y BASE A (salida a Huixquilucan). Los ramales San José y Canales están en `datos/paradas_ramales.csv`, con sus bases PLAN SANTA (origen H) y BASE CANALES (origen I); no se cargan a la base: solo sirven para el mapa (FASE 2). Las bases y los radios solo importan para el GPS (FASE 2); en esta entrega las paradas se usan por su nombre y orden.
- `tiempo_programado(id, sentido_id, origen, hora_desde, hora_hasta, parada_id, minutos, vigente_desde)` — semilla en `datos/tiempos_programados.csv`; sustituye la hoja "tiempos" del Excel. Hora programada = SALIDA + minutos. Los minutos salen de las constantes de las fórmulas del Excel (vigentes desde el 26-10-2026, confirmado por Damaris), con la lógica corregida que pidió Damaris (nov 2026):
  - Dos franjas en AMBOS sentidos, según la hora de salida: MAÑANA de 4:00 a 8:59 y TARDE de 9:00 a 23:59 (la franja incluye `hora_desde` y excluye `hora_hasta`). Las salidas de 0:00 a 3:59 pertenecen al día de operación anterior.
  - Códigos de IDA (`origen`):
    - C: mañana 6, 13, 20, 22, 25, 32, 38, 40 min; tarde 8, 15, 23, 26, 30, 36, 42, 44 min (ELEKTRA … CANOA).
    - H (San José, entra en ARCOS): 25, 28, 35, 41, 43 min (ARCOS … CANOA), todo el día.
    - I (Canales; el Excel lo llama también SNTA, es el mismo código): 25, 32, 34, 37, 44, 50, 52 min (EDAYO … CANOA), todo el día. Se corrigió el error "SANTA" de la columna BACHO.
    - BACHO (en el Excel "bacho" o "bachilleres"; transporte escolar hasta Bachilleres): minutos de C según la franja, solo ELEKTRA … BACHO. MIRADOR en la mañana es +20 (Damaris, 29 nov); el +23 del Excel es un error de su fórmula.
  - Códigos de REGRESO (`origen`):
    - NORMAL, H e I: mañana 6, 16, 22, 30, 37, 41, 50 min; tarde 8, 18, 24, 32, 39, 43, 52 min (CALLE 3 … ARCOS).
    - BACHO (de Toreo a Bachilleres): minutos de NORMAL según la franja, se checa solo CALLE 3 … MAQUINAS.
    - CEBADA (sale de Cebada; solo las primeras salidas, la última a las 5:52 (Damaris, 29 nov); después ya son salidas normales de Toreo): 7, 11, 21 min (MAQUINAS, OFICINA, ARCOS). En la tabla: franja 4:00 a 5:53.
  - Se ELIMINAN manzana/MNZ/IXP. Cualquier otro código (yeto, escobal, canchas…) queda como OTRO: se registra la hora real pero sin hora programada ni delta. Solo se opera LUNES A VIERNES.
- `unidad(id, eco, tipo[camion|micro|combi], tipo_origen[C|H]?, dispositivo_id?, activa)` — `eco` es texto. `tipo` lo pidió Carlos; semilla en `datos/unidades.csv` (solo eco y tipo, sin datos personales). Las COMBIS (11, 66, 91, 210) solo se monitorean cuando hacen viaje BACHO (confirmado por Damaris): `POST /api/viajes` con una combi y otro origen responde 422. Si la monitorista captura un eco que no existe, el sistema lo da de alta solo como `camion` (activa); el admin corrige el tipo si hace falta. `dispositivo_id` es de FASE 2.
- `rol_viaje(...)` — rol base de REFERENCIA (no se usa en esta entrega; el checador decide las salidas cada día).
- `jornada(id, fecha_operacion único, estado[abierta|cerrada], creada_por, creada_en, huella?, huella_anterior?)` — NUEVA. Un registro por día de operación: es el "archivo del día" sin copiar archivos. La abre la monitorista con "Nuevo día". `huella` es del nivel 3 (SHA-256 encadenado al cerrar).
- `jornada_acceso(jornada_id, usuario_id)` — NUEVA (propuesta de Carlos), único (jornada_id, usuario_id). Jefes de servicio que la monitorista autorizó a ver ese día. Regla: un jefe ve la jornada solo si está en `jornada_acceso` Y antes de las 4:00 del día siguiente; el admin ve todas (historial); la monitorista ve solo la jornada abierta de hoy.
- `viaje(id, jornada_id, sentido_id, unidad_id, origen, hora_salida_programada, hora_salida_real?, rol_viaje_id?, sin_confirmar)` — CAMBIA: + `jornada_id`. Una fila de la tabla tipo Excel. La salida la avisa el checador ("eco 24 10:32") y la captura la monitorista (`POST /api/viajes`). `hora_salida_real` y `sin_confirmar` son de FASE 2 (GPS) y quedan opcionales. `origen` sale de una lista cerrada: IDA {C, H, I, BACHO, OTRO}, REGRESO {NORMAL, H, I, BACHO, CEBADA, OTRO}; por defecto C (ida) y NORMAL (regreso).
- `posicion(...)` — FASE 2 (GPS). Se conserva.
- `checada(id, viaje_id, parada_id, hora_programada?, hora_real?, delta_min?, amarillo_auto, color_manual?, capturada_por?, capturada_en?, color_manual_por?, color_manual_en?)` — único (viaje_id, parada_id). CAMBIA:
  - `hora_real` ahora es OPCIONAL: al crear el viaje se crea una checada VACÍA por cada punto de control que le toca a su código (con su `hora_programada` ya calculada); la monitorista la llena después. Con origen OTRO se crean las de todos los puntos del sentido, sin hora programada.
  - `color_manual` solo acepta `amarillo` o `sin_color` (los pone la monitorista). Verde y gris NO van aquí: llegan por `solicitud_color` aprobada.
  - `capturada_por` (usuario) y `capturada_en` (timestamptz): quién escribió la hora real y cuándo.
  - `color_manual_por` y `color_manual_en` — NUEVAS (Damaris, 29 nov): quién puso o quitó el amarillo a mano y cuándo; salen en el informe de turno.
- `solicitud_color(id, tipo[verde|gris], checada_id?, viaje_id?, motivo, estado[pendiente|aprobada|rechazada], pedida_por, pedida_en, resuelta_por?, resuelta_en?, comentario_jefe?)` — NUEVA. Verde = una celda (`checada_id`); gris = todo el viaje (`viaje_id`). Máximo una pendiente por celda o viaje.
- `nota_turno(id, jornada_id, texto, autor, creada_en)` — NUEVA. Notas libres del informe de turno (p. ej. unidades fuera de geocerca).
- `usuario(id, nombre, rol[monitorista|jefe_servicio|admin], hash_password, activo, debe_cambiar)` — CAMBIA el rol. Monitorista = Damaris; jefe de servicio = aprueba; admin = jefe de monitoristas (persona distinta del jefe de servicio).
  - `activo` (boolean, NOT NULL, default true) — NUEVA (v4): una cuenta desactivada no puede entrar. Se desactiva, **nunca se borra**, porque las capturas guardan quién las hizo (`capturada_por`, `pedida_por`…).
  - `debe_cambiar` (boolean, NOT NULL, default false) — NUEVA (v4): true cuando la persona tiene una contraseña temporal.

Zona horaria: America/Mexico_City. Guardar en BD con zona horaria (timestamptz). `tiempo_programado.hora_hasta` "24:00" se guarda como 23:59:59 (Python no maneja 24:00); como la franja excluye la hora final, una salida a las 23:59 entra bien.
Día de operación (jornada): de 4:00 a 3:59 del día siguiente. Una hora (salida o real) de 0:00 a 3:59 es del día calendario siguiente pero pertenece a la jornada anterior; una salida en ese rango usa la franja de la TARDE (decidido por Lili).
Festivos entre semana: fuera de esta entrega; el sistema usa los tiempos de lunes a viernes. `# TODO fase 2`.

## 6. Contrato de API (el frontend solo usa esto)

Toda dirección, menos el login, pide `Authorization: Bearer <token>`. Horas en JSON como texto "HH:MM" (hora local); fechas "AAAA-MM-DD".

Cómo viaja el login (acordado en el grupo, 28 nov):
- `POST /api/auth/login` devuelve un token; el frontend lo guarda en el navegador y lo manda en CADA petición en el encabezado `Authorization: Bearer <token>`.
- El token es un JWT firmado con la variable de entorno `JWT_SECRET` (secreto de Codespaces / Render; nunca en el código). Lleva `sub` (usuario_id), `rol` y `exp`: el del `jefe_servicio` vence a las 4:00 del día siguiente (pedido por Damaris); el de monitorista y admin, a las 12 h. Librería: PyJWT (votaron sí Jesús y Lili; falta Damaris), se agrega a `requirements.txt` en el PR de Carlos.
- `backend/app/seguridad.py` (Carlos) expone tres funciones que usan todas las direcciones:
  - `usuario_actual()` (dependencia de FastAPI) → `{id, nombre, rol}`; sin token o token vencido/alterado → 401.
  - `requiere_rol(*roles)` → 403 si el rol no está permitido (p. ej. solo `jefe_servicio` aprueba solicitudes).
  - `puede_ver_jornada(usuario, jornada)` → aplica la regla de `jornada_acceso`; si no puede → 403.
- Errores: 401 = no hay sesión (el frontend manda al login); 403 = sí hay sesión pero no tiene permiso.

Cuentas y días (Carlos):
- `POST /api/auth/login` `{nombre, password}` → `{token, rol, nombre, debe_cambiar}`. Contraseña bien pero cuenta desactivada → 403 "Esta cuenta está desactivada. Habla con el administrador."
- `GET /api/usuarios/jefes` → `[{id, nombre}]` (monitorista y admin): los jefes de servicio **activos** para elegir en "Nuevo día" (CAMBIA en v4: antes devolvía todos).
- `POST /api/jornadas` `{jefes: [usuario_id, …]}` → abre la jornada de hoy (monitorista). Si ya existe, responde esa misma jornada (200) en lugar de crear otra o dar error: así un doble clic o una página recargada no confunden a la monitorista. `PATCH /api/jornadas/{id}` `{jefes: [usuario_id, …]}` → cambia qué jefes la ven (p. ej. autorizar a otro a media jornada). `GET /api/jornadas/hoy` → la jornada abierta (o 404). `GET /api/jornadas` (historial, admin) · `GET /api/jornadas/{id}/csv`.
- `POST /api/jornadas/{id}/cerrar` (monitorista de hoy o admin) → la jornada queda `cerrada` y ya no se captura (409 en viajes y checadas); se cierra a las 22:30. `POST /api/jornadas/{id}/reabrir` (solo admin, antes de las 4:00 del día siguiente) → vuelve a `abierta`. Si la de hoy está cerrada, `GET /api/jornadas/hoy` responde 404 "El día de hoy ya se cerró".

Administración de usuarios (v4, US34–US37; servidor: Carlos, pantallas: Lili):
- `POST /api/auth/cambiar-password` `{actual, nueva}` (cualquiera con sesión) → 200 `{ok: true}` y `debe_cambiar = false`. `actual` incorrecta → **400** (no 401: el frontend cierra la sesión con cualquier 401). `nueva` de menos de 8 caracteres o igual a la actual → 422.
- `GET /api/usuarios` (admin) → `[{id, nombre, rol, activo, debe_cambiar}]` ordenado por rol y nombre. **Nunca** el hash.
- `POST /api/usuarios` `{nombre, rol}` (admin) → 201 `{id, nombre, rol, activo: true, debe_cambiar: true, password_temporal}`. `nombre`: 3–30 caracteres, minúsculas, números, punto o guion bajo; se guarda en minúsculas. Ya existe (sin importar mayúsculas) → 409. Rol inválido → 422.
- `POST /api/usuarios/{id}/restablecer` (admin) → `{id, nombre, password_temporal}` y `debe_cambiar = true`. No existe → 404.
- `PATCH /api/usuarios/{id}` `{activo}` (admin) → el usuario actualizado (`{id, nombre, rol, activo, debe_cambiar}`). Desactivar la propia cuenta → 409 "No puedes desactivar tu propia cuenta".
- Reglas de seguridad:
  - La contraseña temporal la genera el **servidor** con `secrets` (10 caracteres, sin letras que se confunden como 0/O, 1/l/I). Se muestra **una sola vez** en la respuesta; nunca se guarda en claro ni se escribe en logs (solo su hash bcrypt).
  - Si una cuenta se desactiva, su token deja de servir **de inmediato**: `usuario_actual()` revisa en la base que siga activa → 401.
  - `debe_cambiar` lo hace cumplir el frontend (manda a la pantalla "Cambiar contraseña"). Que el servidor también lo bloquee es opcional, solo si sobra tiempo.
  - No hay "recuperar por correo": el sistema no maneja correos. Si alguien olvida su contraseña, el admin la restablece.

Checadas (Jesús):
- `POST /api/viajes` `{jornada_id, sentido_id, eco, origen?, salida: "HH:MM"}` → crea el viaje y sus checadas vacías con su hora programada; responde la FILA completa (forma de abajo). 422 si el origen no es válido para el sentido o si es una combi fuera de un viaje BACHO.
- `PATCH /api/viajes/{id}` `{eco?, origen?, salida?}` → recalcula horas programadas y deltas; responde la fila. Si el cambio de origen quitara puntos que ya tienen hora real → 409.
- `DELETE /api/viajes/{id}` → solo si ninguna checada tiene hora real (para corregir capturas por error).
- `PATCH /api/checadas/{id}` `{hora_real: "1432" | "14:32" | null}` → guarda (null = borrar), calcula delta y recalcula el amarillo en ese punto; responde `{cambiadas: [celda, …]}` con la celda editada y las de arriba/abajo cuyo color cambió (cada una con `viaje_id` y `punto`).
- `PATCH /api/checadas/{id}/color` `{color_manual: "amarillo" | "sin_color" | null}` (null = volver al automático) → responde la celda.
- `GET /api/checadas?jornada_id=&sentido_id=` → la tabla de un sentido (Lili lo pide dos veces, una por sentido; Damaris captura los dos a la vez). Forma (= `frontend/demo/checadas_demo.json`):
  `{jornada_id, sentido_id, sentido, fecha, puntos: [nombres en orden], filas: [{viaje_id, eco, origen, salida, color_viaje: null|"gris", solicitud_pendiente, checadas: {PUNTO: celda | null}}]}`
  donde `celda = {checada_id, hora_programada, hora_real, delta_min, color: null|"amarillo"|"verde", solicitud_pendiente: null | {solicitud_id, tipo}}`. Un punto que no le toca al código del viaje (p. ej. ELEKTRA para H) va como `null`. Filas ordenadas por salida.
- `POST /api/solicitudes` `{tipo: "verde", checada_id, motivo}` o `{tipo: "gris", viaje_id, motivo}` (monitorista) · `GET /api/solicitudes?jornada_id=&estado=pendiente` (jefe, monitorista) · `PATCH /api/solicitudes/{id}` `{decision: "aprobar"|"rechazar", comentario?}` (solo jefe_servicio).
- `GET /api/pronostico?jornada_id=&sentido_id=` (nivel 3, Jesús; `sentido_id` opcional: sin él, los dos sentidos) → `{jornada_id, generado_a_las, error_promedio_min, pronosticos: [{viaje_id, eco, sentido_id, sentido, salida, checada_id, punto, hora_programada, delta_pronosticado, hora_pronosticada, basado_en}]}`.
  - Solo viajes EN CURSO: ya salieron o salen en la próxima hora, y les falta algún punto programado de hace menos de 30 min. Se pronostican los puntos sin hora real DESPUÉS del último capturado. Sin origen OTRO.
  - `basado_en`: `ultima_checada` (ya tiene al menos una hora) o `sin_checadas` (aún no tiene). Con checadas el error promedio es ~2.0 min; sin checadas, ~3.5 min (`error_promedio_min` es el de con checadas).
  - Es un APOYO: no cambia la tabla, ni colores, ni el informe. Se ve con el mismo acceso que la tabla (403 sin acceso, 404 si no existe la jornada). 503 si falta el modelo.
  - Modelo (versión 2, por tramos; 30 nov): la unidad CONSERVA el retraso que trae (así lo muestran los Excels: no se recupera) y en cada tramo suma lo que se pronostica que se tarde de más. Lo de más por tramo = regresión lineal con el tramo, la franja y lo de más de las últimas 3 unidades en ese tramo (45 min). Sin capturas, el primer punto = otra regresión con el punto, la franja y la diferencia de las últimas 3 unidades ahí. Se entrena con `ia/entrenar_pronostico.py` (scikit-learn, solo ahí) con las checadas del 3 al 7 de nov (`ia/datos/checadas_historial.csv`, sin nombres). El backend solo lee `ia/pronostico_coeficientes.json`. Ver `ia/README.md`.
- `GET /api/tramos?jornada_id=&sentido_id=` (nivel 3, Jesús; pantalla "Estado de la ruta" de Lili; `sentido_id` opcional) → `{jornada_id, generado_a_las, ventana_ahora_min: 45, unidades_ahora: 3, horizonte_min: 60, umbrales_min: {normal: 2, trafico: 5}, error_promedio_min, sentidos: [{sentido_id, sentido, puntos: [..], tramos: [{desde, hasta, minutos_programados, ahora: vista, proxima_hora: vista}]}]}` con `vista = {minutos, extra_min, estado: libre|normal|trafico|sin_datos, unidades}`.
  - Tramo = dos puntos de control seguidos. `extra_min` = minutos de más (o de menos) ENTRE esos dos puntos contra lo programado (diferencia en el punto final − en el inicial), promedio de las unidades usadas. Estado: libre < 2 · normal 2–4 · trafico ≥ 5 · sin_datos sin unidades.
  - `ahora`: horas REALES; las últimas 3 unidades que terminaron el tramo en los últimos 45 min. `proxima_hora`: PRONÓSTICO de la IA de las unidades en camino que terminan el tramo en los próximos 60 min.
  - `minutos_programados`: del código normal (C / NORMAL) a esta hora; `minutos` = programados + extra. Mismo acceso y errores que `/api/pronostico`. Solo consulta.

Informe de turno (Jesús). UNO POR TURNO Y POR PERSONA (Damaris, 29 nov):
- Turnos: mañana 5:00–11:30, tarde 11:30–18:00, noche 18:00–22:30 (solo estos tres; sin los de cámaras, Damaris 29 nov). `GET /api/informe/turnos` → `{turnos: [{clave, nombre, inicio, fin}], actual}`; el turno se elige de la lista (por defecto, el actual).
- `GET /api/informe?jornada_id=&turno=&usuario_id=` → el informe de UNA persona en UN turno (sin `turno`, el actual). La monitorista solo ve el suyo; el jefe autorizado y el admin eligen `usuario_id`. Responde `{jornada_id, fecha, turno, usuario, amarillo: [{viaje_id, eco, sentido, salida, puntos}], amarillo_quitado: [{viaje_id, checada_id, eco, sentido, salida, punto, delta_min, hora, por}], verde: [solicitud], gris: [solicitud], notas: [{nota_id, texto, hora, autor}], texto_whatsapp}`.
  - Parte automática: lo que ESA persona marcó dentro del turno: amarillos de las horas que capturó y los que puso a mano (si el verde se aprobó, sale en verde); `amarillo_quitado`: los que quitó a mano, con la hora y el usuario; y los verdes y grises que pidió (pendientes o aprobados, no los rechazados). Se usa `capturada_por`/`capturada_en`, `color_manual_por`/`color_manual_en` y `pedida_por`/`pedida_en`. Cuenta la sesión con la que se hizo cada cosa (los turnos son rolados).
  - Un inicio de sesión por error no ensucia el informe: el informe se arma con lo que se capturó o pidió, no con los inicios de sesión.
  - Parte libre: `POST /api/notas` `{jornada_id, texto}` (monitorista; p. ej. unidades fuera de geocerca) · `DELETE /api/notas/{id}` (solo la autora, con el día abierto).
  - `texto_whatsapp`: texto de apoyo con el formato de la hoja "Informe de Turno" del Excel ("Se marcaron por tiempo de más las sig. unidades: 85 2045 …").
  - La monitorista saca su informe ANTES de cerrar el día (con el día cerrado solo lo ve el admin).

FASE 2 (en el repo, no usar en la entrega): `GET|POST /api/osmand`, `POST /api/posiciones`.

Reglas de cálculo y color (confirmadas por Damaris, nov 2026):

- Hora real: la monitorista escribe HHMM como en el Excel (447 = 4:47, 1432 = 14:32) o "H:MM". Minutos de 00 a 59; si no, error 422.
- Delta = hora real − hora programada, en minutos enteros (+ tarde, − adelantado). Sin hora programada (origen OTRO) no hay delta ni amarillo.
- AMARILLO automático (Damaris, 2 dic): en un mismo punto de control, sentido y jornada, se ordenan las unidades por `hora_real` (no por salida) y se buscan GRUPOS de 1 a 3 unidades seguidas, comparadas con las dos unidades de las ORILLAS (la de antes del grupo y la de después). Por arriba: se marca el grupo si TODAS van 3 min o más MÁS TARDE que las dos orillas (ej. +1, +5, +2 → el +5; +1, +5, +5, +1 → los dos +5; +1, +5, +5, +5, +1 → los tres). Por abajo: igual, 3 min o más MÁS TEMPRANO que las dos orillas, pero SOLO si las unidades van adelantadas (delta negativo): una unidad a su tiempo no se pinta porque las de los costados vayan tarde (eco 13 +1 entre +6 y +11 → sin amarillo; −2 entre +6 y +11 → amarillo; +4 entre −1 y −2 → amarillo). Un grupo de 4 o más seguidas ya es tráfico general y no se marca. Se necesitan las dos orillas: la primera y la última del día no se marcan solas (la monitorista puede ponerlo a mano). La monitorista puede cambiar cualquier amarillo con la solicitud de color.
- Vista "Diferencias" (frontend): el número del delta en ROJO si va tarde (> 0) y en AZUL si va adelantado (< 0); no se usa verde para adelantado, para no confundirlo con el verde de tráfico (confirmado por Damaris, 28 nov). Es aparte del color de fondo de la celda (amarillo, verde, gris).
- Color de una celda, de mayor a menor prioridad: gris aprobado del viaje (`color_viaje`) → verde aprobado → `color_manual` de la monitorista (amarillo / sin_color) → amarillo automático.
- VERDE (retraso por tráfico, una celda) y GRIS (corrida perdida o unidad descompuesta, todo el viaje): la monitorista los PIDE con un motivo; la celda muestra borde punteado mientras está pendiente; el jefe de servicio aprueba o rechaza. Se guarda quién y cuándo.
- Prioridad: turno de la TARDE. Ida: origen C (desde las 9:00 todas son C). Regreso: NORMAL, H (San José) e I (Canales).

## 7. Reglas de trabajo para la IA

1. Toca solo los archivos de la tarea que te pido. Si necesitas cambiar el contrato (sección 5 o 6), dilo y detente.
2. Código en español para nombres de dominio (unidad, parada, checada), comentarios breves.
3. Nunca escribas contraseñas ni la DATABASE_URL en el código: usa variables de entorno (`.env`, no se sube).
4. Cada cambio debe poder probarse: incluye cómo probarlo (comando o pasos) y, en backend, una prueba con pytest.
5. Nada de datos personales de conductores en el repo (protección de datos personales).
6. Si no sabes un dato operativo (horarios, umbrales, paradas), NO lo inventes: márcalo `# TODO confirmar con Damaris`.
7. No toques el código de FASE 2 (ingesta GPS, simulador) salvo que la tarea lo pida.

## 8. Reglas de trabajo para el equipo

- Nadie sube directo a `main`. Una rama por tarea (`tarea/motor-checadas`), PR pequeño; Damaris revisa y da Merge. Cada quien sube desde su propio Codespace con su cuenta de GitHub.
- Desde que este contrato entra a `main`, nadie cambia una dirección ni una tabla sin avisar en el grupo y hacer PR.
- Antes de empezar: `git pull` de main. Al terminar: PR con captura o evidencia. Main siempre debe arrancar.
- Tablero: GitHub Projects (Por hacer → En proceso → Revisión → Hecho). Si no está en el tablero, no existe.
- Cada noche a las 22:00, cada quien escribe 3 líneas en el grupo: qué terminé, qué sigue, en qué estoy atorado.
- Definición de Terminado: funciona en el despliegue (no "en mi compu"), tiene prueba/evidencia, PR aprobado.
