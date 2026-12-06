from datetime import time
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

SECRET_KEY_DE_EJEMPLO = "clave-de-desarrollo-no-usar-en-produccion"
# Nombre de la cookie que identifica al empleado (debe coincidir con deps.empleado_actual).
COOKIE_EMPLEADO = "tasty_empleado"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TASTY_", extra="ignore")

    entorno: str = "desarrollo"  # "desarrollo" o "produccion"
    database_url: str = "sqlite:///./data/tasty.db"
    secret_key: str = SECRET_KEY_DE_EJEMPLO
    timezone: str = "America/Argentina/Buenos_Aires"

    # Regla de cierre (RN-01): hora y días de anticipación respecto de la entrega.
    cierre_hora: time = time(17, 0)
    cierre_dias_antes: int = 2

    # Sesión de Tasty y admins de empresa (JWT).
    sesion_horas: int = 12
    # Días que el navegador recuerda al empleado.
    cookie_empleado_dias: int = 365

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"


def validar_configuracion(settings: Settings) -> None:
    """Corta el arranque si la configuración de producción es insegura."""
    if settings.es_produccion and (
        settings.secret_key == SECRET_KEY_DE_EJEMPLO or len(settings.secret_key) < 32
    ):
        raise RuntimeError(
            "En producción TASTY_SECRET_KEY debe ser un valor propio de al menos 32 caracteres"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
