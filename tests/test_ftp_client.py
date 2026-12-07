"""Тесты кандидатов статусных файлов FTP (ftp_client.py)."""

import datetime

from gnss_clock.ftp_client import _candidates_status


def test_candidates_status_format():
    dt = datetime.datetime(2026, 4, 25)
    names = [c[0] for c in _candidates_status(dt)]
    assert names == ["Const_260425.glo", "Stark_260425.hlt"]

    dt2 = datetime.datetime(2025, 12, 31)
    names2 = [c[0] for c in _candidates_status(dt2)]
    assert "Const_251231.glo" in names2


def test_candidates_status_padding():
    dt = datetime.datetime(2026, 1, 5)
    names = [c[0] for c in _candidates_status(dt)]
    assert "Const_260105.glo" in names
    assert "Stark_260105.hlt" in names
