"""Pruebas de la administración de usuarios y del cambio de contraseña (SQLite en memoria, sin Supabase).

Reutilizan las fixtures de test_cuentas_y_jornadas.py: usuarios damaris (monitorista), jefe, jefe2 y admin,
todos con la contraseña CLAVE.
"""
from backend.tests.test_cuentas_y_jornadas import (  # noqa: F401  (las fixtures se reutilizan)
    ADMIN, CLAVE, DAMARIS, JEFE, cliente, entrar, motor, reloj,
)

CAMBIAR = "/api/auth/cambiar-password"


def login(cliente, nombre, password):
    return cliente.post("/api/auth/login", json={"nombre": nombre, "password": password})


def crear(cliente, nombre, rol="monitorista"):
    return cliente.post("/api/usuarios", json={"nombre": nombre, "rol": rol}, headers=entrar(cliente, "admin"))


# ---------- Alta ----------

def test_admin_crea_usuario_con_password_temporal(cliente):
    r = crear(cliente, "Lupita.M")
    assert r.status_code == 201
    datos = r.json()
    assert datos["nombre"] == "lupita.m"  # se guarda en minúsculas
    assert datos["rol"] == "monitorista" and datos["activo"] is True and datos["debe_cambiar"] is True
    assert "hash_password" not in r.text

    temporal = datos["password_temporal"]
    assert len(temporal) == 10 and not set(temporal) & set("0O1lI")  # sin letras que se confunden

    entrada = login(cliente, "lupita.m", temporal)
    assert entrada.status_code == 200 and entrada.json()["debe_cambiar"] is True


def test_login_normal_trae_debe_cambiar_false(cliente):
    assert login(cliente, "damaris", CLAVE).json()["debe_cambiar"] is False


def test_nombre_repetido_invalido_o_rol_invalido(cliente):
    assert crear(cliente, "Damaris").status_code == 409  # ya existe, aunque cambien las mayúsculas
    assert crear(cliente, "ab").status_code == 422  # muy corto
    assert crear(cliente, "con espacio").status_code == 422
    assert crear(cliente, "nuevo", rol="chofer").status_code == 422


def test_solo_el_admin_administra_usuarios(cliente):
    for quien in ("damaris", "jefe"):
        h = entrar(cliente, quien)
        assert cliente.get("/api/usuarios", headers=h).status_code == 403
        assert cliente.post("/api/usuarios", json={"nombre": "otro1", "rol": "monitorista"}, headers=h).status_code == 403
        assert cliente.post(f"/api/usuarios/{DAMARIS}/restablecer", headers=h).status_code == 403
        assert cliente.patch(f"/api/usuarios/{DAMARIS}", json={"activo": False}, headers=h).status_code == 403


def test_lista_por_rol_y_nombre_sin_hash(cliente):
    r = cliente.get("/api/usuarios", headers=entrar(cliente, "admin"))
    assert r.status_code == 200
    assert [(u["rol"], u["nombre"]) for u in r.json()] == [
        ("admin", "admin"), ("jefe_servicio", "jefe"), ("jefe_servicio", "jefe2"), ("monitorista", "damaris"),
    ]
    assert "hash_password" not in r.text


# ---------- Cambiar contraseña ----------

def test_cambiar_password(cliente):
    h = entrar(cliente, "damaris")
    assert cliente.post(CAMBIAR, json={"actual": "no-es-esta", "nueva": "nueva-clave-1"}, headers=h).status_code == 400
    assert cliente.post(CAMBIAR, json={"actual": CLAVE, "nueva": "corta"}, headers=h).status_code == 422
    assert cliente.post(CAMBIAR, json={"actual": CLAVE, "nueva": CLAVE}, headers=h).status_code == 422

    r = cliente.post(CAMBIAR, json={"actual": CLAVE, "nueva": "nueva-clave-1"}, headers=h)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert login(cliente, "damaris", CLAVE).status_code == 401  # la vieja ya no sirve
    nueva = login(cliente, "damaris", "nueva-clave-1")
    assert nueva.status_code == 200 and nueva.json()["debe_cambiar"] is False


def test_cambiar_password_sin_sesion_es_401(cliente):
    assert cliente.post(CAMBIAR, json={"actual": CLAVE, "nueva": "otra-clave-1"}).status_code == 401


def test_el_usuario_nuevo_cambia_su_temporal(cliente):
    temporal = crear(cliente, "nueva.moni").json()["password_temporal"]
    h = {"Authorization": "Bearer " + login(cliente, "nueva.moni", temporal).json()["token"]}
    assert cliente.post(CAMBIAR, json={"actual": temporal, "nueva": "mi-clave-propia"}, headers=h).status_code == 200
    assert login(cliente, "nueva.moni", "mi-clave-propia").json()["debe_cambiar"] is False


# ---------- Restablecer ----------

def test_restablecer(cliente):
    admin = entrar(cliente, "admin")
    r = cliente.post(f"/api/usuarios/{DAMARIS}/restablecer", headers=admin)
    assert r.status_code == 200
    datos = r.json()
    assert datos["id"] == DAMARIS and datos["nombre"] == "damaris" and len(datos["password_temporal"]) == 10
    assert login(cliente, "damaris", CLAVE).status_code == 401  # la anterior ya no sirve
    assert login(cliente, "damaris", datos["password_temporal"]).json()["debe_cambiar"] is True
    assert cliente.post("/api/usuarios/999/restablecer", headers=admin).status_code == 404


# ---------- Desactivar ----------

def test_desactivar_bloquea_el_login_y_el_token_viejo(cliente):
    viejo = entrar(cliente, "damaris")  # token sacado ANTES de desactivar
    admin = entrar(cliente, "admin")
    r = cliente.patch(f"/api/usuarios/{DAMARIS}", json={"activo": False}, headers=admin)
    assert r.status_code == 200 and r.json()["activo"] is False
    assert "hash_password" not in r.text

    bloqueado = login(cliente, "damaris", CLAVE)
    assert bloqueado.status_code == 403
    assert bloqueado.json()["detail"] == "Esta cuenta está desactivada. Habla con el administrador."
    assert login(cliente, "damaris", "no-es-esta").status_code == 401  # contraseña mal: no se revela nada
    assert cliente.get("/api/jornadas/hoy", headers=viejo).status_code == 401

    # Se puede volver a activar.
    assert cliente.patch(f"/api/usuarios/{DAMARIS}", json={"activo": True}, headers=admin).status_code == 200
    assert login(cliente, "damaris", CLAVE).status_code == 200


def test_el_admin_no_se_desactiva_a_si_mismo(cliente):
    admin = entrar(cliente, "admin")
    r = cliente.patch(f"/api/usuarios/{ADMIN}", json={"activo": False}, headers=admin)
    assert r.status_code == 409 and r.json()["detail"] == "No puedes desactivar tu propia cuenta"
    assert cliente.patch("/api/usuarios/999", json={"activo": False}, headers=admin).status_code == 404


def test_jefe_desactivado_no_sale_ni_se_puede_autorizar(cliente):
    cliente.patch(f"/api/usuarios/{JEFE}", json={"activo": False}, headers=entrar(cliente, "admin"))
    damaris = entrar(cliente, "damaris")
    assert [j["nombre"] for j in cliente.get("/api/usuarios/jefes", headers=damaris).json()] == ["jefe2"]
    assert cliente.post("/api/jornadas", json={"jefes": [JEFE]}, headers=damaris).status_code == 422