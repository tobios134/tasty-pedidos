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

    # Backups (RNF-04). Si están las credenciales de R2 se suben ahí; si no, a backup_dir.
    backup_automatico: bool = False  # en producción se prende desde fly.toml
    backup_cada_horas: int = 24
    backup_alerta_horas: int = 36  # el panel avisa si la última copia es más vieja
    backup_conservar: int = 30
    backup_dir: str = "./data/backups"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""

    @property
    def es_produccion(self) -> bool:
        return self.entorno == "produccion"

    @property
    def usa_r2(self) -> bool:
        return all(
            (self.r2_account_id, self.r2_access_key_id, self.r2_secret_access_key, self.r2_bucket)
        )


def validar_configuracion(settings: Settings) -> None:
    """Corta el arranque si la configuración de producción es insegura."""
    if settings.es_produccion and (
        settings.secret_key == SECRET_KEY_DE_EJEMPLO or len(settings.secret_key) < 32
    ):
        raise RuntimeError(
            "En producción TASTY_SECRET_KEY debe ser un valor propio de al menos 32 caracteres"
        )
    if settings.es_produccion and settings.backup_automatico and not settings.usa_r2:
        # Una copia en el mismo disco que la base no sirve si se pierde el disco.
        raise RuntimeError(
            "En producción los backups automáticos necesitan las variables TASTY_R2_*"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
