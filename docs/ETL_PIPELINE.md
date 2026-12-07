# ETL Пайплайн (v2.0)

Автономный пайплайн: **GLONASS-IAC FTP → Парсинг (`R*`) → Supabase PostgreSQL → Суточные признаки СЧВ (`satellite_daily_features`) → Очистка старых сырых точек**.

## Этапы выполнения (`gnss-clock sync`)
1. **Дедупликация:** чтение успешно загруженных `ftp_file` из `etl_log`.
2. **Транспорт (`ftp_client.py`):** обход `/MCC/STATUS/<YYYY>/` (`Const_*.glo`, `Stark_*.hlt`) и `/MCC/PRODUCTS/<YYDDD>/<final|rapid|ultra>/`.
3. **Приоритет обработки:** сначала `.glo` (паспорта), затем `.hlt` (история статусов), затем `.clk`/`.sp3` (часы).
4. **Батчевая загрузка:** вставка `sat_clock` чанками по 2000 записей через `ON CONFLICT DO NOTHING` (`(sat_id, epoch, product_type)`).
5. **Расчёт метрологических признаков (`analytics.py`):** для затронутых дат выбирается продукт наивысшего качества (`final` > `rapid` > `ultra`), выполняется перевод `clock_bias` из нс в секунды (`* 1e-9`), равномерная интерполяция и расчёт `ADEV`, `HDEV` (300/900/1800/3600 с), линейного/квадратичного дрейфа ($a_1, a_2$), RMS шума, макс. скачка, MAD-выбросов, скрытых аномалий и минут нездоровья `.hlt`.
6. **Очистка (`_purge_old_data`):** удаляются **только** сырые 5-минутные точки `sat_clock` старше `GNSS_ETL_RETAIN_DAYS` (по умолчанию 60 дней). Вечные таблицы (`satellite_meta`, `satellite_status_history`, `satellite_daily_features`) не удаляются.

## Режимы запуска
- **Автономный (продакшн):** GitHub Actions `.github/workflows/etl_sync.yml` каждые 6 часов (`15 */6 * * *` UTC) — одновременно удерживает Supabase Free Tier от засыпания.
- **Ручной / догрузка архива:**
  ```bash
  uv run gnss-clock sync --days 3
  uv run gnss-clock compute-features --days 30
  ```
