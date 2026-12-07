"""
ETL pipeline (Слой 6): GLONASS-IAC FTP → parse (R*) → Supabase/SQLite → daily features.

Чистый SQLAlchemy 2.0 (без Flask).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Optional

from sqlalchemy import Engine, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from . import config
from .analytics import compute_daily_features
from .db import (
    EtlLog,
    SatClock,
    SatelliteDailyFeature,
    SatelliteMeta,
    SatelliteStatusHistory,
    create_db_engine,
    init_db,
    make_session_factory,
    utcnow,
)
from .ftp_client import iter_new_files
from .parsers import parse_file
from .status_parsers import parse_glo, parse_hlt

logger = logging.getLogger(__name__)

_PRODUCT_PRIORITY = {"final": 3, "rapid": 2, "ultra": 1}


def _already_loaded_files(session: Session) -> set[str]:
    rows = session.execute(
        select(EtlLog.ftp_file).where(EtlLog.status == "ok", EtlLog.ftp_file.is_not(None))
    ).scalars()
    return {r for r in rows if r}


def _ensure_meta(session: Session, sat_id: str) -> SatelliteMeta:
    meta = session.get(SatelliteMeta, sat_id)
    if meta is None:
        meta = SatelliteMeta(sat_id=sat_id, system="GLONASS")
        session.add(meta)
        session.flush()
    return meta


def _insert_clocks(session: Session, records: list[dict[str, Any]], batch_size: int = 2000) -> int:
    if not records:
        return 0
    dialect = session.get_bind().dialect.name
    inserted_total = 0

    for i in range(0, len(records), batch_size):
        chunk = records[i : i + batch_size]
        if dialect == "postgresql":
            stmt = (
                pg_insert(SatClock)
                .values(chunk)
                .on_conflict_do_nothing(index_elements=["sat_id", "epoch", "product_type"])
            )
            res = session.execute(stmt)
            session.commit()
            inserted_total += res.rowcount if res.rowcount and res.rowcount >= 0 else 0
        elif dialect == "sqlite":
            stmt = (
                sqlite_insert(SatClock)
                .values(chunk)
                .on_conflict_do_nothing(index_elements=["sat_id", "epoch", "product_type"])
            )
            res = session.execute(stmt)
            session.commit()
            inserted_total += res.rowcount if res.rowcount and res.rowcount >= 0 else 0
        else:
            for rec in chunk:
                try:
                    session.add(SatClock(**rec))
                    session.commit()
                    inserted_total += 1
                except Exception:
                    session.rollback()

    return inserted_total


def _upsert_daily_feature(
    session: Session,
    sat_id: str,
    day: date,
    product_type: str,
    features: dict[str, Any],
) -> None:
    existing = session.execute(
        select(SatelliteDailyFeature).where(
            SatelliteDailyFeature.sat_id == sat_id,
            SatelliteDailyFeature.date == day,
        )
    ).scalar_one_or_none()

    if existing is None:
        session.add(
            SatelliteDailyFeature(
                sat_id=sat_id,
                date=day,
                product_type=product_type,
                **features,
            )
        )
    else:
        existing.product_type = product_type
        for k, v in features.items():
            setattr(existing, k, v)
        existing.updated_at = utcnow()


def recompute_daily_features(
    session: Session,
    target_dates: Optional[set[date]] = None,
    days_back: Optional[int] = None,
) -> int:
    """
    Пересчитывает суточные метрологические признаки СЧВ (ADEV, HDEV, дрейф, скачки)
    и сохраняет в satellite_daily_features.

    Для каждого (sat_id, day) выбирает лучший доступный product_type (final > rapid > ultra),
    чтобы не смешивать разные типы продуктов в одном ряду.
    """
    stmt = select(SatClock).order_by(SatClock.epoch.asc())
    if target_dates:
        min_dt = datetime.combine(min(target_dates), datetime.min.time())
        max_dt = datetime.combine(max(target_dates) + timedelta(days=1), datetime.min.time())
        stmt = stmt.where(SatClock.epoch >= min_dt, SatClock.epoch < max_dt)
    elif days_back is not None:
        cutoff = utcnow() - timedelta(days=days_back)
        stmt = stmt.where(SatClock.epoch >= cutoff)

    rows = session.execute(stmt).scalars().all()
    if not rows:
        return 0

    # Группируем по (sat_id, day, product_type)
    grouped: dict[tuple[str, date], dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for r in rows:
        d = r.epoch.date()
        if target_dates and d not in target_dates:
            continue
        grouped[(r.sat_id, d)][r.product_type].append(
            {"epoch": r.epoch, "clock_bias": r.clock_bias}
        )

    if not grouped:
        return 0

    # Загружаем релевантные .hlt интервалы одним запросом
    all_dates = [d for _, d in grouped]
    min_day_dt = datetime.combine(min(all_dates), datetime.min.time())
    max_day_dt = datetime.combine(max(all_dates) + timedelta(days=1), datetime.min.time())
    hlt_rows = (
        session.execute(
            select(SatelliteStatusHistory).where(
                SatelliteStatusHistory.end_epoch >= min_day_dt,
                SatelliteStatusHistory.start_epoch <= max_day_dt,
            )
        )
        .scalars()
        .all()
    )
    hlt_by_sat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for h in hlt_rows:
        hlt_by_sat[h.sat_id].append(
            {
                "start_epoch": h.start_epoch,
                "end_epoch": h.end_epoch,
                "status_code": h.status_code,
            }
        )

    updated_count = 0
    for (sat_id, day), by_product in sorted(grouped.items()):
        # Выбираем продукт наивысшего качества (final > rapid > ultra) с >= 10 точками,
        # либо самый полный по числу точек
        ranked = sorted(
            by_product.items(),
            key=lambda kv: (len(kv[1]) >= 10, _PRODUCT_PRIORITY.get(kv[0], 0), len(kv[1])),
            reverse=True,
        )
        best_product, recs = ranked[0]

        feat = compute_daily_features(
            records=recs,
            day=day,
            hlt_intervals=hlt_by_sat.get(sat_id, []),
            mad_threshold=config.MAD_THRESHOLD,
            mad_window=config.MAD_WINDOW_SIZE,
        )
        if feat is None:
            continue

        _ensure_meta(session, sat_id)
        _upsert_daily_feature(session, sat_id, day, best_product, feat)
        updated_count += 1

    session.commit()
    logger.info("Обновлены суточные признаки СЧВ: %d записей (sat × day)", updated_count)
    return updated_count


def _purge_old_data(session: Session) -> None:
    """
    Удаляет только сырые 5-минутные точки sat_clock старше ETL_RETAIN_DAYS.
    Вечные таблицы (satellite_meta, satellite_status_history, satellite_daily_features) не трогает.
    """
    cutoff = utcnow() - timedelta(days=config.ETL_RETAIN_DAYS)
    res = session.execute(delete(SatClock).where(SatClock.epoch < cutoff))
    deleted_clocks = res.rowcount or 0

    # Храним последние 500 записей журнала ETL для дедупликации
    keep_ids = (
        session.execute(select(EtlLog.id).order_by(EtlLog.started_at.desc()).limit(500))
        .scalars()
        .all()
    )
    if keep_ids:
        session.execute(delete(EtlLog).where(EtlLog.id.not_in(keep_ids)))

    session.commit()
    if deleted_clocks:
        logger.info("Purge: удалено %d сырых записей sat_clock (>%d дней)", deleted_clocks, config.ETL_RETAIN_DAYS)


def run_etl(
    days_back: int = config.ETL_DAYS_BACK,
    engine: Optional[Engine] = None,
    compute_features: bool = True,
) -> dict[str, Any]:
    """Основной цикл ETL: FTP ГЛОНАСС-ИАЦ → парсинг R* → БД → daily features → purge."""
    own_engine = engine is None
    db_engine = engine or create_db_engine()
    try:
        try:
            init_db(db_engine)
        except Exception as exc:
            logger.debug("init_db пропущен (таблицы уже существуют или ограниченный pooler): %s", exc)

        session_factory = make_session_factory(db_engine)
        stats: dict[str, Any] = {
            "started_at": utcnow().isoformat(),
            "files_processed": 0,
            "records_raw": 0,
            "records_new": 0,
            "features_updated": 0,
            "errors": [],
        }
        affected_dates: set[date] = set()

        with session_factory() as session:
            loaded_files = _already_loaded_files(session)

        all_new_files = list(iter_new_files(days_back=days_back, already_loaded=loaded_files))

        def _file_priority(item: tuple[str, str, str]) -> int:
            lo = item[0].lower()
            if lo.endswith(".glo"):
                return 0
            if lo.endswith(".hlt"):
                return 1
            return 2

        all_new_files.sort(key=_file_priority)

        for fname, text, subdir in all_new_files:
            file_key = f"{subdir}/{fname}"
            lo = fname.lower()

            with session_factory() as session:
                if lo.endswith(".glo"):
                    records = parse_glo(text, only_glonass=config.ONLY_GLONASS)
                    stats["files_processed"] += 1
                    sats = sorted({r["sat_id"] for r in records})
                    log = EtlLog(
                        ftp_file=file_key,
                        records_raw=len(records),
                        records_new=len(records),
                        processed_sats=",".join(sats),
                    )
                    session.add(log)
                    for r in records:
                        meta = session.get(SatelliteMeta, r["sat_id"])
                        if meta is None:
                            session.add(SatelliteMeta(**r))
                        else:
                            for k, v in r.items():
                                setattr(meta, k, v)
                    log.status = "ok"
                    log.finished_at = utcnow()
                    session.commit()
                    logger.info("Паспорта .glo: обновлено %d КА ГЛОНАСС", len(records))
                    continue

                if lo.endswith(".hlt"):
                    records = parse_hlt(text, only_glonass=config.ONLY_GLONASS)
                    stats["files_processed"] += 1
                    sats = sorted({r["sat_id"] for r in records})
                    log = EtlLog(
                        ftp_file=file_key,
                        records_raw=len(records),
                        processed_sats=",".join(sats),
                    )
                    session.add(log)
                    new_hist = 0
                    for r in records:
                        _ensure_meta(session, r["sat_id"])
                        exists = session.execute(
                            select(SatelliteStatusHistory.id).where(
                                SatelliteStatusHistory.sat_id == r["sat_id"],
                                SatelliteStatusHistory.start_epoch == r["start_epoch"],
                                SatelliteStatusHistory.end_epoch == r["end_epoch"],
                            )
                        ).scalar_one_or_none()
                        if exists is None:
                            session.add(SatelliteStatusHistory(**r))
                            new_hist += 1
                            affected_dates.add(r["start_epoch"].date())
                    log.records_new = new_hist
                    log.status = "ok"
                    log.finished_at = utcnow()
                    session.commit()
                    logger.info("Статусы .hlt: добавлено %d записей", new_hist)
                    continue

                # Файлы часов (.clk, .sp3)
                records = parse_file(text, fname, only_glonass=config.ONLY_GLONASS)
                stats["files_processed"] += 1
                stats["records_raw"] += len(records)

                sats = sorted({r["sat_id"] for r in records})
                for r in records:
                    r["product_type"] = subdir
                    affected_dates.add(r["epoch"].date())

                for s_id in sats:
                    _ensure_meta(session, s_id)
                session.commit()

                log = EtlLog(
                    ftp_file=file_key,
                    records_raw=len(records),
                    processed_sats=",".join(sats),
                )
                session.add(log)
                session.commit()
                try:
                    new_count = _insert_clocks(session, records)
                    log.records_new = new_count
                    log.status = "ok"
                    stats["records_new"] += new_count
                except Exception as exc:
                    session.rollback()
                    log.status = "error"
                    log.message = str(exc)
                    stats["errors"].append(f"{fname}: {exc}")
                    logger.exception("Ошибка загрузки %s", fname)
                finally:
                    log.finished_at = utcnow()
                    session.commit()

        with session_factory() as session:
            if compute_features:
                if affected_dates:
                    stats["features_updated"] = recompute_daily_features(
                        session, target_dates=affected_dates
                    )
                else:
                    stats["features_updated"] = recompute_daily_features(
                        session, days_back=days_back
                    )
            _purge_old_data(session)

        stats["finished_at"] = utcnow().isoformat()
        logger.info(
            "ETL завершён: файлов=%d, raw=%d, new=%d, features=%d, ошибок=%d",
            stats["files_processed"],
            stats["records_raw"],
            stats["records_new"],
            stats["features_updated"],
            len(stats["errors"]),
        )
        return stats
    finally:
        if own_engine:
            db_engine.dispose()
