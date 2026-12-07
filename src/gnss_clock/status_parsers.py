"""
Парсеры статусных файлов ГЛОНАСС-ИАЦ (Слой 3).

  .glo — паспорта спутников (кодировка cp1251): тип КА, слот, плоскость, даты.
  .hlt — история состояний: периоды здоровья/обслуживания с кодом статуса.

Коды статуса .hlt:
  0 — Здоров
  1 — Не здоров
  3 — Техническое обслуживание
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional


def parse_date(date_str: str) -> Optional[date]:
    """Парсит дату формата DD.MM.YY (год <= 50 → 2000+, иначе 1900+)."""
    try:
        parts = date_str.split(".")
        if len(parts) != 3:
            return None
        dd, mm, yy = int(parts[0]), int(parts[1]), int(parts[2])
        year = 2000 + yy if yy <= 50 else 1900 + yy
        return datetime(year, mm, dd).date()
    except (ValueError, AttributeError):
        return None


def parse_datetime(date_str: str, time_str: str) -> Optional[datetime]:
    """Парсит дату и время формата DD.MM.YY HH:MM:SS."""
    try:
        date_obj = parse_date(date_str)
        if not date_obj:
            return None
        hr, mn, sc = (int(p) for p in time_str.split(":"))
        return datetime(date_obj.year, date_obj.month, date_obj.day, hr, mn, sc)
    except (ValueError, AttributeError):
        return None


def parse_glo(content_str: str, only_glonass: bool = True) -> list[dict[str, Any]]:
    """Разбирает файл .glo с паспортами КА."""
    results: list[dict[str, Any]] = []

    for line in content_str.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        parts = re.split(r"\s+", line)
        if len(parts) < 8:
            continue

        raw_id = parts[0]
        if raw_id.startswith(("#", "*")) or "ID" in raw_id:
            continue

        match = re.search(r"\d+", raw_id)
        slot = int(match.group()) if match else None

        prefix_map = {
            "G": "GPS",
            "R": "GLONASS",
            "E": "Galileo",
            "C": "BeiDou",
            "J": "QZSS",
            "I": "NavIC",
            "S": "SBAS",
        }
        if raw_id[0] in prefix_map:
            system = prefix_map[raw_id[0]]
            sat_id = f"{raw_id[0]}{slot:02d}" if slot is not None else raw_id
        elif slot is not None:
            system = "GLONASS"
            sat_id = f"R{slot:02d}"
        else:
            continue

        if only_glonass and system != "GLONASS":
            continue

        sat_type = parts[4] if len(parts) > 4 else "Unknown"
        assessment_date = parse_date(parts[5]) if len(parts) > 5 else None
        launch_date = parse_date(parts[6]) if len(parts) > 6 else None
        commission_date = parse_date(parts[7]) if len(parts) > 7 else None

        plane: Optional[int] = None
        if slot and system == "GLONASS":
            if 1 <= slot <= 8:
                plane = 1
            elif 9 <= slot <= 16:
                plane = 2
            elif 17 <= slot <= 24:
                plane = 3

        results.append(
            {
                "sat_id": sat_id,
                "slot": slot,
                "sat_num": parts[2] if len(parts) > 2 else None,
                "sat_type": sat_type,
                "assessment_date": assessment_date,
                "launch_date": launch_date,
                "commission_date": commission_date,
                "in_service_date": commission_date,
                "system": system,
                "plane": plane,
            }
        )

    return results


def parse_hlt(content_str: str, only_glonass: bool = True) -> list[dict[str, Any]]:
    """
    Разбирает файл .hlt со статусами спутников.
    Формат: R01 DD.MM.YY HH:MM:SS DD.MM.YY HH:MM:SS  0
    """
    results: list[dict[str, Any]] = []

    for line in content_str.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        parts = re.split(r"\s+", line)
        if len(parts) < 6:
            continue

        sat_id = parts[0]
        if only_glonass and not sat_id.startswith("R"):
            continue

        try:
            status_code = int(parts[5])
        except ValueError:
            continue

        start_epoch = parse_datetime(parts[1], parts[2])
        end_epoch = parse_datetime(parts[3], parts[4])

        if start_epoch and end_epoch:
            results.append(
                {
                    "sat_id": sat_id,
                    "start_epoch": start_epoch,
                    "end_epoch": end_epoch,
                    "status_code": status_code,
                }
            )

    return results
