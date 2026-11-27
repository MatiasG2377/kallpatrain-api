# kallpaTrain Backend (FastAPI + PostgreSQL)

API REST de **kallpaTrain** construida con **FastAPI**, **SQLAlchemy 2** y **PostgreSQL**.

## Estructura

```text
backend/
├── app/
│   ├── core/              # Configuración (config.py) y utilidades de seguridad
│   ├── db/
│   │   ├── session.py     # Engine, SessionLocal, Base, get_db y healthcheck
│   │   └── base.py        # Registro central de modelos ORM para Alembic
│   ├── models/            # Modelos SQLAlchemy 2.0 (tablas de base de datos)
│   ├── schemas/           # Esquemas Pydantic (Create, Update, Public/Read)
│   ├── services/          # Lógica de negocio y consultas reutilizables
│   ├── routers/           # Endpoints HTTP organizados con APIRouter
│   ├── dependencies.py    # Dependencias compartidas (ej. SessionDep, auth)
│   └── main.py            # Instancia FastAPI, middlewares e inclusión de routers
├── tests/
│   └── test_health.py
├── Dockerfile
├── pyproject.toml
├── requirements.txt
└── .env.example
```

### Convención de capas (Code First)

- **`models/`**: definen las tablas con SQLAlchemy 2 (`DeclarativeBase`, `Mapped`, `mapped_column`) y se importan en `app/db/base.py` para que Alembic detecte migraciones con `--autogenerate`.
- **`schemas/`**: definen contratos de entrada y salida en Pydantic v2, separados de los modelos de base de datos.
- **`services/`**: encapsulan reglas de negocio, validaciones de dominio y operaciones sobre `Session`.
- **`routers/`**: definen rutas delgadas con `APIRouter`, validan parámetros y delegan el trabajo a `services/`.
- **Identificadores (`id`)**: usar `UUID` (`uuid.UUID` / PostgreSQL `UUID`) como clave primaria en tablas principales o con datos sensibles (ej. `users`, perfiles, sesiones), reservando `int` autoincremental solo para catálogos internos si aplica.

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

### 5. Seeder de desarrollo

Al iniciar en `ENVIRONMENT=development` o ejecutando manualmente:

```powershell
.\.venv\Scripts\python.exe -m app.db.seed
```

Se cargan de forma idempotente los catálogos (`equipment`, `injury_tags`) y 3 cuentas listas para probar en Swagger y Flutter (clave: `Password123!`):
- `admin@kallpatrain.com` (rol `admin`)
- `atleta@kallpatrain.com` (perfil completo + molestias + 6 semanas de evolución)
- `nuevo@kallpatrain.com` (onboarding en paso 1)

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
