#!/usr/bin/env bash
# Prepara el entorno: valida requisitos, crea .env con contraseñas aleatorias,
# opcionalmente instala dependencias locales y levanta los contenedores.
# Uso: ./setup.sh [--local]
set -euo pipefail
cd "$(dirname "$0")"

echo "==> Verificando requisitos"
command -v docker >/dev/null 2>&1 || { echo "Error: instala Docker."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Error: se requiere Docker Compose v2."; exit 1; }

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 12) else 1)' 2>/dev/null; then
  echo "AVISO: Python 3.12 es recomendado para desarrollo local."
fi

if [ ! -f .env ]; then
  echo "==> Creando .env con contraseñas aleatorias"
  cp .env.example .env
  generar() { openssl rand -hex 16 2>/dev/null || python3 -c 'import secrets; print(secrets.token_hex(16))'; }
  clave_pg=$(generar)
  clave_app=$(generar)
  sed -i.bak \
    -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=${clave_pg}/" \
    -e "s/^APP_DB_PASSWORD=.*/APP_DB_PASSWORD=${clave_app}/" \
    -e "s/^DB_PASSWORD=.*/DB_PASSWORD=${clave_app}/" \
    .env
  rm -f .env.bak
  chmod 600 .env
else
  echo "==> .env ya existe; se conserva."
fi

if [ "${1:-}" = "--local" ]; then
  echo "==> Creando entorno virtual para desarrollo local"
  python3 -m venv .venv
  # shellcheck disable=SC1091
  . .venv/bin/activate
  pip install --upgrade pip
  pip install -r requirements.txt pytest==8.3.4 httpx==0.28.1 ruff==0.8.4
fi

if command -v ollama >/dev/null 2>&1; then
  echo "==> Descargando modelos de Ollama"
  for modelo in gemma3:270m qwen2.5:0.5b qwen2.5-coder:1.5b; do
    ollama pull "$modelo" || echo "AVISO: no se pudo descargar $modelo"
  done
else
  echo "AVISO: Ollama no está instalado. El motor 'eco' funcionará igualmente."
fi

echo "==> Levantando contenedores"
docker compose up -d --build

echo
echo "Listo. API: http://localhost:8000  |  Documentación: http://localhost:8000/docs"
echo "Diagnóstico: ./diagnostico.sh"