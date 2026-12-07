"""
Утилиты для работы со временем в контексте FTP GLONASS-IAC (Слой 3).

Структура каталогов на FTP:
  /MCC/PRODUCTS/<YYDDD>/<final|rapid|ultra>/
  где YYDDD = год(2 цифры) + день года (3 цифры, 001..366)
  Пример: 26079 → год 2026, DOY 079 → 20 марта 2026
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

SLOT_HOURS = 6  # ultra-файлы выходят каждые 6 часов: 00, 06, 12, 18 UTC
_GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)


def date_to_dir(dt: datetime) -> str:
    """Возвращает имя каталога на FTP для даты dt: datetime(2026, 3, 20) → '26079'."""
    yy = dt.year % 100
    doy = dt.timetuple().tm_yday
    return f"{yy:02d}{doy:03d}"


def dir_to_date(dir_name: str) -> datetime:
    """Разбирает имя каталога '26079' → datetime(2026, 3, 20)."""
    yy = int(dir_name[:2])
    doy = int(dir_name[2:])
    return datetime(2000 + yy, 1, 1) + timedelta(days=doy - 1)


def slot_for(dt: datetime) -> int:
    """Ближайший прошедший 6-часовой слот: 0, 6, 12 или 18."""
    return (dt.hour // SLOT_HOURS) * SLOT_HOURS


def file_tag(dt: datetime, slot_h: Optional[int] = None) -> str:
    """Возвращает YYMMDDHR-тег для имени файла: (2026-03-20, 6) → '26032006'."""
    if slot_h is None:
        slot_h = slot_for(dt)
    yy = dt.year % 100
    return f"{yy:02d}{dt.month:02d}{dt.day:02d}{slot_h:02d}"


def file_stem(prefix: str, dt: datetime, slot_h: int, long_sp3: bool = False) -> str:
    """Полное имя файла без расширения: 'Stark_26032000' или 'Stark_1D_26032000'."""
    tag = file_tag(dt, slot_h)
    if long_sp3:
        return f"{prefix}_1D_{tag}"
    return f"{prefix}_{tag}"


def slots_to_fetch(days_back: int, now: Optional[datetime] = None) -> list[tuple[datetime, int]]:
    """Возвращает список (date, slot_h) за последние days_back дней, от нового к старому."""
    if now is None:
        now = datetime.now(timezone.utc)

    result: list[tuple[datetime, int]] = []
    total_slots = days_back * (24 // SLOT_HOURS)
    current_slot_dt = now.replace(hour=slot_for(now), minute=0, second=0, microsecond=0)

    for i in range(total_slots):
        t = current_slot_dt - timedelta(hours=i * SLOT_HOURS)
        date_only = t.replace(hour=0, minute=0, tzinfo=None)
        result.append((date_only, t.hour))

    return result


def utc_to_gps_week(dt: datetime) -> tuple[int, int]:
    """
    Возвращает (gps_week, gps_day_of_week) для суточных файлов rapid/final (StaWWWW D.clk).
    gps_day_of_week: 0=вс, 1=пн ... 6=сб.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    total_days = (dt - _GPS_EPOCH).days
    return total_days // 7, total_days % 7
