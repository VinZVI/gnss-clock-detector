"""Тесты парсеров .glo и .hlt файлов ГЛОНАСС-ИАЦ (status_parsers.py)."""

from datetime import datetime

from gnss_clock.status_parsers import parse_glo, parse_hlt

GLO_SAMPLE = """\
# Комментарий
R01  1  730  2  ГЛО-М  26.01.01  04.12.11  04.12.11  активен
R09  9  801  3  ГЛО-К  26.01.01  14.03.14  14.03.14  активен
G01  1  000  0  GPS-IIF 26.01.01  25.05.11  25.05.11  активен
BADLINE
"""

HLT_SAMPLE = """\
# History
R01 18.04.26 00:00:00 19.04.26 00:00:00 0
R01 20.04.26 00:00:00 21.04.26 12:00:00 1
R09 18.04.26 00:00:00 19.04.26 00:00:00 3
G01 18.04.26 00:00:00 19.04.26 00:00:00 1
BADLINE
"""


def test_glo_parses_glonass_only_by_default():
    results = parse_glo(GLO_SAMPLE)
    ids = [r["sat_id"] for r in results]
    assert ids == ["R01", "R09"]


def test_glo_can_parse_gps_when_unfiltered():
    results = parse_glo(GLO_SAMPLE, only_glonass=False)
    g01 = next(r for r in results if r["sat_id"] == "G01")
    assert g01["system"] == "GPS"


def test_glo_plane_and_fields():
    results = parse_glo(GLO_SAMPLE)
    r01 = next(r for r in results if r["sat_id"] == "R01")
    r09 = next(r for r in results if r["sat_id"] == "R09")
    assert r01["plane"] == 1
    assert r01["sat_num"] == "730"
    assert r09["plane"] == 2


def test_glo_empty():
    assert parse_glo("") == []
    assert parse_glo("# only comment") == []


def test_hlt_parses_glonass_only_and_codes():
    results = parse_hlt(HLT_SAMPLE)
    assert len(results) == 3
    assert {r["sat_id"] for r in results} == {"R01", "R09"}
    assert {r["status_code"] for r in results} == {0, 1, 3}


def test_hlt_epoch_values():
    results = parse_hlt(HLT_SAMPLE)
    r = next(r for r in results if r["sat_id"] == "R01" and r["status_code"] == 0)
    assert r["start_epoch"] == datetime(2026, 4, 18, 0, 0, 0)
    assert r["end_epoch"] == datetime(2026, 4, 19, 0, 0, 0)


def test_hlt_empty():
    assert parse_hlt("") == []
