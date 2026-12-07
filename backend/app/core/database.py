import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Locate the root .env file: devmind/.env (3 levels above backend/app/core/database.py)
ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")


def build_database_url() -> str | URL:
    """Build the PostgreSQL connection URL from environment variables."""
    direct_url = os.getenv("DATABASE_URL")
    if direct_url:
        return direct_url

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "devmind"),
        password=os.getenv("POSTGRES_PASSWORD", "devmind_local_dev"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "devmind"),
    )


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
