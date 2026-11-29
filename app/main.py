"""Clasificador de mensajes de commit: motor de reglas (eco) o IA local vía Ollama."""

import logging
import os
import re
import time
from typing import Literal, Optional

import psycopg2
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()

logger = logging.getLogger("clasificador")

CATEGORIAS = ("feat", "fix", "docs", "style", "refactor", "test", "chore", "perf", "build", "ci", "otro")
ModeloOllama = Literal["gemma3:270m", "qwen2.5:0.5b", "qwen2.5-coder:1.5b"]
MODELO_OLLAMA_POR_DEFECTO = "gemma3:270m"
OLLAMA_URL_POR_DEFECTO = "http://localhost:11434/api/generate"

PREFIJO_CONVENCIONAL = re.compile(
    r"^\s*(feat|fix|docs|style|refactor|test|chore|perf|build|ci)(\([^)]*\))?!?:",
    re.IGNORECASE,
)

REGLAS_PALABRAS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("fix", re.compile(r"\b(fix|corrige|corregir|arregla|arreglar|bug|error|falla|crash)\b", re.I)),
    ("feat", re.compile(r"\b(add|agrega|agregar|añade|añadir|implementa|implementar|nueva?|nuevo|feature|soporte)\b", re.I)),
    ("docs", re.compile(r"\b(docs?|documenta|documentación|readme|comentarios?)\b", re.I)),
    ("test", re.compile(r"\b(tests?|pruebas?|unit|cobertura)\b", re.I)),
    ("perf", re.compile(r"\b(optimiza|optimizar|rendimiento|performance|caché|cache)\b", re.I)),
    ("refactor", re.compile(r"\b(refactor|refactoriza|reestructura|limpia|simplifica)\b", re.I)),
    ("style", re.compile(r"\b(formato|indenta|espacios|estilo|lint|format)\b", re.I)),
    ("build", re.compile(r"\b(dependencias?|bump|actualiza|dependabot|requirements|docker)\b", re.I)),
    ("ci", re.compile(r"\b(ci|pipeline|workflow|github actions)\b", re.I)),
)

app = FastAPI(title="Clasificador de mensajes de commit", version="1.0.0")


# ---------- Modelos de entrada y salida ----------

class SolicitudClasificacion(BaseModel):
    mensaje: str = Field(..., min_length=1, max_length=500, description="Mensaje de commit")
    motor: Literal["eco", "ollama"] = "eco"
    modelo: Optional[ModeloOllama] = None

    @field_validator("mensaje")
    @classmethod
    def _no_vacio(cls, valor: str) -> str:
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El mensaje no puede estar vacío")
        return limpio

    @model_validator(mode="after")
    def _modelo_solo_con_ollama(self):
        if self.motor == "eco" and self.modelo is not None:
            raise ValueError("'modelo' solo aplica cuando motor='ollama'")
        return self


class RespuestaClasificacion(BaseModel):
    categoria: str
    confianza: float
    motor: str
    modelo: Optional[str]
    latencia_ms: float
    persistido: bool


# ---------- Motores de inferencia ----------

def clasificar_eco(mensaje: str) -> tuple[str, float]:
    """Motor por expresiones regulares. Sin consumo de RAM adicional."""
    coincidencia = PREFIJO_CONVENCIONAL.match(mensaje)
    if coincidencia:
        return coincidencia.group(1).lower(), 0.99
    for categoria, patron in REGLAS_PALABRAS:
        if patron.search(mensaje):
            return categoria, 0.7
    return "otro", 0.3


def _construir_prompt(mensaje: str) -> str:
    return (
        "Clasifica el siguiente mensaje de commit de git en UNA de estas categorías: "
        + ", ".join(CATEGORIAS)
        + ". Responde solo con la categoría en minúsculas, sin explicación.\n\n"
        f"Mensaje: {mensaje}\nCategoría:"
    )


def clasificar_ollama(mensaje: str, modelo: str) -> tuple[str, float]:
    """Consume la API REST local de Ollama (/api/generate)."""
    url = os.getenv("OLLAMA_URL", OLLAMA_URL_POR_DEFECTO)
    timeout = float(os.getenv("OLLAMA_TIMEOUT", "30"))
    payload = {
        "model": modelo,
        "prompt": _construir_prompt(mensaje),
        "stream": False,
        "options": {"temperature": 0, "num_predict": 8},
    }
    try:
        respuesta = requests.post(url, json=payload, timeout=timeout)
        respuesta.raise_for_status()
        texto = str(respuesta.json().get("response", "")).strip().lower()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Ollama no disponible o respuesta inválida: %s", exc)
        raise HTTPException(status_code=503, detail="El motor Ollama no está disponible") from exc

    for categoria in CATEGORIAS:
        if re.search(rf"\b{categoria}\b", texto):
            return categoria, 0.9
    raise HTTPException(status_code=502, detail="Ollama devolvió una respuesta no interpretable")


# ---------- Persistencia ----------

def _conectar():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "clasificador"),
        user=os.getenv("DB_USER", "app_ia"),
        password=os.getenv("DB_PASSWORD", ""),
        connect_timeout=5,
    )


def guardar_clasificacion(*, mensaje: str, categoria: str, confianza: float,
                          motor: str, modelo: Optional[str], latencia_ms: float) -> bool:
    """Inserta el resultado. Solo usa INSERT: el rol app_ia no tiene UPDATE ni DELETE."""
    try:
        conexion = _conectar()
    except psycopg2.Error:
        logger.exception("No se pudo conectar a la base de datos")
        return False
    try:
        with conexion, conexion.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO clasificaciones (mensaje, categoria, confianza, motor, modelo, latencia_ms)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (mensaje, categoria, confianza, motor, modelo, latencia_ms),
            )
        return True
    except psycopg2.Error:
        logger.exception("Error al guardar la clasificación")
        return False
    finally:
        conexion.close()


# ---------- Endpoints ----------

@app.get("/health")
def health():
    try:
        _conectar().close()
        estado_db = "ok"
    except psycopg2.Error:
        estado_db = "error"
    return {"status": "ok" if estado_db == "ok" else "degradado", "db": estado_db}


@app.post("/clasificar", response_model=RespuestaClasificacion)
def clasificar(solicitud: SolicitudClasificacion):
    inicio = time.perf_counter()

    if solicitud.motor == "ollama":
        modelo = solicitud.modelo or MODELO_OLLAMA_POR_DEFECTO
        categoria, confianza = clasificar_ollama(solicitud.mensaje, modelo)
    else:
        modelo = None
        categoria, confianza = clasificar_eco(solicitud.mensaje)

    latencia_ms = round((time.perf_counter() - inicio) * 1000, 2)
    persistido = guardar_clasificacion(
        mensaje=solicitud.mensaje,
        categoria=categoria,
        confianza=confianza,
        motor=solicitud.motor,
        modelo=modelo,
        latencia_ms=latencia_ms,
    )

    return RespuestaClasificacion(
        categoria=categoria,
        confianza=confianza,
        motor=solicitud.motor,
        modelo=modelo,
        latencia_ms=latencia_ms,
        persistido=persistido,
    )