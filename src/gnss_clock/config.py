"""
Единственное место для всех настроек.

Порядок загрузки:
  1. Значения по умолчанию
  2. Файл .env в корне репозитория (python-dotenv)
  3. Переменные окружения (перекрывают всё)
"""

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

# ---------------------------------------------------------------------------
# База данных (Supabase / PostgreSQL / SQLite)
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get("DATABASE_URL", "")
DB_TYPE = os.environ.get("GNSS_DB_TYPE", "").lower()

if DB_TYPE == "sqlite":
    db_path_str = os.environ.get("GNSS_DB_PATH", "src/instance/db.sqlite3")
    if db_path_str == ":memory:":
        DATABASE_URI = "sqlite:///:memory:"
    else:
        DB_PATH = Path(db_path_str)
        if not DB_PATH.is_absolute():
            DB_PATH = (BASE_DIR / DB_PATH).resolve()
        DATABASE_URI = f"sqlite:///{DB_PATH}"
elif DATABASE_URL:
    # Supabase и Heroku часто отдают URL с postgres:// вместо postgresql://
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    # Автоматически добавляем sslmode=require для Supabase, если не задано
    if ("supabase.com" in DATABASE_URL or "supabase.co" in DATABASE_URL) and "sslmode" not in DATABASE_URL:
        DATABASE_URL += ("&" if "?" in DATABASE_URL else "?") + "sslmode=require"
    DATABASE_URI = DATABASE_URL
    DB_TYPE = "postgresql"
else:
    DB_TYPE = "sqlite"
    db_path_str = os.environ.get("GNSS_DB_PATH", "src/instance/db.sqlite3")
    DB_PATH = Path(db_path_str)
    if not DB_PATH.is_absolute():
        DB_PATH = (BASE_DIR / DB_PATH).resolve()
    DATABASE_URI = f"sqlite:///{DB_PATH}"


# Engine options для лучшей производительности
SQLALCHEMY_ENGINE_OPTIONS = {
    'pool_pre_ping': True,
    'pool_recycle': 3600,
}

# ---------------------------------------------------------------------------
# Telegram Bot & Alerts
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.environ.get("TELEGRAM_CHAT_ID", "")
ALERT_RISK_THRESHOLD = float(os.environ.get("ALERT_RISK_THRESHOLD", "0.65"))

# ---------------------------------------------------------------------------
# Источник данных
# ---------------------------------------------------------------------------
DATA_SOURCE = os.environ.get("GNSS_DATA_SOURCE", "auto").lower()

# ---------------------------------------------------------------------------
# NASA Earthdata
# ---------------------------------------------------------------------------
NASA_USER  = os.environ.get("NASA_EARTHDATA_USER", "")
NASA_PASS  = os.environ.get("NASA_EARTHDATA_PASS", "")

# Bearer token — предпочтительный способ (избегает TLS-редиректов на Windows)
# Задайте вручную: NASA_EARTHDATA_TOKEN=eyJ0eXAi...
# Или оставьте пустым — клиент получит токен автоматически через EDL API
NASA_TOKEN = os.environ.get("NASA_EARTHDATA_TOKEN", "")

# Продукт IGS
NASA_PRODUCT = os.environ.get("NASA_PRODUCT", "igu").lower()

# База URL (обновлён после миграции CDDIS → earthdata.nasa.gov, июнь 2025)
NASA_BASE_URL = os.environ.get(
    "NASA_BASE_URL",
    "https://cddis.nasa.gov/archive/gnss/products"   # старый URL (всё ещё работает через редирект)
)
NASA_TIMEOUT  = int(os.environ.get("NASA_TIMEOUT", "120"))  # Increased for cloud deployments

# ---------------------------------------------------------------------------
# FTP GLONASS-IAC
# ---------------------------------------------------------------------------
FTP_HOST    = os.environ.get("GNSS_FTP_HOST",    "ftp.glonass-iac.ru")
FTP_PORT    = int(os.environ.get("GNSS_FTP_PORT", "21"))
FTP_USER    = os.environ.get("GNSS_FTP_USER",    "anonymous")
FTP_PASSWD  = os.environ.get("GNSS_FTP_PASSWD",  "anonymous")
FTP_TIMEOUT = int(os.environ.get("GNSS_FTP_TIMEOUT", "30"))
FTP_BASE    = os.environ.get("GNSS_FTP_BASE", "/MCC/PRODUCTS")
FTP_SUBDIR  = os.environ.get("GNSS_FTP_SUBDIR", "ultra")
PRODUCT_PREFIX = os.environ.get("GNSS_PRODUCT_PREFIX", "Stark")

FILE_PRIORITY = [
    ("{prefix}_{wwwwd}{hh}",    ".clk",  None ),
    ("{prefix}_{wwwwd}{hh}",    ".clk",  ".Z" ),
    ("{prefix}_{wwwwd}{hh}",    ".sp3",  None ),
    ("{prefix}_{wwwwd}{hh}",    ".sp3",  ".Z" ),
    ("{prefix}_1D_{wwwwd}{hh}", ".sp3",  None ),
    ("{prefix}_1D_{wwwwd}{hh}", ".sp3",  ".Z" ),
]

# ---------------------------------------------------------------------------
# ETL
# ---------------------------------------------------------------------------
ETL_DAYS_BACK   = int(os.environ.get("GNSS_ETL_DAYS_BACK",    "3"))
ETL_RETAIN_DAYS = int(os.environ.get("GNSS_ETL_RETAIN_DAYS", "14"))
MAD_THRESHOLD   = float(os.environ.get("GNSS_MAD_THRESHOLD",  "3.0"))

# ---------------------------------------------------------------------------
# Flask
# ---------------------------------------------------------------------------
FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
FLASK_HOST  = os.environ.get("FLASK_HOST",  "127.0.0.1")
FLASK_PORT  = int(os.environ.get("FLASK_PORT", "5000"))
SECRET_KEY  = os.environ.get("SECRET_KEY",  "change-me-in-production")

