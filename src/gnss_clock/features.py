"""
Модуль вычисления физических признаков БСЧ (ADEV, MAD) и предиктивного ML-оценивания рисков.
"""

import numpy as np
import pandas as pd
import allantools
from typing import Tuple, Dict, List, Optional
from datetime import datetime

def compute_rolling_mad(series: pd.Series, window: int = 288) -> pd.Series:
    """Вычисляет скользящую медиану абсолютного отклонения (MAD) от локального тренда."""
    if series.empty or len(series) < 5:
        return pd.Series(index=series.index, dtype=float)

    # Работаем по первой разности для устранения медленного орбитального дрейфа
    diffs = series.diff().abs()
    rolling_med = diffs.rolling(window=window, min_periods=max(5, window // 4)).median()
    residuals = (diffs - rolling_med).abs()
    rolling_mad = residuals.rolling(window=window, min_periods=max(5, window // 4)).median()
    return rolling_mad.fillna(1e-9)


def compute_rolling_adev(
    series: pd.Series, 
    window: int = 288, 
    rate: float = 1.0 / 300.0, 
    tau: float = 1800.0
) -> pd.Series:
    """
    Вычисляет скользящую Вариацию Аллана (Overlapping Allan Deviation)
    в окне длительностью `window` эпох для заданного `tau`.
    """
    if series.empty or len(series) < 10:
        return pd.Series(index=series.index, dtype=float)

    result = pd.Series(index=series.index, dtype=float)
    vals = series.values

    # Проходим скользящим окном
    for i in range(window, len(series)):
        sub_window = vals[i - window : i]
        # Проверка на пропуски или константы
        if np.isnan(sub_window).any() or np.std(sub_window) == 0:
            continue
        try:
            taus_out, adev, _, _ = allantools.oadev(
                sub_window, 
                rate=rate, 
                data_type="phase", 
                taus=[tau]
            )
            if len(adev) > 0 and not np.isnan(adev[0]):
                result.iloc[i] = float(adev[0])
        except Exception:
            pass

    return result.bfill().fillna(2.0e-13)


def predict_failure_probability(
    adev_val: float, 
    mad_val: float, 
    sat_type: str = "ГЛО-М"
) -> float:
    """
    Оценивает вероятность критического сбоя P(Failure) ∈ [0.0, 1.0]
    на основе физических критериев деградации.
    """
    if np.isnan(adev_val) or adev_val <= 0:
        adev_val = 2.0e-13
    if np.isnan(mad_val) or mad_val <= 0:
        mad_val = 1.0e-9

    # Пороговые значения в зависимости от поколения КА
    normal_adev = 2.5e-13 if "К" in sat_type else 3.5e-13
    critical_adev = 7.0e-13

    # Физическое взвешивание деградации
    adev_ratio = adev_val / normal_adev
    
    if adev_ratio < 1.2:
        prob = 0.05
    elif adev_ratio < 2.0:
        prob = 0.25 + 0.35 * (adev_ratio - 1.2) / 0.8
    elif adev_val >= critical_adev:
        prob = 0.95
    else:
        prob = 0.60 + 0.35 * (adev_val - 2.0 * normal_adev) / (critical_adev - 2.0 * normal_adev)

    return float(np.clip(prob, 0.0, 1.0))


def compute_composite_risk(
    anomaly_prob: float, 
    age_days: float = 2000.0, 
    mad_score: float = 1.0
) -> Tuple[float, str]:
    """
    Вычисляет агрегированный Risk Index (0.0 .. 1.0) и присваивает цветовой статус.
    """
    age_factor = min(1.0, max(0.0, age_days / 7000.0))
    risk_index = 0.70 * anomaly_prob + 0.15 * age_factor + 0.15 * min(1.0, mad_score / 10.0)
    risk_index = float(np.clip(risk_index, 0.0, 1.0))

    if risk_index >= 0.85:
        level = "RED"
    elif risk_index >= 0.65:
        level = "ORANGE"
    elif risk_index >= 0.35:
        level = "YELLOW"
    else:
        level = "GREEN"

    return round(risk_index, 3), level
