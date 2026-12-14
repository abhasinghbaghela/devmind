from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_database_url

# Keep build_database_url name for Alembic env.py compatibility
build_database_url = get_database_url

engine = create_engine(
    build_database_url(),
    pool_pre_ping=True,  # Verifies a pooled connection is alive before using it
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


class Base(DeclarativeBase):
    """Base class that all SQLAlchemy database models will inherit from."""
    pass


def check_database_connection() -> bool:
    """Run a minimal query (SELECT 1) to verify PostgreSQL is reachable."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
