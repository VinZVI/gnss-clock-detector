"""Интеграционные тесты ETL-пайплайна (etl.py) на in-memory SQLite."""

from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import select

from gnss_clock.db import (
    EtlLog,
    SatClock,
    SatelliteDailyFeature,
    SatelliteMeta,
    SatelliteStatusHistory,
    create_db_engine,
    make_session_factory,
)
from gnss_clock.etl import run_etl

GLO_TEXT = "R01  1  730  2  ГЛО-М  01.12.26  04.12.11  04.12.11  активен\n"
HLT_TEXT = "R01 01.12.26 02:00:00 01.12.26 03:00:00 1\nG01 01.12.26 02:00:00 01.12.26 03:00:00 1\n"


def _make_rinex_clk_day() -> str:
    base = datetime(2026, 12, 1, 0, 0, 0)
    lines = ["     2.00           C                       RINEX VERSION / TYPE", "END OF HEADER"]
    for i in range(40):
        t = base + timedelta(minutes=5 * i)
        val = 1.0e-6 + 1e-12 * i
        lines.append(
            f"AS R01  {t.year:04d} {t.month:02d} {t.day:02d} {t.hour:02d} {t.minute:02d}  0.000000  1   {val:.12e}"
        )
        # GPS запись должна отфильтроваться при ONLY_GLONASS=True
        lines.append(
            f"AS G01  {t.year:04d} {t.month:02d} {t.day:02d} {t.hour:02d} {t.minute:02d}  0.000000  1   {val:.12e}"
        )
    return "\n".join(lines) + "\n"


def test_run_etl_full_glonass_pipeline():
    engine = create_db_engine("sqlite:///:memory:")
    fake_files = [
        ("Const_261201.glo", GLO_TEXT, "status"),
        ("Stark_261201.hlt", HLT_TEXT, "status"),
        ("Sta24472.clk", _make_rinex_clk_day(), "rapid"),
    ]

    with patch("gnss_clock.etl.iter_new_files", return_value=iter(fake_files)):
        stats = run_etl(days_back=1, engine=engine, compute_features=True)

    assert stats["files_processed"] == 3
    assert stats["records_new"] == 40
    assert stats["features_updated"] == 1
    assert stats["errors"] == []

    sf = make_session_factory(engine)
    with sf() as session:
        metas = session.execute(select(SatelliteMeta)).scalars().all()
        assert [m.sat_id for m in metas] == ["R01"]
        assert metas[0].sat_num == "730"

        clocks = session.execute(select(SatClock)).scalars().all()
        assert len(clocks) == 40
        assert all(c.sat_id == "R01" for c in clocks)

        hlts = session.execute(select(SatelliteStatusHistory)).scalars().all()
        assert len(hlts) == 1
        assert hlts[0].status_code == 1

        feats = session.execute(select(SatelliteDailyFeature)).scalars().all()
        assert len(feats) == 1
        assert feats[0].sat_id == "R01"
        assert feats[0].hlt_unhealthy_minutes == 60
        assert feats[0].hdev_300 is not None
        assert feats[0].hdev_300 < 1e-11

        logs = session.execute(select(EtlLog)).scalars().all()
        assert len(logs) == 3

    # Повторный прогон тех же файлов должен быть идемпотентным (0 новых записей)
    with patch("gnss_clock.etl.iter_new_files", return_value=iter([])):
        stats2 = run_etl(days_back=1, engine=engine, compute_features=True)
    assert stats2["files_processed"] == 0
    assert stats2["errors"] == []

    engine.dispose()
