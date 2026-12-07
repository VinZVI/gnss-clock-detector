"""Тесты метрологической аналитики СЧВ (analytics.py): ADEV, HDEV, дрейф, HLT."""

from datetime import date, datetime, timedelta

import numpy as np

from gnss_clock.analytics import compute_daily_features


def test_daily_features_physical_scale_adev_hdev():
    """
    Проверяем физический порядок величин ADEV и HDEV (перевод нс → сек):
    для белого фазового шума sigma = 0.2 нс с шагом 300 с на суточном интервале
    ADEV(1800) и HDEV(1800) должны быть порядка 1e-14 .. 1e-12 (НЕ 1e-4!).
    """
    rng = np.random.default_rng(42)
    base = datetime(2026, 12, 1, 0, 0, 0)
    # Линейный дрейф 0.01 нс/с + небольшой шум 0.2 нс
    records = [
        {
            "epoch": base + timedelta(minutes=5 * i),
            "clock_bias": 1000.0 + 0.01 * (300 * i) + float(rng.normal(0.0, 0.2)),
        }
        for i in range(288)
    ]

    feat = compute_daily_features(records, day=date(2026, 12, 1))
    assert feat is not None
    assert feat["samples_count"] == 288
    assert feat["adev_1800"] is not None
    assert feat["hdev_1800"] is not None
    assert 1e-15 < feat["adev_1800"] < 1e-11
    assert 1e-15 < feat["hdev_1800"] < 1e-11
    assert abs(feat["drift_linear"] - 0.01) < 1e-4
    assert feat["hlt_unhealthy_minutes"] == 0


def test_daily_features_hidden_anomalies_and_hlt():
    """Проверяем подсчёт скрытых аномалий (при HLT=0) и минут нездоровья (.hlt)."""
    base = datetime(2026, 12, 2, 0, 0, 0)
    records = [
        {"epoch": base + timedelta(minutes=5 * i), "clock_bias": 50.0}
        for i in range(60)
    ]
    # 1 выброс во время здорового статуса (индекс 10 → 00:50),
    # 1 выброс во время нездорового статуса (индекс 40 → 03:20)
    records[10]["clock_bias"] = 5000.0
    records[40]["clock_bias"] = 5000.0

    hlt = [
        {
            "start_epoch": datetime(2026, 12, 2, 3, 0, 0),
            "end_epoch": datetime(2026, 12, 2, 4, 0, 0),
            "status_code": 1,
        }
    ]
    feat = compute_daily_features(records, day=date(2026, 12, 2), hlt_intervals=hlt)
    assert feat is not None
    assert feat["mad_anomalies"] == 2
    assert feat["hidden_anomalies"] == 1
    assert feat["hlt_unhealthy_minutes"] == 60
    assert feat["max_jump"] > 4000.0


def test_daily_features_empty():
    assert compute_daily_features([], day=date(2026, 12, 1)) is None
