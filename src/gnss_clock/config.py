"""
Единственное место для всех настроек приложения (Слой 1).

Порядок загрузки:
  1. Значения по умолчанию
  2. Файл .env в корне репозитория (python-dotenv)
  3. Переменные окружения (перекрывают всё)
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    _env = Path(__file__).resolve().parent.parent.parent / ".env"
    if _env.exists():
        load_dotenv(_env)
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Пути
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent.parent


def _resolve_db_uri() -> tuple[str, str]:
    """Определяет (db_type, database_uri) из переменных окружения."""
    raw_url = os.environ.get("DATABASE_URL", "").strip()
    forced_type = os.environ.get("GNSS_DB_TYPE", "").strip().lower()

    if forced_type == "sqlite" or not raw_url:
        db_path_str = os.environ.get("GNSS_DB_PATH", "db.sqlite3").strip()
        if db_path_str == ":memory:":
            return "sqlite", "sqlite:///:memory:"
        db_path = Path(db_path_str)
        if not db_path.is_absolute():
            db_path = (BASE_DIR / db_path).resolve()
        return "sqlite", f"sqlite:///{db_path}"

    uri = raw_url
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql://", 1)
    if ("supabase.com" in uri or "supabase.co" in uri) and "sslmode=" not in uri:
        uri += ("&" if "?" in uri else "?") + "sslmode=require"
    return "postgresql", uri


DB_TYPE, DATABASE_URI = _resolve_db_uri()

SQLALCHEMY_ENGINE_OPTIONS = {
    "pool_pre_ping": True,
    "pool_recycle": 3600,
}

# ---------------------------------------------------------------------------
# Supabase REST API (для локальной генерации web/config.js)
# ---------------------------------------------------------------------------
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "").strip()

# ---------------------------------------------------------------------------
# FTP GLONASS-IAC
# ---------------------------------------------------------------------------
FTP_HOST = os.environ.get("GNSS_FTP_HOST", "ftp.glonass-iac.ru")
FTP_PORT = int(os.environ.get("GNSS_FTP_PORT", "21"))
FTP_USER = os.environ.get("GNSS_FTP_USER", "anonymous")
FTP_PASSWD = os.environ.get("GNSS_FTP_PASSWD", "anonymous")
FTP_TIMEOUT = int(os.environ.get("GNSS_FTP_TIMEOUT", "30"))
FTP_BASE = os.environ.get("GNSS_FTP_BASE", "/MCC/PRODUCTS")
PRODUCT_PREFIX = os.environ.get("GNSS_PRODUCT_PREFIX", "Stark")

FILE_PRIORITY = [
    ("{prefix}_{wwwwd}{hh}", ".clk", None),
    ("{prefix}_{wwwwd}{hh}", ".clk", ".Z"),
    ("{prefix}_{wwwwd}{hh}", ".sp3", None),
    ("{prefix}_{wwwwd}{hh}", ".sp3", ".Z"),
    ("{prefix}_1D_{wwwwd}{hh}", ".sp3", None),
    ("{prefix}_1D_{wwwwd}{hh}", ".sp3", ".Z"),
]

# ---------------------------------------------------------------------------
# ETL и аналитика
# ---------------------------------------------------------------------------
ONLY_GLONASS = os.environ.get("GNSS_ONLY_GLONASS", "1").strip() not in ("0", "false", "False")
ETL_DAYS_BACK = int(os.environ.get("GNSS_ETL_DAYS_BACK", "3"))
ETL_RETAIN_DAYS = int(os.environ.get("GNSS_ETL_RETAIN_DAYS", "60"))
MAD_THRESHOLD = float(os.environ.get("GNSS_MAD_THRESHOLD", "3.0"))
MAD_WINDOW_SIZE = int(os.environ.get("GNSS_MAD_WINDOW_SIZE", "15"))
