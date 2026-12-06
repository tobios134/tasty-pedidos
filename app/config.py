from datetime import time
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TASTY_", extra="ignore")

    database_url: str = "sqlite:///./data/tasty.db"
    secret_key: str = "cambiar-en-produccion"
    timezone: str = "America/Argentina/Buenos_Aires"

    # Regla de cierre (RN-01): hora y días de anticipación respecto de la entrega.
    cierre_hora: time = time(17, 0)
    cierre_dias_antes: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()
