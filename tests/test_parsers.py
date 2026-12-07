"""Тесты парсеров SP3-c и RINEX CLK (parsers.py) с фильтром ГЛОНАСС R*."""

from gnss_clock.parsers import parse_file, parse_rinex_clk, parse_sp3

SP3_SAMPLE = """\
#cP2026  3 20  0  0  0.00000000      96 ORBIT IGS14 HLM  IGS
/* END OF HEADER
*  2026  3 20  0  0  0.00000000
PG01  12345.678901  -23456.789012   34567.890123      1.234567
PR02  -9876.543210   12345.678901  -45678.901234      1.234567
PR01   1111.222222    2222.333333    3333.444444  999999.999999
*  2026  3 20  0 15  0.00000000
PR02  12345.100000  -23456.100000   34567.100000      1.300000
EOF
"""

RINEX_CLK_SAMPLE = (
    "     2.00           C                       RINEX VERSION / TYPE\r\n"
    "                                            END OF HEADER\r\n"
    "AS G01  2026 03 19 00 00  0.000000  1    1.234567890000D-09\r\n"
    "AS R02  2026 03 19 00 05  0.000000  1   -9.876543210000D-10\r\n"
    "AS R01  2026 03 19 00 00  0.000000  1    5.000000000000D-09\r\n"
    "AR NRC1 2026 03 19 00 00  0.000000  1    6.318976833840D-09\r\n"
)


def test_sp3_glonass_only_default():
    records = parse_sp3(SP3_SAMPLE)
    assert len(records) == 2
    assert {r["sat_id"] for r in records} == {"R02"}


def test_sp3_units():
    """clock_bias в SP3 — мкс; конвертируем в нс (*1000)."""
    records = parse_sp3(SP3_SAMPLE)
    r02 = next(r for r in records if r["epoch"].minute == 0)
    assert abs(r02["clock_bias"] - 1234.567) < 0.001


def test_rinex_clk_glonass_only_and_ignores_ar():
    records = parse_rinex_clk(RINEX_CLK_SAMPLE)
    assert {r["sat_id"] for r in records} == {"R01", "R02"}
    assert all(r["sat_id"] != "NRC1" for r in records)


def test_rinex_clk_all_constellations_opt_out():
    records = parse_rinex_clk(RINEX_CLK_SAMPLE, only_glonass=False)
    assert {r["sat_id"] for r in records} == {"G01", "R01", "R02"}


def test_rinex_clk_d_notation_and_units():
    records = parse_rinex_clk(RINEX_CLK_SAMPLE)
    r02 = next(r for r in records if r["sat_id"] == "R02")
    assert abs(r02["clock_bias"] - (-0.987654321)) < 1e-6


def test_rinex_clk_crlf():
    r_crlf = parse_rinex_clk(RINEX_CLK_SAMPLE)
    r_lf = parse_rinex_clk(RINEX_CLK_SAMPLE.replace("\r\n", "\n"))
    assert len(r_crlf) == len(r_lf)
    assert abs(r_crlf[0]["clock_bias"] - r_lf[0]["clock_bias"]) < 1e-12


def test_dispatch_extensions():
    assert len(parse_file(RINEX_CLK_SAMPLE, "Stark_26031900.clk")) == 2
    assert len(parse_file(RINEX_CLK_SAMPLE, "Stark_26031900.clk.Z")) == 2
    assert len(parse_file(SP3_SAMPLE, "Stark_26032000.sp3")) == 2
