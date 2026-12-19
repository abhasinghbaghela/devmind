import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

# Ensure backend/ is importable when Alembic runs
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import Base, build_database_url
from app.models.code_call_edge import CodeCallEdge  # noqa: F401
from app.models.code_chunk import CodeChunk  # noqa: F401
from app.models.code_file import CodeFile  # noqa: F401
from app.models.code_symbol import CodeSymbol  # noqa: F401
from app.models.conversation import Conversation  # noqa: F401
from app.models.file_dependency import FileDependency  # noqa: F401
from app.models.ingestion_job import IngestionJob  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.models.repository import Repository  # noqa: F401
from app.models.user import User  # noqa: F401

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Tell Alembic to inspect our SQLAlchemy models for autogenerate
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    db_url = build_database_url()
    url_str = (
        db_url
        if isinstance(db_url, str)
        else db_url.render_as_string(hide_password=False)
    )
    context.configure(
        url=url_str,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = create_engine(
        build_database_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
