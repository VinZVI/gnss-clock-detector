"""
FTP-клиент для ftp.glonass-iac.ru (Слой 5).

Скачивает только файлы, необходимые для мониторинга ГЛОНАСС:
  - /MCC/STATUS/<YYYY>/Const_<YYMMDD>.glo   (паспорта КА ГЛОНАСС, cp1251)
  - /MCC/STATUS/<YYYY>/Stark_<YYMMDD>.hlt   (история статусов здоровья)
  - /MCC/PRODUCTS/<YYDDD>/<final|rapid|ultra>/*.clk, *.sp3 (часы КА)
"""

from __future__ import annotations

import ftplib
import io
import logging
from datetime import datetime
from typing import Iterator, Optional

from . import config
from .gps_time import date_to_dir, file_stem, slots_to_fetch, utc_to_gps_week
from .utils import decompress as _decompress

logger = logging.getLogger(__name__)


def _list_dir(ftp: ftplib.FTP, path: str) -> list[str]:
    """NLST каталога. Возвращает [] если каталог не существует."""
    try:
        ftp.cwd(path)
    except ftplib.error_perm as exc:
        logger.debug("FTP cwd %s: %s", path, exc)
        return []
    names: list[str] = []
    ftp.retrlines("NLST", names.append)
    return names


def _download(ftp: ftplib.FTP, path: str, name: str) -> Optional[bytes]:
    buf = io.BytesIO()
    try:
        ftp.retrbinary(f"RETR {path}/{name}", buf.write)
        raw = buf.getvalue()
        logger.info("  ↓ %s (%s байт)", name, f"{len(raw):,}")
        return raw
    except ftplib.all_errors as exc:
        logger.error("  RETR %s/%s: %s", path, name, exc)
        return None


def _candidates_status(dt: datetime) -> list[tuple[str, Optional[str]]]:
    """Статусные файлы ГЛОНАСС за дату dt."""
    yy = dt.year % 100
    stem = f"{yy:02d}{dt.month:02d}{dt.day:02d}"
    return [
        (f"Const_{stem}.glo", None),
        (f"Stark_{stem}.hlt", None),
    ]


def _candidates_ultra(dt: datetime, slot_h: int) -> list[tuple[str, Optional[str]]]:
    """Кандидаты для 6-часового слота ultra: Stark_YYMMDDHR.clk / .sp3."""
    prefix = config.PRODUCT_PREFIX
    candidates: list[tuple[str, Optional[str]]] = []
    for tpl, ext, compression in config.FILE_PRIORITY:
        long_sp3 = "1D" in tpl
        stem = file_stem(prefix, dt, slot_h, long_sp3=long_sp3)
        fname = stem + ext + (compression or "")
        candidates.append((fname, compression))
    return candidates


def _candidates_daily(dt: datetime, prefix: str) -> list[tuple[str, Optional[str]]]:
    """Кандидаты для суточных файлов rapid/final (GPS-неделя + DOY fallback)."""
    yy = dt.year % 100
    doy = dt.timetuple().tm_yday
    stem_doy = f"{prefix}{yy:02d}{doy:03d}"

    week, dow = utc_to_gps_week(dt)
    stem_gps = f"{prefix}{week:04d}{dow}"

    cands: list[tuple[str, Optional[str]]] = []
    for stem in (stem_gps, stem_doy):
        cands.extend(
            [
                (stem + ".clk", None),
                (stem + ".clk.Z", ".Z"),
                (stem + ".sp3", None),
                (stem + ".sp3.Z", ".Z"),
            ]
        )
    return cands


def iter_new_files(
    days_back: int = config.ETL_DAYS_BACK,
    already_loaded: Optional[set[str]] = None,
) -> Iterator[tuple[str, str, str]]:
    """
    Подключается к FTP ГЛОНАСС-ИАЦ, обходит слоты за days_back дней (от новых к старым).
    Приоритет продуктов часов: final → rapid → ultra.
    Возвращает (filename, text_content, subdir).
    """
    loaded = set(already_loaded) if already_loaded else set()
    subdirs = ("final", "rapid", "ultra")
    slots = slots_to_fetch(days_back)
    logger.info("FTP: %d слотов за %d дней", len(slots), days_back)

    try:
        with ftplib.FTP() as ftp:
            ftp.connect(config.FTP_HOST, config.FTP_PORT, timeout=config.FTP_TIMEOUT)
            ftp.login(config.FTP_USER, config.FTP_PASSWD)
            ftp.set_pasv(True)
            logger.info("FTP: подключено к %s", config.FTP_HOST)

            dir_cache: dict[str, list[str]] = {}
            checked_status_dates: set[str] = set()

            for dt, slot_h in slots:
                dir_tag = date_to_dir(dt)

                # 1. Статусы (.glo, .hlt) — раз в день
                if dir_tag not in checked_status_dates:
                    checked_status_dates.add(dir_tag)
                    status_path = f"/MCC/STATUS/{dt.year}"
                    if status_path not in dir_cache:
                        dir_cache[status_path] = _list_dir(ftp, status_path)
                        if dir_cache[status_path]:
                            logger.info(
                                "FTP ls %s → %d файлов", status_path, len(dir_cache[status_path])
                            )

                    if dir_cache[status_path]:
                        status_set = set(dir_cache[status_path])
                        for fname, _ in _candidates_status(dt):
                            key = f"status/{fname}"
                            if key not in loaded and fname in status_set:
                                raw = _download(ftp, status_path, fname)
                                if raw:
                                    enc = "cp1251" if fname.lower().endswith(".glo") else "ascii"
                                    text = raw.decode(enc, errors="replace")
                                    yield fname, text, "status"
                                    loaded.add(key)

                # 2. Файлы часов (final → rapid → ultra)
                for subdir in subdirs:
                    ftp_path = f"{config.FTP_BASE}/{dir_tag}/{subdir}"
                    if ftp_path not in dir_cache:
                        dir_cache[ftp_path] = _list_dir(ftp, ftp_path)
                        logger.info("FTP ls %s → %d файлов", ftp_path, len(dir_cache[ftp_path]))

                    names = dir_cache[ftp_path]
                    if not names:
                        continue

                    server_set = set(names)
                    candidates: list[tuple[str, Optional[str]]] = []
                    for prefix in ("Sta", "IPG", "IAU", "IAC"):
                        candidates.extend(_candidates_daily(dt, prefix))
                    candidates.extend(_candidates_ultra(dt, slot_h))

                    if subdir == "final":
                        week, dow = utc_to_gps_week(dt)
                        candidates.append((f"Sta30s{week:04d}{dow}.clk", None))

                    found_main = False
                    for fname, _ in candidates:
                        key = f"{subdir}/{fname}"
                        if key in loaded:
                            found_main = True
                            break
                        if fname in server_set:
                            raw = _download(ftp, ftp_path, fname)
                            if raw:
                                text = _decompress(raw, fname)
                                if text:
                                    yield fname, text, subdir
                                    loaded.add(key)
                                    found_main = True
                                    break

                    if found_main:
                        break

    except ftplib.all_errors as exc:
        logger.error("FTP ошибка: %s", exc)
