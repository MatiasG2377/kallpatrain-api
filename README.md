# kallpaTrain Backend (FastAPI + PostgreSQL)

API REST de **kallpaTrain** construida con **FastAPI**, **SQLAlchemy 2** y **PostgreSQL**.

## Estructura

```text
backend/
├── app/
│   ├── core/
│   │   └── config.py      # Variables de entorno (pydantic-settings)
│   ├── db/
│   │   └── session.py     # Engine, SessionLocal, Base y healthcheck
│   └── main.py            # Instancia FastAPI y rutas base (/ y /health)
├── tests/
│   └── test_health.py
├── Dockerfile
├── pyproject.toml
├── requirements.txt
└── .env.example
```

## Desarrollo Local

### 1. Configurar variables de entorno

```bash
cp .env.example .env
```

Asegúrate de que `DATABASE_URL` coincida con tu instancia de PostgreSQL (por defecto apunta al contenedor del `docker-compose.yml` en la raíz del workspace):

```env
DATABASE_URL=postgresql+psycopg://kallpatrain:kallpatrain_dev_password@localhost:5432/kallpatrain
```

### 2. Crear entorno virtual e instalar dependencias

**Con Python `venv`:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**O con `uv`:**

```bash
uv venv
uv pip install -r requirements.txt
```

### 3. Ejecutar el servidor de desarrollo

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/health`

### 4. Ejecutar pruebas

```bash
pytest
```

## Migraciones con Alembic (cuando agregues modelos)

```bash
alembic init alembic
# Configura sqlalchemy.url en alembic.ini o env.py leyendo app.core.config.get_settings().database_url
alembic revision --autogenerate -m "initial tables"
alembic upgrade head
```

## Despliegue

### Con Docker

```bash
docker build -t kallpatrain-backend .
docker run -d \
  -p 8000:8000 \
  -e ENVIRONMENT=production \
  -e DEBUG=false \
  -e DATABASE_URL="postgresql+psycopg://user:password@host:5432/kallpatrain?sslmode=require" \
  kallpatrain-backend
```

Para producción se recomienda:
1. Usar un servicio de PostgreSQL gestionado o contenedor aislado en red privada.
2. Configurar `DEBUG=false` y restringir `CORS_ORIGINS`.
3. Ejecutar detrás de HTTPS (reverse proxy o plataforma PaaS como Railway, Render, Fly.io o Cloud Run).
