"""
Парсеры форматов SP3-c и RINEX Clock (Слой 3).

Оба возвращают list[dict]:
    {
        "sat_id":     str,      # "R01" .. "R28"
        "epoch":      datetime, # naive UTC
        "clock_bias": float,    # наносекунды
    }
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)

_NO_DATA_THRESHOLD = 999990.0  # значение в SP3, означающее «нет данных»


def _is_allowed_sat(sat_id: str, only_glonass: bool) -> bool:
    if not sat_id:
        return False
    return sat_id.startswith("R") if only_glonass else True


def parse_sp3(content: str, only_glonass: bool = True) -> list[dict[str, Any]]:
    """
    Парсит SP3-c файл.
    clock в SP3 — микросекунды (мкс); возвращаем в наносекундах (мкс × 1000).
    """
    records: list[dict[str, Any]] = []
    epoch: Optional[datetime] = None

    for line in content.splitlines():
        if line.startswith("*"):
            parts = line.split()
            if len(parts) >= 7:
                try:
                    epoch = datetime(
                        int(parts[1]),
                        int(parts[2]),
                        int(parts[3]),
                        int(parts[4]),
                        int(parts[5]),
                        int(float(parts[6])),
                    )
                except ValueError:
                    epoch = None
            continue

        if line.startswith("P") and epoch is not None and len(line) > 60:
            sat_id = line[1:4].strip()
            if not _is_allowed_sat(sat_id, only_glonass):
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            try:
                clk_us = float(parts[4])
            except ValueError:
                continue
            if abs(clk_us) > _NO_DATA_THRESHOLD:
                continue

            records.append(
                {
                    "sat_id": sat_id,
                    "epoch": epoch,
                    "clock_bias": clk_us * 1_000.0,
                }
            )

    logger.info("SP3: %d записей (only_glonass=%s)", len(records), only_glonass)
    return records


def _fortran_float(s: str) -> float:
    """Парсит число в Fortran D-нотации ('0.315D-03') и обычной E-нотации."""
    return float(s.strip().upper().replace("D", "E"))


def parse_rinex_clk(content: str, only_glonass: bool = True) -> list[dict[str, Any]]:
    """
    Парсит RINEX Clock файл (версии 2.x и 3.x).
    clock_bias в секундах → наносекунды (* 1e9).
    Берёт только строки AS (Satellite Clock); AR (station) игнорирует.
    """
    records: list[dict[str, Any]] = []
    in_data = False

    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        if "END OF HEADER" in line:
            in_data = True
            continue
        if not in_data or not line.startswith("AS "):
            continue

        parts = line.split()
        if len(parts) < 10:
            continue

        sat_id = parts[1].strip()
        if not _is_allowed_sat(sat_id, only_glonass):
            continue

        try:
            epoch = datetime(
                int(parts[2]),
                int(parts[3]),
                int(parts[4]),
                int(parts[5]),
                int(parts[6]),
                int(float(parts[7])),
            )
            clk_s = _fortran_float(parts[9])
        except (ValueError, IndexError):
            continue

        records.append(
            {
                "sat_id": sat_id,
                "epoch": epoch,
                "clock_bias": clk_s * 1e9,
            }
        )

    logger.info("RINEX CLK: %d записей (only_glonass=%s)", len(records), only_glonass)
    return records


def parse_file(content: str, filename: str, only_glonass: bool = True) -> list[dict[str, Any]]:
    """Диспетчер парсеров по расширению файла (.clk/.cls/.clu vs .sp3)."""
    name = filename.lower()
    for ext in (".z", ".gz"):
        if name.endswith(ext):
            name = name[: -len(ext)]

    if name.endswith((".clk", ".cls", ".clu")):
        return parse_rinex_clk(content, only_glonass=only_glonass)
    if name.endswith(".sp3"):
        return parse_sp3(content, only_glonass=only_glonass)

    logger.warning("Неизвестный формат файла: %s", filename)
    return []
