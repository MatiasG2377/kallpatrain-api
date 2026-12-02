from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuración de la aplicación cargada desde variables de entorno."""

    app_name: str = "kallpaTrain API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True

    database_url: str = (
        "postgresql+psycopg://kallpatrain:kallpatrain_dev_password@localhost:5432/kallpatrain"
    )
    cors_origins: list[str] = ["*"]

    jwt_secret_key: str = "dev-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    media_root: str = "media"
    gemini_api_key: str | None = None
    ai_enable_fallback: bool = True
    readiness_ai_explanation: bool = True

    @property
    def media_root_path(self) -> Path:
        raw = Path(self.media_root)
        return raw if raw.is_absolute() else BACKEND_DIR / raw

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Retorna la instancia cacheada de configuración."""
    return Settings()
