import pytest

from app.core.config import get_database_url, get_frontend_origin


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
