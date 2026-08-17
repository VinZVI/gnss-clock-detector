"""
ETL pipeline: FTP → parse → SQLite.

Запуск:
    python -m gnss_clock.etl --days 7
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone

_utcnow = lambda: datetime.now(timezone.utc).replace(tzinfo=None)

from . import config
from .parsers import parse_file
from .ftp_client import iter_new_files as ftp_iter

logger = logging.getLogger(__name__)



def _get_app():
    from flask import current_app, Flask
    if current_app:
        return current_app._get_current_object()
        
    from . import config
    from .models import db
    from sqlalchemy import inspect as sa_inspect

    app = Flask("etl_worker")
    app.config.update(
        SQLALCHEMY_DATABASE_URI=config.DATABASE_URI,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if hasattr(config, "SQLALCHEMY_ENGINE_OPTIONS"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = config.SQLALCHEMY_ENGINE_OPTIONS
        
    db.init_app(app)
    with app.app_context():
        try:
            db.create_all()
            inspector = sa_inspect(db.engine)
            if "sat_clock" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("sat_clock")]
                if "product_type" not in cols:
                    try:
                        db.session.execute(db.text("ALTER TABLE sat_clock ADD COLUMN product_type VARCHAR(10)"))
                        db.session.commit()
                    except Exception:
                        db.session.rollback()
            
            if "etl_log" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("etl_log")]
                if "processed_sats" not in cols:
                    try:
                        db.session.execute(db.text("ALTER TABLE etl_log ADD COLUMN processed_sats TEXT"))
                        db.session.commit()
                    except Exception:
                        db.session.rollback()

            if "satellite_meta" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("satellite_meta")]
                if "sat_num" not in cols:
                    try:
                        db.session.execute(db.text("ALTER TABLE satellite_meta ADD COLUMN sat_num VARCHAR(10)"))
                        db.session.commit()
                    except Exception:
                        db.session.rollback()
        except Exception as exc:
            logger.debug("Schema migration check in etl skipped: %s", exc)
    return app


def _already_loaded_files(app) -> set[str]:
    from .models import EtlLog
    with app.app_context():
        rows = EtlLog.query.filter(
            EtlLog.status == "ok",
            EtlLog.ftp_file.isnot(None),
        ).with_entities(EtlLog.ftp_file).all()
        return {r.ftp_file for r in rows}


def _load_clocks(app, records: list[dict], batch_size: int = 2000) -> int:
    from .models import db, SatClock
    if not records:
        return 0
    with app.app_context():
        bind_dialect = db.engine.dialect.name
        inserted_total = 0
        for i in range(0, len(records), batch_size):
            chunk = records[i:i + batch_size]
            try:
                if bind_dialect == "postgresql":
                    from sqlalchemy.dialects.postgresql import insert as pg_insert
                    stmt = pg_insert(SatClock).values(chunk).on_conflict_do_nothing(
                        index_elements=["sat_id", "epoch", "product_type"]
                    )
                    res = db.session.execute(stmt)
                    db.session.commit()
                    inserted_total += res.rowcount if res.rowcount and res.rowcount >= 0 else len(chunk)
                elif bind_dialect == "sqlite":
                    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
                    stmt = sqlite_insert(SatClock).values(chunk).on_conflict_do_nothing(
                        index_elements=["sat_id", "epoch", "product_type"]
                    )
                    res = db.session.execute(stmt)
                    db.session.commit()
                    inserted_total += res.rowcount if res.rowcount and res.rowcount >= 0 else len(chunk)
                else:
                    db.session.bulk_insert_mappings(SatClock, chunk)
                    db.session.commit()
                    inserted_total += len(chunk)
            except Exception as exc:
                db.session.rollback()
                logger.warning("Batch insert fallback on chunk %d-%d: %s", i, i + len(chunk), exc)
                for record in chunk:
                    try:
                        db.session.add(SatClock(**record))
                        db.session.commit()
                        inserted_total += 1
                    except Exception:
                        db.session.rollback()
        return inserted_total


def _purge_old_data(app) -> None:
    from .models import db, SatClock, EtlLog
    cutoff = _utcnow() - timedelta(days=config.ETL_RETAIN_DAYS)
    with app.app_context():
        n1 = SatClock.query.filter(SatClock.epoch < cutoff).delete()
        old_logs = EtlLog.query.order_by(EtlLog.started_at.desc()).offset(200).all()
        for log in old_logs:
            db.session.delete(log)
        db.session.commit()
        if n1:
            logger.info("Purge: %d raw clock records (>%d days)", n1, config.ETL_RETAIN_DAYS)


def _guess_system(sat_id: str) -> str:
    if sat_id.startswith("G"):
        return "GPS"
    elif sat_id.startswith("R"):
        return "GLONASS"
    elif sat_id.startswith("E"):
        return "Galileo"
    elif sat_id.startswith("C"):
        return "BeiDou"
    elif sat_id.startswith("J"):
        return "QZSS"
    return "Other"


def _ensure_satellite_meta(sat_id: str):
    from .models import db, SatelliteMeta
    meta = db.session.get(SatelliteMeta, sat_id)
    if not meta:
        meta = SatelliteMeta(sat_id=sat_id, system=_guess_system(sat_id))
        db.session.add(meta)
        db.session.flush()
    return meta


def run_etl(days_back: int = config.ETL_DAYS_BACK, source: str = "ftp") -> dict:
    from .models import db, EtlLog, SatelliteMeta
    app = _get_app()
    stats = {
        "started_at": _utcnow().isoformat(), "files_processed": 0,
        "records_raw": 0, "records_new": 0, "errors": [], "source": source,
    }
    loaded_files = _already_loaded_files(app)

    if source == "nasa":
        from .nasa_client import iter_new_files as nasa_iter
        file_iterator = ((fname, text, "ultra") for fname, text in nasa_iter(days_back, loaded_files))
        record_source = "nasa"
    else:
        file_iterator = ftp_iter(days_back, loaded_files)
        record_source = "ftp"

    # Собираем все новые файлы в список для сортировки
    all_new_files = list(file_iterator)
    
    # Сортировка: .glo (0) -> .oe (1) -> .hlt (2) -> остальные (.clk, .sp3) (3)
    def file_priority(item):
        fname = item[0].lower()
        if any(fname.endswith(ext) for ext in [".glo", ".gps", ".bds", ".gal", ".qzs"]): return 0
        if fname.endswith(".oe"): return 1
        if fname.endswith(".hlt"): return 2
        return 3
    
    all_new_files.sort(key=file_priority)

    for fname, text, subdir in all_new_files:
        file_key = f"{subdir}/{fname}"
        
        if any(fname.lower().endswith(ext) for ext in [".glo", ".gps", ".bds", ".gal", ".qzs"]):
            from .status_parsers import parse_glo
            records = parse_glo(text)
            stats["files_processed"] += 1
            unique_sats = sorted(list(set(r["sat_id"] for r in records)))
            processed_sats_str = ",".join(unique_sats)
            
            with app.app_context():
                log = EtlLog(ftp_file=file_key, records_raw=len(records), processed_sats=processed_sats_str)
                db.session.add(log)
                for r in records:
                    meta = db.session.get(SatelliteMeta, r['sat_id'])
                    if not meta:
                        db.session.add(SatelliteMeta(**r))
                    else:
                        # Обновляем паспортные данные
                        for k, v in r.items():
                            setattr(meta, k, v)
                log.status = "ok"
                log.finished_at = _utcnow()
                db.session.commit()
            logger.info(f"Loaded meta passport for {len(records)} satellites")
            continue
            
        elif fname.lower().endswith(".oe"):
            from .status_parsers import parse_oe
            from .models import SatelliteOrbitHistory
            records = parse_oe(text)
            stats["files_processed"] += 1
            
            with app.app_context():
                log = EtlLog(ftp_file=file_key, records_raw=len(records))
                db.session.add(log)
                for r in records:
                    # Гарантируем наличие родительской записи в satellite_meta (для Foreign Key)
                    meta = _ensure_satellite_meta(r['sat_id'])
                    meta.orbit_a = r['a']
                    meta.orbit_e = r['e']
                    meta.orbit_i = r['i']
                    
                    # Сохраняем в историю
                    exists = SatelliteOrbitHistory.query.filter_by(
                        sat_id=r['sat_id'], epoch=r['epoch']
                    ).first()
                    if not exists:
                        db.session.add(SatelliteOrbitHistory(**r))
                        
                log.status = "ok"
                log.finished_at = _utcnow()
                db.session.commit()
            logger.info(f"Updated orbital history from {fname}")
            continue

        elif fname.lower().endswith(".hlt"):
            from .status_parsers import parse_hlt
            from .models import SatelliteStatusHistory
            records = parse_hlt(text)
            stats["files_processed"] += 1
            unique_sats = sorted(list(set(r["sat_id"] for r in records)))
            processed_sats_str = ",".join(unique_sats)

            with app.app_context():
                log = EtlLog(ftp_file=file_key, records_raw=len(records), processed_sats=processed_sats_str)
                db.session.add(log)
                new_hist = 0
                for r in records:
                    # Гарантируем наличие родительской записи в satellite_meta (для Foreign Key)
                    _ensure_satellite_meta(r['sat_id'])

                    exists = SatelliteStatusHistory.query.filter_by(
                        sat_id=r['sat_id'], start_epoch=r['start_epoch'], end_epoch=r['end_epoch']
                    ).first()
                    if not exists:
                        db.session.add(SatelliteStatusHistory(**r))
                        new_hist += 1
                log.records_new = new_hist
                log.status = "ok"
                log.finished_at = _utcnow()
                db.session.commit()
            logger.info(f"Loaded {new_hist} .hlt records")
            continue

        # Standard processing (CLK, SP3)
        records = parse_file(text, fname)
        stats["files_processed"] += 1
        stats["records_raw"] += len(records)

        unique_sats = sorted(list(set(r["sat_id"] for r in records)))
        processed_sats_str = ",".join(unique_sats)

        file_key = f"{subdir}/{fname}"
        product_type = subdir
        for r in records:
            r["source"] = record_source
            r["product_type"] = product_type

        with app.app_context():
            # Также создаем заглушки метаданных для часовых данных, если спутник новый
            for s_id in unique_sats:
                _ensure_satellite_meta(s_id)
            db.session.commit()

            log = EtlLog(ftp_file=file_key, records_raw=len(records), processed_sats=processed_sats_str)
            db.session.add(log)
            db.session.commit()
            try:
                new_count = _load_clocks(app, records)
                log.records_new = new_count
                log.status = "ok"
                stats["records_new"] += new_count
            except Exception as exc:
                log.status = "error"
                log.message = str(exc)
                stats["errors"].append(f"{fname}: {exc}")
                logger.exception("Ошибка загрузки %s", fname)
            finally:
                log.finished_at = _utcnow()
                db.session.commit()

    if stats["files_processed"] == 0:
        logger.warning("Источник '%s': 0 новых файлов", source)

    _purge_old_data(app)
    
    # [ПРЕДИКТОР АНОМАЛИЙ БСЧ] Расчет рисков деградации и отправка алертов
    try:
        _calculate_risk_scores(app)
    except Exception as exc:
        logger.exception("Ошибка расчета предиктивных рисков БСЧ: %s", exc)

    stats["finished_at"] = _utcnow().isoformat()
    logger.info(
        "ETL завершён [%s]: файлов=%d, raw=%d, new=%d, ошибок=%d",
        source, stats["files_processed"], stats["records_raw"],
        stats["records_new"], len(stats["errors"]),
    )
    return stats


def _calculate_risk_scores(app) -> int:
    """Вычисляет предиктивные метрики ADEV, MAD, P(Failure) и сохраняет их в SatelliteRiskScore."""
    import pandas as pd
    import numpy as np
    from .models import db, SatClock, SatelliteMeta, SatelliteRiskScore
    from .features import compute_rolling_mad, compute_rolling_adev, predict_failure_probability, compute_composite_risk
    from .notifications import send_telegram_alert

    logger.info("Запуск расчета предиктивной матрицы рисков БСЧ...")

    with app.app_context():
        # Берем последние данные за 3 дня
        cutoff = _utcnow() - timedelta(days=3)
        records = SatClock.query.filter(SatClock.epoch >= cutoff).order_by(SatClock.epoch.asc()).all()
        if not records:
            return 0

        df = pd.DataFrame([
            {"sat_id": r.sat_id, "epoch": r.epoch, "clock_bias": r.clock_bias}
            for r in records
        ])

        now_epoch = _utcnow()
        new_risk_entries = 0

        for sat_id, group in df.groupby("sat_id"):
            group = group.sort_values("epoch").drop_duplicates(subset=["epoch"])
            if len(group) < 10:
                continue

            series_b = pd.Series(group["clock_bias"].values, index=group["epoch"])
            
            # Вычисляем скользящий MAD и ADEV
            mad_ser = compute_rolling_mad(series_b, window=min(len(series_b) - 1, 288))
            adev_ser = compute_rolling_adev(series_b, window=min(len(series_b) - 1, 288))

            last_mad = float(mad_ser.iloc[-1]) if not mad_ser.empty else 1.0
            last_adev = float(adev_ser.iloc[-1]) if not adev_ser.empty else 2.0e-13

            # Метаданные спутника
            meta = db.session.get(SatelliteMeta, sat_id)
            sat_type = meta.sat_type if meta and meta.sat_type else ("ГЛО-К" if sat_id.startswith("R") else "GPS")
            sat_num = meta.sat_num if meta and meta.sat_num else "Н/Д"
            
            # Расчет возраста
            launch_d = meta.launch_date if meta and meta.launch_date else datetime(2015, 1, 1).date()
            age_days = (now_epoch.date() - launch_d).days

            # Вычисление вероятностей и риска
            prob = predict_failure_probability(last_adev, last_mad, sat_type=sat_type)
            risk_index, risk_level = compute_composite_risk(prob, age_days=age_days, mad_score=last_mad)

            # Проверка существующей записи
            existing = SatelliteRiskScore.query.filter_by(sat_id=sat_id).order_by(SatelliteRiskScore.epoch.desc()).first()
            
            should_alert = False
            if risk_index >= 0.65 and sat_id.startswith("R"):
                if not existing or existing.risk_level != risk_level or not existing.alert_sent:
                    should_alert = True

            alert_sent = False
            if should_alert:
                alert_sent = send_telegram_alert(
                    sat_id=sat_id,
                    sat_num=sat_num,
                    sat_type=sat_type,
                    adev_1800=last_adev,
                    risk_index=risk_index,
                    risk_level=risk_level
                )

            # Запись в БД
            risk_entry = SatelliteRiskScore(
                sat_id=sat_id,
                epoch=now_epoch,
                adev_1800=last_adev,
                mad_score=last_mad,
                drift_rate=0.0,
                anomaly_prob=prob,
                risk_index=risk_index,
                risk_level=risk_level,
                alert_sent=alert_sent
            )
            db.session.add(risk_entry)
            new_risk_entries += 1

        db.session.commit()
        logger.info(f"Рассчитаны риски для {new_risk_entries} спутников.")
        return new_risk_entries



def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    p = argparse.ArgumentParser(description="GNSS Clock ETL")
    p.add_argument("--days", type=int, default=config.ETL_DAYS_BACK)
    p.add_argument("--source", choices=["ftp", "nasa"], default="ftp")
    args = p.parse_args()
    stats = run_etl(days_back=args.days, source=args.source)
    if stats["errors"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
