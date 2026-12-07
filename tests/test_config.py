"""Тесты разрешения конфигурации БД (config.py)."""

from pathlib import Path

from gnss_clock import config


def test_db_uri_sqlite_relative(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("GNSS_DB_TYPE", "sqlite")
    monkeypatch.setenv("GNSS_DB_PATH", "test_data/db.sqlite3")
    db_type, uri = config._resolve_db_uri()
    assert db_type == "sqlite"
    assert uri.startswith("sqlite:///")
    assert Path(uri.removeprefix("sqlite:///")).is_absolute()


def test_db_uri_supabase_sslmode(monkeypatch):
    monkeypatch.delenv("GNSS_DB_TYPE", raising=False)
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgres://postgres.abc:secret@aws-0-eu-west-3.pooler.supabase.com:5432/postgres",
    )
    db_type, uri = config._resolve_db_uri()
    assert db_type == "postgresql"
    assert uri.startswith("postgresql://")
    assert "sslmode=require" in uri
