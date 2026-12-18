import pytest

from app.core.config import (
    get_async_worker_mode,
    get_database_url,
    get_frontend_origin,
)


def test_get_database_url_normalizes_postgres_driver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Converts cloud postgres:// and postgresql:// URLs to use psycopg v3."""
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@host:5432/devmind")
    assert get_database_url() == "postgresql+psycopg://user:pass@host:5432/devmind"

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host:5432/devmind")
    assert get_database_url() == "postgresql+psycopg://user:pass@host:5432/devmind"


def test_get_frontend_origin_strips_trailing_slash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Removes trailing slashes from FRONTEND_ORIGIN so CORS matches browser origins."""
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://devmind.vercel.app/")
    assert get_frontend_origin() == "https://devmind.vercel.app"


def test_get_async_worker_mode_defaults_to_celery_and_allows_inprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Supports 'inprocess' mode for single-container hosting and falls back to 'celery'."""
    monkeypatch.delenv("ASYNC_WORKER_MODE", raising=False)
    assert get_async_worker_mode() == "celery"

    monkeypatch.setenv("ASYNC_WORKER_MODE", "inprocess")
    assert get_async_worker_mode() == "inprocess"

    monkeypatch.setenv("ASYNC_WORKER_MODE", "unknown")
    assert get_async_worker_mode() == "celery"
