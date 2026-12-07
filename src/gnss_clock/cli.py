"""
Единая CLI точка входа `gnss-clock` (Слой 6).

Команды:
  gnss-clock init-db                       — создать таблицы в БД
  gnss-clock sync [--days 3] [--no-features] — скачать FTP ГЛОНАСС-ИАЦ и обновить БД
  gnss-clock compute-features [--days 14]  — пересчитать суточные признаки СЧВ (ADEV/HDEV)
  gnss-clock serve-web [--port 8080]       — локальный предпросмотр статического web/
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import logging
import sys
from pathlib import Path

from . import config
from .db import create_db_engine, init_db, make_session_factory
from .etl import recompute_daily_features, run_etl


def _cmd_init_db(_args: argparse.Namespace) -> int:
    engine = create_db_engine()
    try:
        init_db(engine)
        print(f"✓ Таблицы БД инициализированы ({config.DB_TYPE})")
        return 0
    finally:
        engine.dispose()


def _cmd_sync(args: argparse.Namespace) -> int:
    stats = run_etl(days_back=args.days, compute_features=not args.no_features)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 1 if stats["errors"] else 0


def _cmd_compute_features(args: argparse.Namespace) -> int:
    engine = create_db_engine()
    try:
        init_db(engine)
        session_factory = make_session_factory(engine)
        with session_factory() as session:
            count = recompute_daily_features(session, days_back=args.days)
        print(f"✓ Пересчитано суточных записей СЧВ: {count}")
        return 0
    finally:
        engine.dispose()


def _cmd_serve_web(args: argparse.Namespace) -> int:
    web_dir = Path(config.BASE_DIR) / "web"
    if not web_dir.exists():
        print(f"Ошибка: каталог {web_dir} не найден.", file=sys.stderr)
        return 1

    cfg_js = web_dir / "config.js"
    if config.SUPABASE_URL and config.SUPABASE_ANON_KEY:
        cfg_js.write_text(
            "window.GNSS_CONFIG = "
            + json.dumps(
                {
                    "supabaseUrl": config.SUPABASE_URL,
                    "supabaseAnonKey": config.SUPABASE_ANON_KEY,
                },
                indent=2,
            )
            + ";\n",
            encoding="utf-8",
        )
        print(f"✓ Обновлён {cfg_js} из переменных окружения")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"🌐 Локальный предпросмотр web/: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    parser = argparse.ArgumentParser(
        prog="gnss-clock",
        description="GNSS Clock Anomaly Detector 2.0 (GLONASS-only)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-db", help="Создать таблицы в БД")
    p_init.set_defaults(func=_cmd_init_db)

    p_sync = sub.add_parser("sync", help="Синхронизировать FTP ГЛОНАСС-ИАЦ → БД")
    p_sync.add_argument("--days", type=int, default=config.ETL_DAYS_BACK, help="Глубина в днях")
    p_sync.add_argument(
        "--no-features", action="store_true", help="Не пересчитывать суточные признаки СЧВ"
    )
    p_sync.set_defaults(func=_cmd_sync)

    p_feat = sub.add_parser("compute-features", help="Пересчитать суточные признаки СЧВ")
    p_feat.add_argument(
        "--days",
        type=int,
        default=None,
        help="Пересчитать за последние N дней (по умолчанию — за все дни в sat_clock)",
    )
    p_feat.set_defaults(func=_cmd_compute_features)

    p_web = sub.add_parser("serve-web", help="Локальный HTTP-сервер для папки web/")
    p_web.add_argument("--port", type=int, default=8080, help="Порт (по умолчанию 8080)")
    p_web.set_defaults(func=_cmd_serve_web)

    args = parser.parse_args(argv)
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
