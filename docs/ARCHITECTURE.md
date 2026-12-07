# Архитектура gnss-clock-detector 2.0

## Слоистая модель зависимостей

```text
[1] config.py         — os.environ + Path (нет импортов из проекта)
[2] db.py             — SQLAlchemy 2.0 ORM (5 таблиц, без Flask; зависит от [1])
[3] utils.py          — decompress() для .Z/.gz (зависит от [1])
[3] gps_time.py       — чистые функции времени FTP и GPS-недели (зависит от [1])
[3] parsers.py        — SP3-c и RINEX CLK парсеры (фильтр R*; зависит от [1])
[3] status_parsers.py — парсеры .glo и .hlt ГЛОНАСС-ИАЦ (зависит от [1])
[4] detector.py       — скользящий MAD-детектор (зависит от [1-3])
[4] analytics.py      — метрология СЧВ: ADEV, HDEV (в сек), дрейф, скачки (зависит от [1-4])
[5] ftp_client.py     — FTP-транспорт GLONASS-IAC (зависит от [1-4])
[6] etl.py            — оркестрация ETL + расчёт daily features + purge (зависит от [1-5])
[6] cli.py            — единая CLI точка входа gnss-clock (зависит от [1-6])
```

## Правила (механически проверяются в CI)

1. Модуль слоя `N` может импортировать только из слоёв `≤ N`.
2. `import flask` запрещён во всём проекте (версия 2.0 — Zero-Server).
3. Сетевой FTP-транспорт (`ftplib`) — только в `ftp_client.py`.
4. Прямые SQL/ORM запросы — только в `db.py`, `etl.py` и исследовательских скриптах `scripts/`.
5. Расчёты стабильности (`allantools`, `numpy`) — только в `detector.py` и `analytics.py`.

## Поток данных (Zero-Server, 0 ₽)

```text
GLONASS-IAC FTP (ftp.glonass-iac.ru)
       │  .glo, .hlt, .clk/.sp3 (только R*)
       ▼
GitHub Actions (cron каждые 6ч: `gnss-clock sync`)
       │  parsers → detector → analytics (ADEV/HDEV в сек)
       ▼
Supabase PostgreSQL (5 таблиц + RLS SELECT only)
  ├──► GitHub Pages (`web/`) — прямое чтение через PostgREST + JS MAD
  └──► Локальный ПК (`scripts/check_scv_health.py`) — еженедельный ML-анализ СЧВ
```

## Проверка зависимостей

```bash
uv run python scripts/check_deps.py
```
