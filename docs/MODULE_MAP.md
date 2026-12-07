# Карта модулей (v2.0)

| Модуль | Слой | Назначение | Входы | Выходы |
|--------|------|-----------|-------|--------|
| `config.py` | 1 | Все настройки (env vars / `.env`) | `os.environ`, `.env` | константы Python |
| `db.py` | 2 | Чистый SQLAlchemy 2.0 ORM (5 таблиц) | `DATABASE_URI` | Engine, Session, ORM-модели |
| `utils.py` | 3 | Декомпрессия `.gz` / `.Z` | `bytes`, `filename` | `str` (UTF-8) |
| `gps_time.py` | 3 | Конвертации времени FTP и GPS-недели | `datetime` | `YYDDD`, `YYMMDDHR`, `(week, dow)` |
| `parsers.py` | 3 | Парсинг SP3-c и RINEX CLK (фильтр `R*`) | `str` | `list[dict]` (`clock_bias` в нс) |
| `status_parsers.py` | 3 | Парсинг `.glo` и `.hlt` ГЛОНАСС | `str` | паспорта и интервалы статусов |
| `detector.py` | 4 | Скользящий MAD-детектор аномалий | `list[dict]` | `list[DetectionResult]` |
| `analytics.py` | 4 | Суточные признаки СЧВ (ADEV, HDEV, дрейф, скачки) | ряд + `.hlt` | `dict` для `satellite_daily_features` |
| `ftp_client.py` | 5 | Анонимный FTP-клиент GLONASS-IAC | `days_back`, `already_loaded` | `Iterator[(fname, text, subdir)]` |
| `etl.py` | 6 | ETL-пайплайн + расчёт признаков + purge | `days_back` | `dict` (статистика) |
| `cli.py` | 6 | Единый CLI `gnss-clock` | аргументы CLI | exit code |

## Фронтенд и инфраструктура

| Путь | Назначение |
|------|-----------|
| `web/index.html`, `web/satellite.html` | Статический дашборд для GitHub Pages |
| `web/supabase.js`, `web/config.js` | PostgREST-клиент (RLS `SELECT`) + клиентский MAD на JS |
| `sql/supabase_rls.sql` | Схема таблиц, индексы и политики Row Level Security для Supabase |
| `scripts/check_scv_health.py` | Еженедельная диагностика СЧВ и экспорт размеченного ML-датасета в CSV |
| `.github/workflows/etl_sync.yml` | Автономный ETL по `cron` каждые 6 часов |
| `.github/workflows/deploy_pages.yml` | Деплой `web/` на GitHub Pages с генерацией `web/config.js` |
