#!/usr/bin/env bash
# Diagnóstico del clasificador: dependencias, contenedores, API, Ollama y privilegios de la BD.
set -u
cd "$(dirname "$0")"

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

POSTGRES_DB="${POSTGRES_DB:-clasificador}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
errores=0

ok()    { echo "[ OK ]  $*"; }
fallo() { echo "[FALLO] $*"; errores=$((errores + 1)); }
aviso() { echo "[AVISO] $*"; }

echo "== Dependencias =="
if command -v docker >/dev/null 2>&1; then ok "docker instalado"; else fallo "docker no encontrado"; fi
if docker compose version >/dev/null 2>&1; then ok "docker compose disponible"; else fallo "docker compose no disponible"; fi
if command -v python3 >/dev/null 2>&1; then
  ok "python3: $(python3 --version 2>&1)"
else
  aviso "python3 no encontrado (solo necesario para desarrollo local)"
fi

echo
echo "== Contenedores =="
for contenedor in db-ia clasificador-app; do
  estado=$(docker inspect -f '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}sin-healthcheck{{end}}' "$contenedor" 2>/dev/null || echo "no existe")
  case "$estado" in
    running/healthy|running/sin-healthcheck) ok "$contenedor: $estado" ;;
    *) fallo "$contenedor: $estado" ;;
  esac
done

echo
echo "== API =="
if curl -fsS --max-time 5 http://localhost:8000/health >/tmp/health.json 2>/dev/null; then
  ok "GET /health -> $(cat /tmp/health.json)"
else
  fallo "La API no responde en http://localhost:8000/health"
fi

echo
echo "== Ollama =="
if curl -fsS --max-time 3 http://localhost:11434/api/tags >/dev/null 2>&1; then
  ok "Ollama responde en localhost:11434"
else
  aviso "Ollama no responde en localhost:11434 (el motor eco sigue funcionando)"
fi

echo
echo "== Privilegios del rol app_ia =="
salida=$(docker exec db-ia psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT has_table_privilege('app_ia','clasificaciones','INSERT')||'|'||has_table_privilege('app_ia','clasificaciones','UPDATE')||'|'||has_table_privilege('app_ia','clasificaciones','DELETE')" 2>/dev/null)
if [ "$salida" = "t|f|f" ]; then
  ok "app_ia: INSERT permitido; UPDATE y DELETE denegados"
else
  fallo "Privilegios inesperados para app_ia (resultado: '${salida:-sin respuesta}')"
fi

echo
if [ "$errores" -eq 0 ]; then
  echo "Diagnóstico completado sin fallos."
else
  echo "Diagnóstico terminó con $errores fallo(s)."
fi
exit "$errores"