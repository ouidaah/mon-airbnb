"""Réglages lus dans les variables d'environnement. Aucun secret n'a de valeur par défaut."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://monairbnb:monairbnb@localhost:5432/monairbnb"
    secret_key: str = ""
    documents_dir: str = "./data/documents"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY absente ou trop courte (32 caractères minimum en production)")
    return settings
