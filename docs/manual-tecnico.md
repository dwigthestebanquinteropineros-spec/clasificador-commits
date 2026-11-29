# Manual técnico

## 1. Requisitos

- Docker Engine 24+ y Docker Compose v2.
- Para el motor `ollama`: Ollama instalado en el equipo anfitrión.
- Para desarrollo local: Python 3.12.

En Linux, Ollama debe escuchar en todas las interfaces para que los contenedores lo alcancen:

```bash
OLLAMA_HOST=0.0.0.0 ollama serve
```

## 2. Instalación

```bash
git clone <repositorio> clasificador-commits
cd clasificador-commits
./setup.sh
```

`setup.sh` crea `.env` con contraseñas aleatorias, descarga los modelos de Ollama si está instalado y levanta los contenedores. Para desarrollo local, usa `./setup.sh --local`, que además instala las dependencias en un entorno virtual.

## 3. Variables de entorno

| Variable | Obligatoria | Valor por defecto | Descripción |
|---|---|---|---|
| `POSTGRES_DB` | No | `clasificador` | Nombre de la base de datos |
| `POSTGRES_USER` | No | `postgres` | Superusuario (solo administración) |
| `POSTGRES_PASSWORD` | Sí | — | Contraseña del superusuario |
| `APP_DB_PASSWORD` | Sí | — | Contraseña del rol `app_ia` (se usa en `init.sql`) |
| `DB_HOST` | No | `localhost` | Host de PostgreSQL (en Compose se fija a `db-ia`) |
| `DB_PORT` | No | `5432` | Puerto de PostgreSQL |
| `DB_NAME` | No | `clasificador` | Base de datos de la aplicación |
| `DB_USER` | No | `app_ia` | Rol de la aplicación |
| `DB_PASSWORD` | Sí | — | Contraseña del rol de la aplicación (igual a `APP_DB_PASSWORD`) |
| `OLLAMA_URL` | No | `http://localhost:11434/api/generate` | En Compose se fija a `host.docker.internal` |
| `OLLAMA_TIMEOUT` | No | `30` | Tiempo máximo de espera a Ollama, en segundos |

Importante: no definas `OLLAMA_URL` en `.env` si usas Docker Compose; el valor de `localhost` no es accesible desde el contenedor.

## 4. Operación

```bash
docker compose up -d          # Levantar
docker compose down           # Detener (conserva datos)
docker compose down -v        # Detener y ELIMINAR datos (irreversible)
docker compose logs -f app    # Ver logs de la aplicación
./diagnostico.sh              # Verificar estado completo
```

La documentación interactiva está en `http://localhost:8000/docs`.

## 5. Referencia de la API

### `GET /health`

Devuelve `{"status": "ok", "db": "ok"}` si la base de datos responde. Si no, `status` vale `degradado` y `db` vale `error`, con código 200.

### `POST /clasificar`

Cuerpo:

```json
{
  "mensaje": "fix(auth): corrige validación de token",
  "motor": "eco",
  "modelo": null
}
```

- `mensaje`: texto de 1 a 500 caracteres, sin ser solo espacios.
- `motor`: `eco` (por defecto) u `ollama`.
- `modelo`: solo válido con `motor="ollama"`. Valores: `gemma3:270m`, `qwen2.5:0.5b`, `qwen2.5-coder:1.5b`.

Respuesta:

```json
{
  "categoria": "fix",
  "confianza": 0.99,
  "motor": "eco",
  "modelo": null,
  "latencia_ms": 0.42,
  "persistido": true
}
```

Códigos de respuesta:

| Código | Causa |
|---|---|
| 200 | Clasificación correcta |
| 422 | Entrada inválida (longitud, modelo no permitido, `modelo` con motor `eco`) |
| 502 | Ollama respondió, pero sin una categoría reconocible |
| 503 | Ollama no está disponible o no responde dentro de `OLLAMA_TIMEOUT` |

## 6. Ejemplos de uso

```bash
# Motor de reglas
curl -X POST http://localhost:8000/clasificar \
  -H "Content-Type: application/json" \
  -d '{"mensaje": "feat(api): agrega endpoint de estadísticas"}'

# Motor de IA local
curl -X POST http://localhost:8000/clasificar \
  -H "Content-Type: application/json" \
  -d '{"mensaje": "Optimiza la consulta de listados", "motor": "ollama", "modelo": "qwen2.5:0.5b"}'
```

## 7. Pruebas

```bash
# Pruebas funcionales (usa PostgreSQL si está disponible; si no, omite esos casos)
pytest -v

# Carga con k6 contra el motor eco
k6 run -e BASE_URL=http://localhost:8000 tests/carga/prueba_carga.js

# Caracterización de latencia del motor ollama (secuencial)
python tests/carga/caracterizar_modelo.py --base-url http://localhost:8000 --n 20
```

El script de caracterización genera `resultados_caracterizacion.csv`.

## 8. Mantenimiento de la base de datos

Copia de seguridad:

```bash
docker exec db-ia pg_dump -U postgres clasificador > respaldo_$(date +%F).sql
```

Restauración:

```bash
docker exec -i db-ia psql -U postgres clasificador < respaldo.sql
```

Rotación de la contraseña de `app_ia`: como el rol se crea solo al inicializar el volumen, cambia la clave directamente y actualiza `.env`:

```bash
docker exec db-ia psql -U postgres -c "ALTER ROLE app_ia PASSWORD 'nueva_clave';"
# Actualizar APP_DB_PASSWORD y DB_PASSWORD en .env y reiniciar: docker compose up -d
```

## 9. Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `/health` devuelve `db: error` | Contenedor de BD no sano o contraseña incorrecta | `docker compose ps`; revisar `DB_PASSWORD` |
| 503 con `motor: ollama` | Ollama apagado o escuchando solo en localhost | Iniciar Ollama; en Linux usar `OLLAMA_HOST=0.0.0.0` |
| `init.sql` falla al crear el volumen | psql sin soporte de `\getenv` o `APP_DB_PASSWORD` vacía | Verificar la variable; la imagen usa PostgreSQL 16 |
| `permission denied` en `INSERT` | Se usó un rol distinto de `app_ia` o se recreó el esquema sin grants | Reiniciar con `docker compose down -v` (borra datos) |
| Contenedor `app` en estado `unhealthy` | Aplicación no arranca | `docker compose logs app` |

## 10. Seguridad en producción

- Colocar la API detrás de un proxy inverso con TLS.
- Añadir autenticación (no incluida en esta versión).
- No publicar el puerto 5432 fuera de la red `red-ia`. El `docker-compose.yml` incluido no lo expone al host.
- Rotar contraseñas periódicamente y no subir `.env` al repositorio.