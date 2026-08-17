#!/usr/bin/env python3
"""
Фоновый демон ETL для периодического сбора данных и пересчета рисков БСЧ.
Подходит для работы внутри Docker-контейнера или как системная служба.
"""
import os
import sys
import time
import logging
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("etl_daemon")

from gnss_clock.etl import run_etl
from gnss_clock import config

def main():
    interval_minutes = int(os.environ.get("ETL_INTERVAL_MINUTES", "120"))
    days_back = int(os.environ.get("GNSS_ETL_DAYS_BACK", "3"))
    source = os.environ.get("GNSS_DATA_SOURCE", "auto")

    logger.info("=" * 60)
    logger.info("🚀 GNSS ETL Daemon запущен")
    logger.info("Интервал запуска: каждые %d минут", interval_minutes)
    logger.info("Источник данных: %s (глубина %d дней)", source, days_back)
    logger.info("=" * 60)

    while True:
        try:
            logger.info("⏰ Начало планового цикла ETL...")
            stats = run_etl(days_back=days_back, source=source)
            logger.info(
                "✅ Цикл завершен: файлов=%d, raw=%d, new=%d, ошибок=%d",
                stats.get("files_processed", 0),
                stats.get("records_raw", 0),
                stats.get("records_new", 0),
                len(stats.get("errors", []))
            )
        except Exception as exc:
            logger.exception("❌ Ошибка в цикле ETL: %s", exc)

        logger.info("💤 Ожидание %d минут до следующего запуска...", interval_minutes)
        time.sleep(interval_minutes * 60)

if __name__ == "__main__":
    main()
