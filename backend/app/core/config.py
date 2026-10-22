"""Réglages lus dans les variables d'environnement. Aucun secret n'a de valeur par défaut."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://monairbnb:monairbnb@localhost:5432/monairbnb"
    secret_key: str = ""
    documents_dir: str = "./data/documents"

    # Sessions (docs/01 M1) : expiration après inactivité, et durée maximale
    session_idle_minutes: int = 30
    session_max_days: int = 7
    # Blocage progressif après 5 échecs consécutifs pour un même identifiant ; plafond par adresse IP
    login_max_failures: int = 5
    login_ip_max_failures: int = 20
    upload_max_bytes: int = 15 * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_name(self) -> str:
        # Le préfixe __Host- impose Secure, Path=/ et l'absence de Domain : il n'est utilisable qu'en HTTPS
        return "__Host-monairbnb" if self.is_production else "monairbnb_session"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY absente ou trop courte (32 caractères minimum en production)")
    return settings
