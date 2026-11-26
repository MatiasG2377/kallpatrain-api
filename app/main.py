from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.seed import ensure_default_catalogs
from app.db.session import SessionLocal, check_db_connection
from app.routers import auth, catalogs, onboarding, users

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Inicializa catálogos base de forma idempotente al arrancar la API."""
    db = SessionLocal()
    try:
        ensure_default_catalogs(db)
    except Exception as exc:  # pragma: no cover - degradación segura si Postgres aún no inicia
        logger.warning("Skipping catalog seed on startup: %s", exc)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalogs.router)
app.include_router(onboarding.router)

@app.get("/", tags=["root"])
def read_root() -> dict[str, str]:
    """Endpoint raíz de información básica del servicio."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Verifica el estado de la API y la conexión a PostgreSQL."""
    db_ok = check_db_connection()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
    }
