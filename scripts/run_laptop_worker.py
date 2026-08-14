"""
Скрипт автономного ETL-воркера для запуска на ноутбуке.
Выполняет скачивание файлов с FTP ГЛОНАСС-ИАЦ, расчет предиктивной матрицы рисков и отправку Телеграм-алертов.
"""

import os
import sys
import logging
from datetime import datetime

# Корень проекта
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)
sys.path.append(os.path.join(PROJECT_ROOT, "src"))

from gnss_clock.etl import run_etl

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    logger = logging.getLogger("LaptopWorker")
    logger.info("=== Запуск автономного воркера БСЧ ГЛОНАСС на ноутбуке ===")

    try:
        # Прогон ETL за последние 3 дня с вычислением предиктивных рисков
        stats = run_etl(days_back=3, source="ftp")
        logger.info(f"Воркер успешно завершил прогон: Обработано файлов={stats.get('files_processed', 0)}, Новых записей={stats.get('records_new', 0)}")
    except Exception as e:
        logger.error(f"Сбой выполнения воркера на ноутбуке: {e}", exc_info=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
