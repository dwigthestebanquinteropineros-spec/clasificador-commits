import uuid

import psycopg2
import pytest
import requests
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def _db_disponible() -> bool:
    try:
        main._conectar().close()
        return True
    except psycopg2.Error:
        return False


requiere_db = pytest.mark.skipif(not _db_disponible(), reason="PostgreSQL no disponible")


class _RespuestaFalsa:
    """Imita la respuesta de Ollama sin invocar el servicio real."""

    def __init__(self, datos):
        self._datos = datos

    def raise_for_status(self):
        return None

    def json(self):
        return self._datos


@pytest.mark.parametrize(
    ("mensaje", "categoria"),
    [
        ("feat: agrega autenticación", "feat"),
        ("fix(auth)!: corrige validación de token", "fix"),
        ("docs: actualiza el README", "docs"),
        ("Corrige el bug en el login", "fix"),
        ("Agrega soporte para PDF", "feat"),
        ("Actualiza las dependencias", "build"),
        ("Optimiza la consulta de listados", "perf"),
        ("mensaje sin sentido", "otro"),
    ],
)
def test_motor_eco_clasifica(mensaje, categoria):
    respuesta = client.post("/clasificar", json={"mensaje": mensaje})
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["categoria"] == categoria
    assert datos["motor"] == "eco"
    assert 0 <= datos["confianza"] <= 1


def test_mensaje_solo_espacios_rechazado():
    assert client.post("/clasificar", json={"mensaje": "   "}).status_code == 422


def test_mensaje_demasiado_largo_rechazado():
    assert client.post("/clasificar", json={"mensaje": "x" * 501}).status_code == 422


def test_modelo_no_permitido_rechazado():
    respuesta = client.post(
        "/clasificar", json={"mensaje": "x", "motor": "ollama", "modelo": "llama3"}
    )
    assert respuesta.status_code == 422


def test_modelo_con_motor_eco_rechazado():
    respuesta = client.post("/clasificar", json={"mensaje": "x", "modelo": "gemma3:270m"})
    assert respuesta.status_code == 422


def test_motor_ollama_con_respuesta_simulada(monkeypatch):
    monkeypatch.setattr(main.requests, "post", lambda *a, **k: _RespuestaFalsa({"response": " fix\n"}))
    monkeypatch.setattr(main, "guardar_clasificacion", lambda **k: False)

    respuesta = client.post(
        "/clasificar",
        json={"mensaje": "corrige un crash", "motor": "ollama", "modelo": "qwen2.5:0.5b"},
    )
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["categoria"] == "fix"
    assert datos["motor"] == "ollama"
    assert datos["modelo"] == "qwen2.5:0.5b"
    assert datos["persistido"] is False


def test_ollama_caido_devuelve_503(monkeypatch):
    def _falla(*args, **kwargs):
        raise requests.ConnectionError("sin conexión")

    monkeypatch.setattr(main.requests, "post", _falla)
    respuesta = client.post("/clasificar", json={"mensaje": "x", "motor": "ollama"})
    assert respuesta.status_code == 503


def test_health_responde():
    respuesta = client.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json()["db"] in {"ok", "error"}


@requiere_db
def test_persistencia_en_base_de_datos():
    mensaje = f"test: persistencia {uuid.uuid4()}"
    respuesta = client.post("/clasificar", json={"mensaje": mensaje})
    assert respuesta.status_code == 200
    assert respuesta.json()["persistido"] is True

    conexion = main._conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM clasificaciones WHERE mensaje = %s", (mensaje,))
            assert cursor.fetchone()[0] >= 1
    finally:
        conexion.close()