"""Тесты утилит времени: YYDDD каталог, YYMMDDHR имя файла и GPS-неделя для rapid/final."""

from datetime import datetime, timezone

from gnss_clock.gps_time import (
    date_to_dir,
    dir_to_date,
    file_stem,
    file_tag,
    slot_for,
    slots_to_fetch,
    utc_to_gps_week,
)


def test_date_to_dir_known():
    assert date_to_dir(datetime(2026, 3, 20)) == "26079"


def test_date_to_dir_jan1():
    assert date_to_dir(datetime(2026, 1, 1)) == "26001"


def test_date_to_dir_dec31():
    assert date_to_dir(datetime(2026, 12, 31)) == "26365"


def test_dir_to_date_roundtrip():
    for s in ["26071", "26072", "26073", "26079"]:
        assert date_to_dir(dir_to_date(s)) == s


def test_slot_for():
    assert slot_for(datetime(2026, 3, 20, 0, 30)) == 0
    assert slot_for(datetime(2026, 3, 20, 6, 0)) == 6
    assert slot_for(datetime(2026, 3, 20, 11, 59)) == 6
    assert slot_for(datetime(2026, 3, 20, 12, 0)) == 12
    assert slot_for(datetime(2026, 3, 20, 18, 0)) == 18
    assert slot_for(datetime(2026, 3, 20, 23, 59)) == 18


def test_file_tag_and_stem():
    dt = datetime(2026, 3, 20)
    assert file_tag(dt, 0) == "26032000"
    assert file_tag(dt, 6) == "26032006"
    assert file_stem("Stark", dt, 0) == "Stark_26032000"
    assert file_stem("Stark", dt, 12, True) == "Stark_1D_26032012"


def test_slots_to_fetch():
    now = datetime(2026, 3, 20, 10, 45, tzinfo=timezone.utc)
    slots = slots_to_fetch(days_back=1, now=now)
    assert len(slots) == 4
    assert [s[1] for s in slots] == [6, 0, 18, 12]
    assert len(slots_to_fetch(days_back=7)) == 28


def test_gps_week():
    assert utc_to_gps_week(datetime(1980, 1, 6, tzinfo=timezone.utc)) == (0, 0)
    assert utc_to_gps_week(datetime(2026, 3, 20, tzinfo=timezone.utc)) == (2410, 5)
