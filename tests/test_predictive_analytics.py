"""
Тесты модуля предиктивной аналитики БСЧ (features, notifications, risk_matrix API).
"""

import os
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

from gnss_clock.app import create_app
from gnss_clock.models import db, SatelliteRiskScore, SatelliteMeta, SatClock
from gnss_clock.features import (
    compute_rolling_mad,
    compute_rolling_adev,
    predict_failure_probability,
    compute_composite_risk,
)
from gnss_clock.notifications import (
    get_telegram_config,
    send_telegram_alert,
    handle_telegram_command,
)


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        yield app


@pytest.fixture
def client(app):
    return app.test_client()


# ---------------------------------------------------------------------------
# Тесты features.py
# ---------------------------------------------------------------------------
def test_compute_rolling_mad_empty():
    s = pd.Series([], dtype=float)
    res = compute_rolling_mad(s)
    assert res.empty


def test_compute_rolling_mad_values():
    dates = pd.date_range("2026-08-01", periods=30, freq="5min")
    vals = np.random.normal(loc=1e-6, scale=1e-9, size=30)
    s = pd.Series(vals, index=dates)
    res = compute_rolling_mad(s, window=10)
    assert len(res) == 30
    assert not res.isna().any()


def test_compute_rolling_adev_empty():
    s = pd.Series([], dtype=float)
    res = compute_rolling_adev(s)
    assert res.empty


def test_compute_rolling_adev_values():
    dates = pd.date_range("2026-08-01", periods=20, freq="5min")
    vals = np.sin(np.linspace(0, 10, 20)) * 1e-9
    s = pd.Series(vals, index=dates)
    res = compute_rolling_adev(s, window=10, rate=1.0/300.0, tau=300.0)
    assert len(res) == 20


def test_predict_failure_probability_normal_and_critical():
    # Нормальный уровень ADEV
    prob_normal = predict_failure_probability(2.0e-13, 1.0e-9, sat_type="ГЛО-К")
    assert prob_normal < 0.2

    # Критический уровень ADEV
    prob_crit = predict_failure_probability(8.0e-13, 5.0e-9, sat_type="ГЛО-М")
    assert prob_crit >= 0.95


def test_compute_composite_risk_levels():
    # GREEN
    index_g, level_g = compute_composite_risk(0.1, age_days=500, mad_score=0.5)
    assert level_g == "GREEN"

    # RED
    index_r, level_r = compute_composite_risk(0.95, age_days=6000, mad_score=5.0)
    assert level_r == "RED"
    assert index_r >= 0.85


# ---------------------------------------------------------------------------
# Тесты notifications.py
# ---------------------------------------------------------------------------
def test_send_telegram_alert_no_credentials():
    with patch("gnss_clock.notifications.get_telegram_config", return_value=(None, None)):
        res = send_telegram_alert("R01")
        assert res is False


@patch("requests.post")
def test_send_telegram_alert_success(mock_post):
    mock_post.return_value.status_code = 200
    with patch("gnss_clock.notifications.get_telegram_config", return_value=("fake_token", "123456")):
        res = send_telegram_alert(
            sat_id="R01",
            sat_num="735",
            sat_type="ГЛОНАСС-М",
            adev_1800=5.0e-13,
            risk_index=0.88,
            risk_level="RED",
        )
        assert res is True
        assert mock_post.called


def test_handle_telegram_command():
    matrix = [
        {"sat_id": "R01", "sat_num": "735", "sat_type": "ГЛО-М", "risk_index": 0.92, "risk_level": "RED", "adev_1800": 8.0e-13},
        {"sat_id": "R02", "sat_num": "736", "sat_type": "ГЛО-М", "risk_index": 0.20, "risk_level": "GREEN", "adev_1800": 2.0e-13},
    ]

    # /start
    res_start = handle_telegram_command("/start", matrix)
    assert "Доступные команды" in res_start

    # /risk_matrix
    res_matrix = handle_telegram_command("/risk_matrix", matrix)
    assert "R01" in res_matrix

    # /alerts
    res_alerts = handle_telegram_command("/alerts", matrix)
    assert "R01" in res_alerts

    # /status R01
    res_status = handle_telegram_command("/status R01", matrix)
    assert "R01" in res_status
    assert "RED" in res_status

    # Неизвестная команда
    res_unknown = handle_telegram_command("/unknown", matrix)
    assert "Неизвестная команда" in res_unknown


# ---------------------------------------------------------------------------
# Тесты REST API и модели БД
# ---------------------------------------------------------------------------
def test_satellite_risk_score_model(app):
    with app.app_context():
        now = datetime.now(timezone.utc)
        score = SatelliteRiskScore(
            sat_id="R01",
            epoch=now,
            adev_1800=3.2e-13,
            mad_score=1.5,
            drift_rate=1e-15,
            anomaly_prob=0.8,
            risk_index=0.75,
            risk_level="ORANGE",
            alert_sent=True,
        )
        db.session.add(score)
        db.session.commit()

        fetched = db.session.get(SatelliteRiskScore, score.id)
        assert fetched.sat_id == "R01"
        assert fetched.risk_level == "ORANGE"
        d = fetched.as_dict()
        assert d["sat_id"] == "R01"
        assert d["risk_index"] == 0.75


def test_api_risk_matrix(client, app):
    with app.app_context():
        now = datetime.now(timezone.utc)
        meta = SatelliteMeta(sat_id="R01", sat_num="735", sat_type="ГЛО-М")
        score = SatelliteRiskScore(
            sat_id="R01",
            epoch=now,
            adev_1800=3.2e-13,
            mad_score=1.5,
            drift_rate=1e-15,
            anomaly_prob=0.8,
            risk_index=0.75,
            risk_level="ORANGE",
            alert_sent=False,
        )
        db.session.add(meta)
        db.session.add(score)
        db.session.commit()

    res = client.get("/api/risk-matrix")
    assert res.status_code == 200
    data = res.get_json()
    assert "risk_matrix" in data
    assert len(data["risk_matrix"]) == 1
    assert data["risk_matrix"][0]["sat_id"] == "R01"
    assert data["risk_matrix"][0]["sat_num"] == "735"


@patch("requests.post")
def test_telegram_webhook(mock_post, client, app):
    payload = {
        "message": {
            "chat": {"id": 12345678},
            "text": "/start"
        }
    }
    res = client.post("/telegram/webhook", json=payload)
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}
