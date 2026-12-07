# gnss-clock-detector 2.0 — Карта для AI-агентов

## Что делает проект
Мониторинг и диагностика бортовых СЧВ ГЛОНАСС (`R*`):
GLONASS-IAC FTP → GitHub Actions (`gnss-clock sync`) → Supabase PostgreSQL (5 таблиц + RLS `SELECT`) → GitHub Pages (`web/`) + локальный ML-анализ (`scripts/check_scv_health.py`).

## Архитектура (обязательно перед изменениями)
→ [Слоистая архитектура и правила зависимостей](docs/ARCHITECTURE.md)

## Карта модулей
→ [Назначение каждого файла](docs/MODULE_MAP.md)

## Источники данных
→ [FTP GLONASS-IAC, форматы .clk / .sp3 / .glo / .hlt](docs/DATA_SOURCES.md)

## Архитектурные решения
→ [Лог ADR — почему так, не иначе](docs/ADR.md)

## ETL pipeline
→ [Поток данных от FTP до суточных признаков СЧВ](docs/ETL_PIPELINE.md)

## REST API (Supabase PostgREST)
→ [Схема чтения данных с GitHub Pages](docs/API_REFERENCE.md)

## Harness Engineering
→ [Как работать с этим репозиторием как агент](docs/HARNESS_SPEC.md)

## Запуск проверок
```bash
uv run pytest tests/ -v
uv run python scripts/check_deps.py
uv run python scripts/structural_tests.py
uv run ruff check src/ tests/ scripts/
```

## Запрещено
- Добавлять зависимости без записи в `docs/ADR.md`
- Нарушать порядок слоёв (`docs/ARCHITECTURE.md`)
- Импортировать Flask (версия 2.0 работает без бэкенд-сервера)
- Коммитить `.env` / `db.sqlite3` / `.token_cache` / реальные ключи в `web/config.js`
