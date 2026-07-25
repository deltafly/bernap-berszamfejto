"""Központi konfiguráció — env-vezérelt, .env fájlból olvas."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres@localhost:5432/payroll_dev"

    # JWT auth
    jwt_secret: str = "CHANGE_ME_IN_PROD_min_32_chars_long_random_string"
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 60 * 8  # 8 óra

    # App metadata
    app_name: str = "Magyar bérszámfejtő API"
    environment: str = "development"  # development | staging | production
    debug: bool = True

    # Adatvezérelt adószabály-motor (tax_rule) globális kapcsoló. False esetén a
    # bérszámfejtés akkor sem futtatja az extra szabályokat, ha a tenantnak van
    # tax_rule sora — vész-kikapcsoló a hardkódolt motor mellé. (Fázis-1.)
    enable_tax_rule_engine: bool = True

    # CORS — Next.js admin + Capacitor mobile
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "capacitor://localhost",
        "ionic://localhost",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
