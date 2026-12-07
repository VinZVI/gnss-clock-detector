"""
MAD-детектор выбросов часов спутников со скользящим окном (Слой 4).

Алгоритм:
  1. Сортируем ряд по времени.
  2. Для каждой точки берём окно соседей шириной window_size.
  3. Считаем локальную медиану и локальный MAD внутри окна.
  4. Точка — аномалия, если |bias - median| / MAD > threshold.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import numpy as np


@dataclass
class DetectionResult:
    """Результат MAD-оценки для одной эпохи."""

    epoch: datetime
    clock_bias: float
    delta_clock: Optional[float]
    is_outlier: bool
    score: float
    median: float
    mad: float


def detect_outliers(
    timeseries: list[dict],
    threshold: float = 3.0,
    window_size: int = 15,
) -> list[DetectionResult]:
    """
    timeseries — список dict с ключами 'epoch' (datetime) и 'clock_bias' (float, нс).
    Возвращает список DetectionResult в хронологическом порядке.
    """
    if not timeseries:
        return []

    data = sorted(timeseries, key=lambda x: x["epoch"])
    n = len(data)

    if n < 3:
        return [
            DetectionResult(
                epoch=p["epoch"],
                clock_bias=p["clock_bias"],
                delta_clock=None,
                is_outlier=False,
                score=0.0,
                median=p["clock_bias"],
                mad=0.0,
            )
            for p in data
        ]

    deltas: list[Optional[float]] = [None]
    for i in range(1, n):
        dt = (data[i]["epoch"] - data[i - 1]["epoch"]).total_seconds()
        if dt > 0:
            deltas.append((data[i]["clock_bias"] - data[i - 1]["clock_bias"]) / dt)
        else:
            deltas.append(0.0)

    biases = np.array([p["clock_bias"] for p in data], dtype=np.float64)
    half_window = max(1, window_size // 2)

    results: list[DetectionResult] = []
    for i, point in enumerate(data):
        start_idx = max(0, i - half_window)
        end_idx = min(n, i + half_window + 1)
        window_data = biases[start_idx:end_idx]

        local_median = float(np.median(window_data))
        local_mad = float(np.median(np.abs(window_data - local_median))) or 1e-9

        score = float(abs(point["clock_bias"] - local_median) / local_mad)
        results.append(
            DetectionResult(
                epoch=point["epoch"],
                clock_bias=point["clock_bias"],
                delta_clock=deltas[i],
                is_outlier=score > threshold,
                score=round(score, 4),
                median=round(local_median, 6),
                mad=round(local_mad, 6),
            )
        )

    return results
