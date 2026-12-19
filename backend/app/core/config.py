import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

# Locate the root .env file: devmind/.env (3 levels above backend/app/core/config.py)
ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")


def get_database_url() -> str | URL:
    """Build the PostgreSQL connection URL from environment variables."""
    direct_url = os.getenv("DATABASE_URL")
    if direct_url:
        if direct_url.startswith("postgres://"):
            return "postgresql+psycopg://" + direct_url[len("postgres://") :]
        if direct_url.startswith("postgresql://"):
            return "postgresql+psycopg://" + direct_url[len("postgresql://") :]
        return direct_url

    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "devmind"),
        password=os.getenv("POSTGRES_PASSWORD", "devmind_local_dev"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "devmind"),
    )


def get_jwt_secret() -> str:
    """Load the JWT signing secret from environment variables."""
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY is not set. Add it to your root .env file."
        )
    return secret


def get_frontend_origin() -> str:
    """Return the allowed browser origin for CORS without any trailing slash."""
    return os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").rstrip("/")


def get_gemini_api_key() -> str:
    """Load the Gemini API key from environment variables."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to your root .env file."
        )
    return api_key


def get_gemini_chat_model() -> str:
    """Return the Gemini model name used for RAG answers."""
    return os.getenv("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite")


def get_redis_url() -> str:
    """Return the Redis URL used as Celery broker and result backend."""
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


def get_github_token() -> str | None:
    """Return optional GitHub token used to raise PR API rate limits."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    return token or None


def get_async_worker_mode() -> str:
    """Return async ingestion mode: 'celery' (Redis worker) or 'inprocess' (BackgroundTasks)."""
    mode = os.getenv("ASYNC_WORKER_MODE", "celery").strip().lower()
    return mode if mode in {"celery", "inprocess"} else "celery"


def _get_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return value if value >= 1 else default
    except ValueError:
        return default


def get_max_files_per_repo() -> int:
    """Maximum eligible source files indexed per repository."""
    return _get_positive_int_env("INGESTION_MAX_FILES", 400)


def get_max_total_repo_bytes() -> int:
    """Maximum cumulative source bytes indexed per repository."""
    return _get_positive_int_env("INGESTION_MAX_TOTAL_BYTES", 5_000_000)


def get_max_file_size_bytes() -> int:
    """Maximum individual source file size in bytes."""
    return _get_positive_int_env("INGESTION_MAX_FILE_BYTES", 250_000)


def get_trusted_proxy_ips() -> set[str]:
    """Return trusted reverse-proxy IPs allowed to supply X-Forwarded-For headers."""
    raw = os.getenv("TRUSTED_PROXY_IPS", "127.0.0.1,::1").strip()
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}
