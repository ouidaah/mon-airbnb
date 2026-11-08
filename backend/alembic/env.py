from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.models import Base

target_metadata = Base.metadata


def inclure(objet, nom, type_, reflechi, compare_a) -> bool:
    """Comparaison modèles ↔ base (alembic check) : les index et contraintes d'unicité créés par les migrations
    ne sont pas tous recopiés dans les modèles ; ceux qui n'existent qu'en base sont ignorés. Le sens inverse
    (déclaré dans un modèle, absent des migrations) reste détecté, comme toute différence de table ou de colonne."""
    return not (reflechi and compare_a is None and type_ in ("index", "unique_constraint"))


def run_migrations_offline() -> None:
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_object=inclure)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
