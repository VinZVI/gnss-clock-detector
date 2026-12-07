# GNSS Clock Anomaly Detector 2.0

Автономный мониторинг и метрологическая диагностика бортовых стандартов частоты и времени (СЧВ) орбитальной группировки **ГЛОНАСС (`R*`)**.

**Архитектура (Zero-Server, 0 ₽, 24/7):**
`ftp.glonass-iac.ru` → **GitHub Actions** (`cron` каждые 6ч) → **Supabase PostgreSQL** (5 таблиц + RLS `SELECT`) → **GitHub Pages** (`web/`) + локальный ML-анализ СЧВ.

---

## Что внутри версии 2.0

- **Один источник:** анонимный FTP ГЛОНАСС-ИАЦ (`final` → `rapid` → `ultra` `.clk`/`.sp3`, паспорта `.glo`, официальная история здоровья `.hlt`).
- **Корректная метрология СЧВ (`analytics.py`):**
  - Overlapping **ADEV** и **HDEV (Hadamard Deviation)** на $\tau = 300, 900, 1800, 3600\text{ с}$ (фаза в секундах `* 1e-9` после равномерной интерполяции).
  - Линейный ($a_1$) и квадратичный ($a_2$) дрейф частоты, RMS шума, максимальный скачок.
  - Число MAD-выбросов, «скрытых аномалий» (выброс при `HLT = 0`) и минут нездоровья за сутки.
- **Вечный научный датасет в Supabase:** сырые 5-минутные точки `sat_clock` хранятся скользящим окном (60 дней), а `satellite_meta`, `satellite_status_history` (`.hlt`) и `satellite_daily_features` накапливаются бессрочно для обучения ML-моделей.
- **Минимальный стек (6 зависимостей):** `sqlalchemy`, `psycopg2-binary`, `numpy`, `allantools`, `python-dotenv`, `unlzw3` (без Flask, Gunicorn, Docker, `pandas`, NASA и Telegram).

---

## Быстрый старт (локально)

```powershell
# 1. Установить зависимости
uv sync --extra dev

# 2. Скопировать конфиг (для Supabase или локального SQLite)
cp .env.example .env

# 3. Загрузить данные ГЛОНАСС за 3 дня и рассчитать признаки СЧВ
uv run gnss-clock sync --days 3

# 4. Прогнать диагностику СЧВ и выгрузить CSV-датасет для ML
uv run python scripts/check_scv_health.py --days 14 --export-csv scv_dataset.csv

# 5. Локальный предпросмотр дашборда (web/)
uv run gnss-clock serve-web
```

Настройка автономного продакшна (Supabase + GitHub Actions + GitHub Pages) описана в [SUPABASE_SETUP.md](SUPABASE_SETUP.md).

---

## Команды CLI (`gnss-clock`)

| Команда | Назначение |
|---|---|
| `uv run gnss-clock init-db` | Создать 5 таблиц в БД |
| `uv run gnss-clock sync --days 3` | Скачать новые файлы с FTP ГЛОНАСС-ИАЦ, обновить признаки и очистить старые сырые точки |
| `uv run gnss-clock compute-features --days 30` | Пересчитать суточные признаки СЧВ (`satellite_daily_features`) |
| `uv run gnss-clock serve-web --port 8080` | Поднять локальный предпросмотр `web/` |

---

## Проверки качества (CI)

```powershell
uv run python scripts/structural_tests.py
uv run python scripts/check_deps.py
uv run ruff check src/ tests/ scripts/
uv run pytest tests/ -v
```
