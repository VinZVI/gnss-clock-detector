"""
Метрологическая аналитика бортовых стандартов частоты и времени (СЧВ) ГЛОНАСС (Слой 4).

Вычисляет суточный вектор физических признаков:
  - Overlapping Allan Deviation (ADEV) на tau = 300, 900, 1800, 3600 с
  - Overlapping Hadamard Deviation (HDEV) на tau = 300, 900, 1800, 3600 с
    (инвариантен к линейному дрейфу частоты / нормальному старению СЧВ)
  - Линейный (a1, нс/с) и квадратичный (a2, нс/с²) дрейф фазы
  - RMS остатков шума (нс), максимальный скачок (нс)
  - Число MAD-выбросов, «скрытых» аномалий (при HLT=0) и минут нездоровья (.hlt)

ВАЖНО: clock_bias на входе в наносекундах (нс). Перед передачей в allantools
выполняется равномерная интерполяция и перевод фазы в секунды (* 1e-9).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

import allantools
import numpy as np

from .detector import detect_outliers

FEATURE_TAUS = (300, 900, 1800, 3600)


def _compute_stability(
    times_sec: np.ndarray,
    biases_ns: np.ndarray,
    expected_interval_sec: int = 300,
    taus: tuple[int, ...] = FEATURE_TAUS,
) -> tuple[dict[int, Optional[float]], dict[int, Optional[float]]]:
    """
    Рассчитывает Overlapping ADEV и Overlapping HDEV для заданных интервалов tau (в секундах).
    Входные biases_ns переводятся в секунды (* 1e-9).
    """
    adev_map: dict[int, Optional[float]] = {t: None for t in taus}
    hdev_map: dict[int, Optional[float]] = {t: None for t in taus}

    if len(times_sec) < 10:
        return adev_map, hdev_map

    span = float(times_sec[-1] - times_sec[0])
    if span < expected_interval_sec * 6:
        return adev_map, hdev_map

    t_grid = np.arange(times_sec[0], times_sec[-1] + 1.0, float(expected_interval_sec))
    if len(t_grid) < 10:
        return adev_map, hdev_map

    phase_sec = np.interp(t_grid, times_sec, biases_ns) * 1e-9
    rate = 1.0 / float(expected_interval_sec)
    taus_arr = np.array(taus, dtype=np.float64)

    try:
        t_out, vals, _, _ = allantools.oadev(
            data=phase_sec, rate=rate, data_type="phase", taus=taus_arr
        )
        for tau_val, dev_val in zip(t_out, vals):
            key = int(round(float(tau_val)))
            if key in adev_map and np.isfinite(dev_val):
                adev_map[key] = float(dev_val)
    except Exception:
        pass

    try:
        t_out, vals, _, _ = allantools.ohdev(
            data=phase_sec, rate=rate, data_type="phase", taus=taus_arr
        )
        for tau_val, dev_val in zip(t_out, vals):
            key = int(round(float(tau_val)))
            if key in hdev_map and np.isfinite(dev_val):
                hdev_map[key] = float(dev_val)
    except Exception:
        pass

    return adev_map, hdev_map


def _hlt_unhealthy_minutes(
    day: date,
    hlt_intervals: list[dict[str, Any]],
) -> int:
    """Считает число минут в сутках `day`, когда спутник имел status_code != 0 (с объединением интервалов)."""
    day_start = datetime(day.year, day.month, day.day)
    day_end = day_start + timedelta(days=1)

    spans: list[tuple[datetime, datetime]] = []
    for item in hlt_intervals:
        if item.get("status_code", 0) == 0:
            continue
        s = max(day_start, item["start_epoch"])
        e = min(day_end, item["end_epoch"])
        if e > s:
            spans.append((s, e))

    if not spans:
        return 0

    spans.sort(key=lambda x: x[0])
    merged: list[tuple[datetime, datetime]] = [spans[0]]
    for s, e in spans[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))

    total_sec = sum((e - s).total_seconds() for s, e in merged)
    return int(round(total_sec / 60.0))


def _is_unhealthy_at(epoch: datetime, hlt_intervals: list[dict[str, Any]]) -> bool:
    """Проверяет, отмечен ли спутник как нездоровый (status_code != 0) в момент epoch."""
    for item in hlt_intervals:
        if item.get("status_code", 0) != 0:
            if item["start_epoch"] <= epoch <= item["end_epoch"]:
                return True
    return False


def compute_daily_features(
    records: list[dict[str, Any]],
    day: date,
    hlt_intervals: Optional[list[dict[str, Any]]] = None,
    expected_interval_sec: int = 300,
    mad_threshold: float = 3.0,
    mad_window: int = 15,
) -> Optional[dict[str, Any]]:
    """
    Вычисляет суточный вектор физических признаков СЧВ по часовому ряду одного КА.

    records: [{"epoch": datetime, "clock_bias": float (нс)}, ...]
    hlt_intervals: [{"start_epoch": datetime, "end_epoch": datetime, "status_code": int}, ...]
    """
    if not records:
        return None

    # Дедупликация по эпохе и сортировка
    by_epoch = {r["epoch"]: float(r["clock_bias"]) for r in records}
    ordered = [{"epoch": ep, "clock_bias": by_epoch[ep]} for ep in sorted(by_epoch)]

    detection = detect_outliers(ordered, threshold=mad_threshold, window_size=mad_window)
    hlt_list = hlt_intervals or []

    n_total = len(detection)
    outliers = [d for d in detection if d.is_outlier]
    clean = [d for d in detection if not d.is_outlier]

    mad_anomalies = len(outliers)
    hidden_anomalies = sum(1 for d in outliers if not _is_unhealthy_at(d.epoch, hlt_list))
    unhealthy_min = _hlt_unhealthy_minutes(day, hlt_list)

    expected_per_day = max(1, 86400 // expected_interval_sec)
    health_index = round(min(1.0, len(clean) / float(expected_per_day)), 4)

    # Максимальный скачок по полному ряду (нс)
    all_biases = np.array([d.clock_bias for d in detection], dtype=np.float64)
    max_jump = float(np.max(np.abs(np.diff(all_biases)))) if len(all_biases) >= 2 else 0.0

    # Для дрейфа, RMS и стабильности (ADEV/HDEV) используем очищенный ряд
    work = clean if len(clean) >= 3 else detection
    times = np.array([d.epoch.timestamp() for d in work], dtype=np.float64)
    biases = np.array([d.clock_bias for d in work], dtype=np.float64)
    t_rel = times - times[0]

    drift_linear: Optional[float] = None
    drift_quad: Optional[float] = None
    noise_rms: Optional[float] = None

    if len(work) >= 5 and t_rel[-1] > 0:
        # Модель фазы СЧВ: x(t) = a0 + a1*t + 0.5*a2*t^2
        coeffs = np.polyfit(t_rel, biases, deg=2)
        drift_quad = float(2.0 * coeffs[0])
        drift_linear = float(coeffs[1])
        residuals = biases - np.polyval(coeffs, t_rel)
        noise_rms = float(np.sqrt(np.mean(residuals**2)))
    elif len(work) >= 2 and t_rel[-1] > 0:
        coeffs = np.polyfit(t_rel, biases, deg=1)
        drift_linear = float(coeffs[0])
        residuals = biases - np.polyval(coeffs, t_rel)
        noise_rms = float(np.sqrt(np.mean(residuals**2)))

    adev_map, hdev_map = _compute_stability(
        times_sec=times,
        biases_ns=biases,
        expected_interval_sec=expected_interval_sec,
    )

    return {
        "samples_count": n_total,
        "health_index": health_index,
        "adev_300": adev_map[300],
        "adev_900": adev_map[900],
        "adev_1800": adev_map[1800],
        "adev_3600": adev_map[3600],
        "hdev_300": hdev_map[300],
        "hdev_900": hdev_map[900],
        "hdev_1800": hdev_map[1800],
        "hdev_3600": hdev_map[3600],
        "drift_linear": drift_linear,
        "drift_quad": drift_quad,
        "noise_rms": round(noise_rms, 6) if noise_rms is not None else None,
        "max_jump": round(max_jump, 4),
        "mad_anomalies": mad_anomalies,
        "hidden_anomalies": hidden_anomalies,
        "hlt_unhealthy_minutes": unhealthy_min,
    }
