"""
Локальный исследовательский скрипт еженедельной проверки здоровья СЧВ ГЛОНАСС.

Подключается к Supabase (или локальной SQLite) через DATABASE_URL из .env,
оценивает отклонение каждого КА от его собственного здорового baseline (HDEV/ADEV/дрейф)
и при указании --export-csv выгружает размеченный датасет для обучения ML-моделей.

Примеры:
    uv run python scripts/check_scv_health.py
    uv run python scripts/check_scv_health.py --days 30 --export-csv scv_dataset.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy import select

from gnss_clock.db import (
    SatelliteDailyFeature,
    SatelliteMeta,
    create_db_engine,
    make_session_factory,
)

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")


def _robust_z(val: float, baseline: list[float]) -> float | None:
    if len(baseline) < 5:
        return None
    arr = np.array(baseline, dtype=np.float64)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    scale = max(mad * 1.4826, med * 0.05, 1e-16)
    return (val - med) / scale


def _future_unhealthy_flag(
    by_date: dict[date, SatelliteDailyFeature],
    current: date,
    horizon_days: int,
) -> int:
    for offset in range(1, horizon_days + 1):
        rec = by_date.get(current + timedelta(days=offset))
        if rec is not None and rec.hlt_unhealthy_minutes > 0:
            return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Диагностика СЧВ ГЛОНАСС и экспорт ML-датасета")
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Окно недавних дней для отчёта в консоль (по умолчанию 7)",
    )
    parser.add_argument(
        "--export-csv",
        type=Path,
        default=None,
        help="Путь для выгрузки полного ML-датасета в CSV",
    )
    args = parser.parse_args()

    engine = create_db_engine()
    try:
        session_factory = make_session_factory(engine)
        with session_factory() as session:
            metas = {
                m.sat_id: m for m in session.execute(select(SatelliteMeta)).scalars().all()
            }
            features = (
                session.execute(
                    select(SatelliteDailyFeature).order_by(
                        SatelliteDailyFeature.sat_id.asc(),
                        SatelliteDailyFeature.date.asc(),
                    )
                )
                .scalars()
                .all()
            )
    finally:
        engine.dispose()

    if not features:
        print("Таблица satellite_daily_features пуста. Сначала выполните: uv run gnss-clock sync")
        return

    by_sat: dict[str, list[SatelliteDailyFeature]] = defaultdict(list)
    for row in features:
        by_sat[row.sat_id].append(row)

    latest_date = max(r.date for r in features)
    recent_cutoff = latest_date - timedelta(days=max(1, args.days) - 1)

    report_rows: list[dict] = []
    for sat_id, rows in sorted(by_sat.items()):
        meta = metas.get(sat_id)
        healthy_hdev = [
            r.hdev_1800
            for r in rows
            if r.hdev_1800 is not None and r.hlt_unhealthy_minutes == 0
        ]
        recent = [r for r in rows if r.date >= recent_cutoff]
        if not recent:
            continue

        rec_hdev = [r.hdev_1800 for r in recent if r.hdev_1800 is not None]
        rec_adev = [r.adev_1800 for r in recent if r.adev_1800 is not None]
        mean_hdev = float(np.median(rec_hdev)) if rec_hdev else None
        mean_adev = float(np.median(rec_adev)) if rec_adev else None
        z_hdev = _robust_z(mean_hdev, healthy_hdev) if mean_hdev is not None else None

        hidden_sum = sum(r.hidden_anomalies for r in recent)
        unhealthy_min = sum(r.hlt_unhealthy_minutes for r in recent)

        status = "OK"
        if unhealthy_min > 0:
            status = "HLT!=0"
        elif (z_hdev is not None and z_hdev >= 3.0) or hidden_sum >= 5:
            status = "WATCH"
        elif mean_hdev is not None and mean_hdev >= 5.0e-13:
            status = "HIGH_HDEV"

        report_rows.append(
            {
                "sat_id": sat_id,
                "sat_num": meta.sat_num if meta and meta.sat_num else "-",
                "sat_type": meta.sat_type if meta and meta.sat_type else "-",
                "days": len(rows),
                "hdev_1800": mean_hdev,
                "adev_1800": mean_adev,
                "z_hdev": z_hdev,
                "hidden": hidden_sum,
                "hlt_min": unhealthy_min,
                "status": status,
            }
        )

    # Сортируем: проблемные сверху, затем по HDEV
    status_order = {"HLT!=0": 0, "WATCH": 1, "HIGH_HDEV": 2, "OK": 3}
    report_rows.sort(
        key=lambda r: (
            status_order.get(r["status"], 9),
            -(r["hdev_1800"] or 0.0),
        )
    )

    print(f"\n=== Диагностика СЧВ ГЛОНАСС (срез до {latest_date}, окно {args.days} дн.) ===")
    header = (
        f"{'КА':<5} {'№':<5} {'Тип':<10} {'Дней':>5} "
        f"{'HDEV(1800)':>12} {'ADEV(1800)':>12} {'Z-HDEV':>7} "
        f"{'Скрыт.':>6} {'HLT(м)':>7} {'Статус':<9}"
    )
    print(header)
    print("-" * len(header))
    for r in report_rows:
        h_str = f"{r['hdev_1800']:.2e}" if r["hdev_1800"] is not None else "n/a"
        a_str = f"{r['adev_1800']:.2e}" if r["adev_1800"] is not None else "n/a"
        z_str = f"{r['z_hdev']:+.2f}" if r["z_hdev"] is not None else "n/a"
        print(
            f"{r['sat_id']:<5} {r['sat_num']:<5} {r['sat_type']:<10} {r['days']:>5} "
            f"{h_str:>12} {a_str:>12} {z_str:>7} "
            f"{r['hidden']:>6} {r['hlt_min']:>7} {r['status']:<9}"
        )

    if args.export_csv:
        fieldnames = [
            "sat_id",
            "sat_num",
            "sat_type",
            "age_days",
            "date",
            "product_type",
            "samples_count",
            "health_index",
            "adev_300",
            "adev_900",
            "adev_1800",
            "adev_3600",
            "hdev_300",
            "hdev_900",
            "hdev_1800",
            "hdev_3600",
            "drift_linear",
            "drift_quad",
            "noise_rms",
            "max_jump",
            "mad_anomalies",
            "hidden_anomalies",
            "hlt_unhealthy_minutes",
            "target_unhealthy_next_7d",
            "target_unhealthy_next_14d",
        ]
        args.export_csv.parent.mkdir(parents=True, exist_ok=True)
        with args.export_csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for sat_id, rows in sorted(by_sat.items()):
                meta = metas.get(sat_id)
                by_date = {r.date: r for r in rows}
                for r in rows:
                    age_days = (
                        (r.date - meta.launch_date).days
                        if meta and meta.launch_date
                        else ""
                    )
                    out = r.as_dict()
                    out["sat_num"] = meta.sat_num if meta else ""
                    out["sat_type"] = meta.sat_type if meta else ""
                    out["age_days"] = age_days
                    out["target_unhealthy_next_7d"] = _future_unhealthy_flag(by_date, r.date, 7)
                    out["target_unhealthy_next_14d"] = _future_unhealthy_flag(by_date, r.date, 14)
                    writer.writerow(out)
        print(f"\n✓ ML-датасет экспортирован: {args.export_csv} ({len(features)} строк)")


if __name__ == "__main__":
    main()
