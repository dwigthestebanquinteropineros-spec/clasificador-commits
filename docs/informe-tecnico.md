# Informe técnico: Clasificador de Mensajes de Commit con IA Local

## 1. Resumen

El proyecto ofrece una API REST que clasifica mensajes de commit de git en categorías como `feat`, `fix`, `docs` o `refactor`. Tiene dos motores intercambiables: un motor de expresiones regulares (`eco`), que no consume memoria adicional, y un motor de inferencia local (`ollama`) que usa modelos cuantizados pequeños. Todo se ejecuta sin servicios en la nube.

## 2. Objetivos

- Clasificar mensajes con latencia baja y bajo consumo de recursos.
- Mantener un camino de respaldo sin IA (`eco`) siempre disponible.
- Persistir resultados con privilegios mínimos en la base de datos.
- Desplegar con contenedores reproducibles y validar cada cambio en CI.

## 3. Arquitectura

| Componente | Tecnología | Función |
|---|---|---|
| API | FastAPI + Uvicorn (Python 3.12) | Validación, enrutamiento de motores, respuesta |
| Motor eco | `re` (expresiones regulares) | Prefijos convencionales y palabras clave |
| Motor ollama | `requests` → Ollama REST | Clasificación con `gemma3:270m`, `qwen2.5:0.5b` o `qwen2.5-coder:1.5b` |
| Base de datos | PostgreSQL 16 Alpine (`db-ia`) | Registro histórico de clasificaciones |
| Orquestación | Docker Compose, red `red-ia` (bridge) | Despliegue local reproducible |
| CI | GitHub Actions | Lint (ruff), pruebas (pytest) con Postgres efímero, build de imagen |

### 3.1 Flujo de una petición

1. Pydantic valida el cuerpo (longitud, motor, modelo permitido).
2. Según `motor`, se ejecuta el clasificador de reglas o la llamada a Ollama.
3. El resultado se inserta en `clasificaciones` con el rol `app_ia`.
4. Si la base de datos no responde, la clasificación se devuelve igualmente con `persistido: false`.

## 4. Seguridad

- **Rol de aplicación con privilegios mínimos.** `app_ia` solo tiene `CONNECT`, `USAGE` (esquema y secuencia) y `SELECT`/`INSERT` sobre la tabla. No puede ejecutar `UPDATE`, `DELETE` ni `DROP`. El `USAGE` sobre la secuencia es necesario para que `INSERT` funcione con `BIGSERIAL`.
- **Sin secretos en el código.** Las contraseñas se leen de variables de entorno. `setup.sh` las genera aleatoriamente.
- **Contenedor no-root.** La aplicación corre como `appuser` (UID 1001) sin shell de login.
- **Validación estricta de entrada.** Longitud máxima de 500 caracteres y lista blanca de modelos.

## 5. Optimización de recursos

- PostgreSQL con `shared_buffers=32MB` y `max_connections=20`, con límite de memoria de 256 MB.
- Imagen de la aplicación en dos etapas: las herramientas de compilación no llegan a la imagen final.
- Motor `eco` como valor por defecto: consume cero RAM adicional.
- Modelos cuantizados de 0.5B–1.5B parámetros para el motor de IA.

## 6. Estrategia de pruebas

- **Funcionales (`pytest` + `httpx`):** casos del motor eco, validación de entrada, respuesta simulada de Ollama, Ollama caído (503), y persistencia real cuando hay base de datos disponible.
- **Carga (`k6`):** escenario de rampa hasta 25 usuarios virtuales contra el motor `eco`, con umbrales de error < 1 % y p95 < 200 ms.
- **Caracterización (Python):** medición secuencial de latencia por modelo de Ollama. Reporta la primera petición (incluye carga del modelo) por separado de la media de las siguientes.

Los resultados numéricos de latencia dependen del hardware. Deben medirse con `caracterizar_modelo.py` en el equipo destino antes de citar cifras.

## 7. Limitaciones conocidas

- El motor eco tiene precisión limitada en mensajes sin prefijo convencional y en español ambiguo.
- La calidad de los motores de IA depende del modelo; los modelos de hasta 1.5B pueden fallar en mensajes poco comunes.
- El pool de conexiones no está implementado: cada petición abre y cierra una conexión. Es adecuado para la carga prevista con `max_connections=20`, pero no escala a mayor concurrencia sin un pool.
- No hay autenticación en la API. Debe colocarse detrás de un proxy o red privada en producción.