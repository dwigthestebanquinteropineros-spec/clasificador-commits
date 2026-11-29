# Clasificador de Mensajes de Commit con IA Local

API REST que clasifica mensajes de commit de git (`feat`, `fix`, `docs`, `refactor`, etc.) con dos motores:

- **`eco`** (por defecto): expresiones regulares, sin consumo adicional de RAM.
- **`ollama`**: modelos cuantizados locales (`gemma3:270m`, `qwen2.5:0.5b`, `qwen2.5-coder:1.5b`) vía la API de Ollama.

## Stack

Python 3.12 · FastAPI · Uvicorn · Pydantic · PostgreSQL 16 Alpine · Docker Compose · GitHub Actions (ruff, pytest, k6)

## Inicio rápido

Requisitos: Docker con Compose v2. Para el motor de IA, [Ollama](https://ollama.com).

```bash
chmod +x setup.sh diagnostico.sh
./setup.sh
```

Luego abre `http://localhost:8000/docs`.

Si usas Linux y Ollama, ejecútalo escuchando en todas las interfaces para que el contenedor lo alcance:

```bash
OLLAMA_HOST=0.0.0.0 ollama serve
```

## Uso

```bash
curl -X POST http://localhost:8000/clasificar \
  -H "Content-Type: application/json" \
  -d '{"mensaje": "fix(auth): corrige validación de token"}'
```

Con IA local:

```bash
curl -X POST http://localhost:8000/clasificar \
  -H "Content-Type: application/json" \
  -d '{"mensaje": "Optimiza la consulta de listados", "motor": "ollama", "modelo": "gemma3:270m"}'
```

## Desarrollo local

```bash
./setup.sh --local
source .venv/bin/activate
pytest -v
ruff check app tests
uvicorn app.main:app --reload
```

## Pruebas de carga

```bash
k6 run -e BASE_URL=http://localhost:8000 tests/carga/prueba_carga.js
python tests/carga/caracterizar_modelo.py --n 20
```

## Diagnóstico

```bash
./diagnostico.sh
```

## Seguridad

- La aplicación usa el rol `app_ia`, con `CONNECT`, `USAGE`, `SELECT` e `INSERT`. No puede `UPDATE`, `DELETE` ni `DROP`.
- Las contraseñas viven en `.env`, que no se versiona.
- El contenedor corre como usuario no-root (UID 1001).

Más detalles en `docs/informe-tecnico.md` y `docs/manual-tecnico.md`.

## Estructura

```text
clasificador-commits/
├── .github/workflows/ci.yml   # Lint, pruebas y build
├── app/main.py                # API y motores
├── db/init.sql                # Esquema y rol app_ia
├── docs/                      # Informe y manual técnico
├── tests/                     # Pytest, k6 y caracterización
├── Dockerfile                 # Build multi-etapa
├── docker-compose.yml         # db-ia + aplicación
├── setup.sh                   # Preparación del entorno
└── diagnostico.sh             # Verificación del sistema
```