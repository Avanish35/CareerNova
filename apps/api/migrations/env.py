from alembic import context
from sqlalchemy import create_engine, pool

from app.config import Settings
from app.models import Base
from app import assessment_models, recommendation_models, riasec_models  # noqa: F401
from app import dashboard_models  # noqa: F401
from app.services.rag import models as rag_models  # noqa: F401

url = Settings().database_url


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
