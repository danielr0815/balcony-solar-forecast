"""Real offline validation must distinguish evidence, gaps and broken checks."""

import importlib
import json
import sys
from pathlib import Path

import pytest

from tests.helpers.validation_bundle import write_validation_bundle


@pytest.fixture
def validation(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "validation"
    monkeypatch.syspath_prepend(str(path))
    # The scripts intentionally support direct standalone invocation.
    yield importlib.import_module("validate")
    for name in ("validate", "bsf_checks", "bsf_data"):
        sys.modules.pop(name, None)


def test_missing_evidence_is_incomplete_not_a_validated_deployment(validation, tmp_path, capsys):
    data = {"sensor.balcony_solar_forecast_measured_ac_power": [
        {"start": 1784368800, "mean": 100.0},
    ]}
    (tmp_path / "actuals_hourly_stats.json").write_text(json.dumps(data))
    report = tmp_path / "report.json"
    assert validation.main(["--offline", "--data-dir", str(tmp_path),
                            "--json", str(report)]) != 0
    assert "Deployment validiert" not in capsys.readouterr().out
    assert json.loads(report.read_text())["summary"]["status"] == "INCOMPLETE"


@pytest.mark.parametrize("multiplier, expected", [(1.0, 0), (2.0, 2)])
def test_synthetic_full_package_passes_and_detects_morning_overforecast(
    validation, tmp_path, multiplier, expected,
):
    write_validation_bundle(tmp_path, morning_multiplier=multiplier)
    assert validation.main(["--offline", "--data-dir", str(tmp_path)]) == expected


def test_programming_error_is_error_not_a_missing_measurement(validation, tmp_path, monkeypatch):
    checks = importlib.import_module("bsf_checks")
    write_validation_bundle(tmp_path)

    def broken(_bundle, _eta):
        raise RuntimeError("deliberate check defect")

    monkeypatch.setattr(checks, "ALL_CHECKS", [broken])
    report = tmp_path / "report.json"
    assert validation.main(["--offline", "--data-dir", str(tmp_path),
                            "--json", str(report)]) == 2
    payload = json.loads(report.read_text())
    assert payload["checks"][0]["status"] == "ERROR"
    assert payload["summary"]["status"] == "ERROR"


def test_missing_subcheck_keeps_an_otherwise_passing_report_incomplete(validation, tmp_path):
    write_validation_bundle(tmp_path)
    (tmp_path / "forecast_sensor_history.json").unlink()
    report = tmp_path / "report.json"
    assert validation.main(["--offline", "--data-dir", str(tmp_path),
                            "--json", str(report)]) != 0
    assert json.loads(report.read_text())["summary"]["status"] == "INCOMPLETE"


@pytest.mark.parametrize("values, expected", [(["1", "3"], "FAIL"), (["1"], "SKIP"), (["1", "1"], "PASS")])
def test_c6_needs_a_pair_in_site_daylight_window(validation, values, expected):
    from datetime import UTC, datetime, timedelta
    from zoneinfo import ZoneInfo

    checks = importlib.import_module("bsf_checks")
    ds = importlib.import_module("bsf_data")
    tz = ZoneInfo("Asia/Tokyo")
    local = datetime(2026, 7, 1, 8, tzinfo=tz)
    start = local.astimezone(UTC)
    points = [(start + timedelta(minutes=30*i), v) for i, v in enumerate(values)]
    bundle = ds.Bundle("", timezone=tz, days=[local.date()], history_min={ds.EID_TODAY: points},
                       five={ds.SID_SCALAR: [(start, 1.8)]})
    assert checks.check_c6(bundle, 1).status == expected


def test_c5_assigns_midnight_p10_to_site_date(validation):
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    checks = importlib.import_module("bsf_checks")
    ds = importlib.import_module("bsf_data")
    tz = ZoneInfo("Asia/Tokyo")
    local = datetime(2026, 7, 1, 0, 15, tzinfo=tz)
    stamp = local.astimezone(UTC)
    bundle = ds.Bundle("", timezone=tz, days=[local.date()], hourly={ds.SID_ACT_AC: {stamp: 1000}},
                       history_min={ds.EID_TODAY_P10: [(stamp, "2")]})
    result = checks.check_c5(bundle, 1)
    assert result.status == "WARN"
    assert "@00:15" in result.details[0]


@pytest.mark.parametrize("zone", ["Asia/Tokyo", "Europe/Berlin"])
@pytest.mark.parametrize("later_jump", [2, 3, 4])
def test_c6_checks_every_swing_but_counts_one_violation_per_day(validation, zone, later_jump):
    from datetime import UTC, datetime, timedelta
    from zoneinfo import ZoneInfo

    checks = importlib.import_module("bsf_checks")
    ds = importlib.import_module("bsf_data")
    tz = ZoneInfo(zone)
    local = datetime(2026, 7, 1, 8, tzinfo=tz)
    start = local.astimezone(UTC)
    points = [(start + timedelta(minutes=m), str(value))
              for m, value in [(0, 1), (30, 3), (45, 1), (300, 3), (330, 3 + later_jump)]]
    bundle = ds.Bundle("", timezone=tz, days=[local.date()], history_min={ds.EID_TODAY: points},
                       five={ds.SID_SCALAR: [(start, 1.8), (start + timedelta(hours=5), 1.0)]})
    result = checks.check_c6(bundle, 1)
    assert result.status == "FAIL"
    assert result.metrics[0].value == "1"
    assert "08:00" in result.details[0]
    assert f"{later_jump:.2f} kWh" in result.details[0]


@pytest.mark.parametrize("first,last,large", [
    ("1", "3", True), ("0.7", "2.2", False), ("0.7", "2.201", True), ("0.7", "2.199", False),
])
@pytest.mark.parametrize("scalar,spike", [
    (1.4, True), (0.6, True), (1.8, True), (1.399, False), (0.601, False),
])
def test_c6_decimal_thresholds(validation, first, last, large, scalar, spike):
    from datetime import UTC, datetime, timedelta

    checks = importlib.import_module("bsf_checks")
    ds = importlib.import_module("bsf_data")
    start = datetime(2026, 7, 1, 8, tzinfo=UTC)
    points = [(start, first), (start + timedelta(hours=1), last)]
    bundle = ds.Bundle("", timezone=UTC, days=[start.date()], history_min={ds.EID_TODAY: points},
                       five={ds.SID_SCALAR: [(start, scalar), (start, float("nan"))]})
    result = checks.check_c6(bundle, 1)
    assert result.status == ("FAIL" if large and spike else "PASS")
    assert result.metrics[1].value == str(int(large and not spike))
    assert ("Jojo" in result.details[0]) == (large and spike)
    assert ("ohne Scalar-Spike" in result.details[0]) == (large and not spike)
    if large and last == "2.201":
        assert "1.501 kWh" in result.details[0]
