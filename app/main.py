from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.db.seed import ensure_default_catalogs, seed_dev_data
from app.db.session import SessionLocal, check_db_connection
from app.routers import admin, auth, catalogs, coach, onboarding, plans, readiness, users

logger = logging.getLogger(__name__)
settings = get_settings()

_FIELD_LABELS: dict[str, str] = {
    "email": "correo electrónico",
    "password": "contraseña",
    "full_name": "nombre completo",
    "name": "nombre",
    "slug": "identificador",
    "key": "clave",
    "video_url": "enlace del video",
    "registration_url": "enlace de inscripción",
    "birth_date": "fecha de nacimiento",
    "height_cm": "estatura",
    "weight_kg": "peso",
    "race_date": "fecha de la carrera",
    "event_date": "fecha de la carrera",
    "event_name": "nombre del evento",
    "altitude_meters": "altitud",
    "temperature": "temperatura",
    "max_tokens": "límite de tokens",
    "system_prompt": "instrucciones del sistema",
    "prompt_template": "plantilla del prompt",
}


def _friendly_validation_message(err: dict[str, Any]) -> str:
    loc = [str(part) for part in err.get("loc", ()) if part not in ("body", "query", "path")]
    raw_field = loc[-1] if loc else ""
    field = _FIELD_LABELS.get(raw_field, raw_field.replace("_", " "))
    err_type = str(err.get("type", ""))
    ctx = err.get("ctx") or {}
    msg = str(err.get("msg", ""))

    if err_type == "missing":
        return f"Completa el campo {field}." if field else "Completa todos los campos obligatorios."
    if err_type == "string_too_short":
        min_len = ctx.get("min_length")
        if raw_field == "password" and min_len:
            return f"La contraseña debe tener al menos {min_len} caracteres."
        return (
            f"El campo {field} debe tener al menos {min_len} caracteres."
            if field and min_len
            else "Uno de los textos ingresados es demasiado corto."
        )
    if err_type == "string_too_long":
        max_len = ctx.get("max_length")
        return (
            f"El campo {field} no puede superar los {max_len} caracteres."
            if field and max_len
            else "Uno de los textos ingresados es demasiado largo."
        )
    if "email" in err_type or (raw_field == "email" and "value_error" in err_type):
        return "Ingresa un correo electrónico válido."
    if err_type in ("greater_than_equal", "greater_than", "less_than_equal", "less_than"):
        return f"El valor de {field} está fuera del rango permitido." if field else "Hay un número fuera del rango permitido."
    if err_type in ("int_parsing", "float_parsing", "decimal_parsing"):
        return f"Ingresa un número válido en {field}." if field else "Ingresa un valor numérico válido."
    if err_type in ("date_parsing", "date_from_datetime_parsing"):
        return f"Ingresa una fecha válida en {field}." if field else "Ingresa una fecha válida."
    if err_type == "url_parsing":
        return f"Ingresa un enlace válido en {field}." if field else "Ingresa un enlace web válido."
    if err_type == "enum":
        return f"Selecciona una opción válida para {field}." if field else "Selecciona una opción válida."
    if msg.startswith("Value error, "):
        return msg.removeprefix("Value error, ")
    return f"Revisa el dato ingresado en {field}." if field else "Revisa los datos ingresados e inténtalo nuevamente."


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Inicializa catálogos base (y datos demo en desarrollo) de forma idempotente."""
    db = SessionLocal()
    try:
        if settings.environment == "development":
            seed_dev_data(db)
        else:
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


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    formatted = [
        {
            "loc": err.get("loc", ()),
            "msg": _friendly_validation_message(err),
            "type": err.get("type", "validation_error"),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": formatted},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error in API request", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "Ocurrió un problema inesperado en el servidor. Inténtalo nuevamente en unos momentos."
        },
    )


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalogs.router)
app.include_router(onboarding.router)
app.include_router(plans.router)
app.include_router(readiness.router)
app.include_router(coach.router)
app.include_router(admin.router)

(settings.media_root_path / "exercises").mkdir(parents=True, exist_ok=True)
app.mount(
    "/media",
    StaticFiles(directory=str(settings.media_root_path)),
    name="media",
)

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
