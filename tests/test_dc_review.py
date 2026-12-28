"""Interval evidence is useful on its own, but never substitutes for daily labels."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _actuals,
    _dc_edges,
    _dc_review,
    _services,
)
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core.types import (
    IssuedSnapshot,
    PlaneHourlyModeled,
)
from custom_components.balcony_solar_forecast.store import ForecastStore
from tests.helpers.coordinator import _make_coordinator
from tests.helpers.recorder import _patch_day_statistics
from tests.helpers.store import FakeStore

DAY = date(2025, 12, 21)
ISO = DAY.isoformat()
START = datetime(2025, 12, 21, tzinfo=UTC)


def _row(i):
    # Vary the readings to make every full module hour an exact 100 Wh
    # or 110 Wh without creating a frozen channel.
    value = 100 + 10 * (i // 12 % 2)
    return dict(start=(START + timedelta(minutes=i*5)).timestamp(), min=value, mean=value, max=value)


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("UTC"))
    c = _make_coordinator()
    c._store = ForecastStore(None, "e1", store=FakeStore())
    c._site = replace(c._site, latitude=50.0, longitude=0.0)
    curve = {(START + timedelta(hours=h)).isoformat(): 210.0 if 8 <= h <= 16 else 0.0 for h in range(24)}
    raw = IssuedSnapshot(
        issued_at=START.isoformat(), status="fresh", raw_hourly_wh=curve, corrected_hourly_wh=curve,
        complete_weather_hours=tuple(curve), weather_day_complete=True, issue_time_zone="UTC",
        per_plane={p.name: PlaneHourlyModeled() for p in c._site.planes},
    ).to_dict()
    raw["dc_source"] = _dc_review._binding(c)
    c._store.record_issued(ISO, raw)
    # The inverters start at 08:30 and stop at 16:15 UTC. Seven complete hours.
    c.samples = {k: [_row(i) for i in range(102, 195)] for k in ("sensor.m1", "sensor.m2")}
    _patch_day_statistics(monkeypatch, lambda *_: c.samples)
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [DAY])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    c.data = {}
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    return c


async def test_partial_day_separate_hours_restart_and_missing_evidence(site, monkeypatch):
    c = site
    approved = {m: {"status": "sleep_consistent", "counter_wh": 999} for m in ("M1", "M2")}
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(return_value=approved))
    await c._async_nightly_job(START + timedelta(days=1, hours=2))
    sb = c._scoreboard_summary()
    assert sb["last_checked_day"]["reason"] == "incomplete_hourly_evidence"
    assert sb["scored_days"] == 0
    assert sb["dc_observed_hours"] == dict(
        basis="DC", first=ISO, latest=ISO, latest_quality="sleep_consistent", n=7, expected=9, mae_wh=10,
    )
    row = _dc_review.recent(c)[ISO]
    # 4 odd hours + 3 even hours per port. Keep 45 min per port in
    # separate observed energy, not in the strict or training label.
    assert row["paired_wh"] == 1480
    assert row["forecast_paired_wh"] == 1470
    assert row["estimated_day_wh"] == row["observed_wh"] == 1630
    assert row["estimated_day_error_wh"] == 260
    assert c._store.get_actuals(ISO) == {"M1": 740, "M2": 740}
    assert row["modules"]["M2"]["samples"] == 93
    assert row["modules"]["M2"]["missing_hours"] == [f"{ISO}T{h}:00:00+00:00" for h in ("08", "16")]
    c._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(c._store._data)))
    await c._store.async_load()
    assert _dc_review.recent(c)[ISO] == row
    c._store.dc_reviews()[ISO]["report"]["n"] = 99
    assert not _dc_review.recent(c)


async def test_unavailable_history_does_not_invent_zero_or_lose_hours(site, monkeypatch):
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(side_effect=RuntimeError))
    report = await _dc_review.historical(site, DAY)
    assert report["n"] == 7 and report["quality"] == "unverified_edges"
    assert "estimated_day_wh" not in report
    assert report["observed_wh"] == 1630


async def test_midday_gap_forbids_reconstruction_even_with_plausible_edges(site, monkeypatch):
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(return_value={
        m: {"status": "sleep_consistent"} for m in ("M1", "M2")
    }))
    site.samples["sensor.m2"].pop(40)
    row = await _dc_review.historical(site, DAY)
    assert row["quality"] == "internal_gap"
    assert row["n"] == 6 and row["mae_wh"] == 10
    assert row["modules"]["M2"]["internal_gap"]
    assert "estimated_day_wh" not in row


async def test_coverage_is_hour_weighted_and_revision_replaces_day(site, monkeypatch):
    for k in site.samples:
        site.samples[k] = [_row(i) for i in range(96, 204)]
    reading = await _actuals.read_dc_day(site.hass, site._site, DAY)
    await _dc_review.nightly(site, DAY, reading)
    assert _dc_review.summary(site)["latest_quality"] == "complete_hours"
    assert _dc_review.summary(site)["n"] == 9
    for _ in range(2):
        await _dc_review.nightly(site, DAY, reading)
    assert _dc_review.summary(site)["n"] == 9
    site._store.record_late_issued(ISO, START.isoformat())
    assert not _dc_review.recent(site)


async def test_review_action_reads_one_closed_day_and_never_writes(site):
    hass = SimpleNamespace(data={DOMAIN: {"e1": site}})
    before = deepcopy(site._store._data)
    call = SimpleNamespace(data={"date": ISO})
    result = await _services._handle_review_dc_day(hass, call)
    assert result["result"]["n"] == 7 and site._store._data == before
    for invalid in ("2025-W01-1", "invalid"):
        with pytest.raises(ServiceValidationError):
            await _services._handle_review_dc_day(hass, SimpleNamespace(data={"date": invalid}))
    assert (await _dc_review.historical(site, dt_util.now().date()))["status"] == "day_not_closed"
    assert (await _dc_review.historical(site, DAY - timedelta(days=1)))["status"] == "missing_issue"


@pytest.mark.parametrize("kind", ["dc", "strict"])
async def test_admin_review_serializes_and_rechecks_late_veto(site, monkeypatch, kind):
    hass = SimpleNamespace(data={DOMAIN: {"e1": site}})
    locks = []

    async def concurrent_veto(*_):
        locks.append(site._operations.lock.locked())
        record = site._store.record_dc_review_late if kind == "dc" else site._store.record_late_issued
        record(ISO, START.isoformat())
        return {}

    monkeypatch.setattr(_dc_edges, "async_edge_evidence", concurrent_veto)
    result = await _services._handle_review_dc_day(hass, SimpleNamespace(data={"date": ISO}))
    assert result["result"]["status"] == "late"
    assert locks == [True] and not site._operations.lock.locked()


async def test_action_rechecks_target_and_sanitizes_errors(site, monkeypatch):
    hass = SimpleNamespace(data={DOMAIN: {"e1": site}})
    call = SimpleNamespace(data={"date": ISO})

    async def replaced(*_):
        hass.data[DOMAIN]["e1"] = object()
        return {}

    monkeypatch.setattr(_dc_review, "historical", replaced)
    with pytest.raises(ServiceValidationError, match="changed"):
        await _services._handle_review_dc_day(hass, call)
    hass.data[DOMAIN]["e1"] = site
    monkeypatch.setattr(_dc_review, "historical", AsyncMock(side_effect=ValueError("private")))
    with pytest.raises(HomeAssistantError, match="Could not verify") as e:
        await _services._handle_review_dc_day(hass, call)
    assert "private" not in str(e.value)


@pytest.mark.parametrize(("key", "value", "reason"), [
    ("issue_time_zone", "Europe/Berlin", "time_zone_changed"),
    ("dc_source", "other", "meter_binding_changed"),
    ("issued_at", (START + timedelta(hours=8)).isoformat(), "late"),
    ("weather_day_complete", False, "missing_weather_evidence"),
    ("corrected_hourly_wh", {}, "invalid_forecast_curve"),
])
async def test_archived_evidence_gates(site, key, value, reason):
    site._store.get_issued(ISO)[key] = value
    assert (await _dc_review.historical(site, DAY))["status"] == reason


async def test_legacy_requires_recorded_bindings(site):
    site._store.get_issued(ISO).pop("dc_source")
    assert (await _dc_review.historical(site, DAY))["status"] == "unverified_binding"
    site._scoreboard_enabled = False
    assert (await _dc_review.historical(site, DAY))["status"] == "disabled"


@pytest.mark.parametrize("old_binding", [None, "sensor.previous"])
async def test_nightly_cannot_manufacture_legacy_issue_proof(site, old_binding):
    raw = site._store.get_issued(ISO)
    raw.pop("dc_source")
    if old_binding:
        # Simulate the legacy store as loaded before the first new-version sweep.
        reading = await _actuals.read_dc_day(site.hass, site._site, DAY)
        site._store.record_verified_actuals(ISO, reading.daily, reading.hourly,
                                            bindings={"M1": old_binding, "M2": "sensor.m2"})
        site._store._data["verified_actuals_context"][ISO].pop("review_unverified")
    now = START + timedelta(days=1, hours=2)
    for _ in range(2):
        await site._async_nightly_job(now)
        assert site._store.has_verified_power(ISO)
        assert not _dc_review.recent(site)
        assert (await _dc_review.historical(site, DAY))["status"] == "unverified_binding"
        site._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(site._store._data)))
        await site._store.async_load()


async def test_low_day_coverage_does_not_discard_five_matching_hours(site):
    site.samples = {k: [_row(i) for i in range(120, 180)] for k in site.samples}
    await site._async_nightly_job(START + timedelta(days=1, hours=2))
    assert not site._store.has_verified_actuals(ISO)
    report = _dc_review.recent(site)[ISO]
    assert report["n"] == 5 and report["quality"] == "low_coverage"
    assert report["expected"] == 9 and report["mae_wh"] == 10
    assert "estimated_day_wh" not in report


async def test_internal_revision_revokes_old_sleep_estimate(site, monkeypatch):
    approved = {m: {"status": "sleep_consistent"} for m in ("M1", "M2")}
    monkeypatch.setattr(_dc_edges, "async_edge_evidence", AsyncMock(return_value=approved))
    now = START + timedelta(days=1, hours=2)
    await site._async_nightly_job(now)
    assert _dc_review.recent(site)[ISO]["estimated_day_wh"] == 1630
    site.samples["sensor.m2"].append(site.samples["sensor.m2"][35])
    await site._async_nightly_job(now)
    report = _dc_review.recent(site)[ISO]
    assert report["quality"] == "internal_gap" and report["n"] == 6
    assert "estimated_day_wh" not in report


@pytest.mark.parametrize("revision", ["late", "collapse", "after_issue"])
async def test_nightly_trial_revisions_do_not_leave_obsolete_phase_evidence(monkeypatch, revision):
    from custom_components.balcony_solar_forecast import _shadow_trial
    from tests import test_parallel_forecast as trial

    c = trial.coord.__wrapped__(monkeypatch)
    c._store = ForecastStore(None, "e1", store=FakeStore())
    await trial.publish(c)
    await c._snapshot_issued(trial.DAY)
    now = trial.NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, "utcnow", lambda: now)
    monkeypatch.setattr(c, "_catchup_days", lambda *_: [trial.DAY])
    monkeypatch.setattr(c, "_snapshot_issued", AsyncMock())
    monkeypatch.setattr(c, "async_update_listeners", lambda: None)
    start = trial.NOW.replace(hour=0, minute=0)
    rows = {k: [dict(_row(i), start=(start + timedelta(minutes=5*i)).timestamp())
                for i in range(72, 204) if not 120 <= i < 132] for k in ("sensor.m4", "sensor.m8")}
    _patch_day_statistics(monkeypatch, lambda *_: rows)

    def state():
        return _shadow_trial.summary(c)["wall_phases"]["days"][trial.ISO]["status"]

    await c._async_nightly_job(now)
    assert state() == "assessed" and _dc_review.summary(c)["n"] > 0
    before = deepcopy(rows)
    if revision == "collapse":
        for samples in rows.values():
            for sample in samples:
                for key in ("min", "mean", "max"):
                    sample[key] *= .001
    else:
        minute = 10 if revision == "late" else 35
        rows["sensor.m4"].append(dict(_row(0), start=trial.NOW.replace(minute=minute).timestamp()))
    await c._async_nightly_job(now)
    if revision == "after_issue":
        assert state() == "assessed" and _dc_review.summary(c)["n"] > 0
        return
    assert state() == ("late" if revision == "late" else "collapse_day")
    assert _dc_review.summary(c) is None
    if revision == "collapse":
        rows = {k: v[:3] for k, v in before.items()}
        await c._async_nightly_job(now)
        assert state() == "collapse_day" and _dc_review.summary(c) is None
        assert (await _dc_review.historical(c, trial.DAY))["status"] == "production_collapse"
    reason = "production_collapse" if revision == "collapse" else "late"
    assert _dc_review.exclusions(c) == {trial.ISO: reason}
    rows = before
    await c._async_nightly_job(now)
    assert _dc_review.exclusions(c) == ({} if revision == "collapse" else {trial.ISO: "late"})
    assert state() == ("late" if revision == "late" else "assessed")
    assert bool(_dc_review.summary(c)) == (revision == "collapse")


async def test_partial_interval_late_veto_survives_reload_without_changing_training(site):
    raw = site._store.get_issued(ISO)
    raw["issued_at"] = START.replace(hour=1, minute=25).isoformat()
    site.samples["sensor.m1"].append(_row(14))
    reading = await _actuals.read_dc_day(site.hass, site._site, DAY)
    await _dc_review.nightly(site, DAY, reading)
    assert site._store.confirmed_late_issued(ISO) is None
    site.samples["sensor.m1"].pop()
    site._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(site._store._data)))
    await site._store.async_load()
    assert (await _dc_review.historical(site, DAY))["status"] == "late"
    assert site._store.confirmed_late_issued(ISO) is None


def _bind_capacity(site, raw):
    from custom_components.balcony_solar_forecast.core.provenance import digest

    raw["dc_source"] = _dc_review._binding(site)
    raw["provenance"] = {"config_sha256": digest(site._config_fingerprint())}


async def test_dc_nrmse_hour_weighting_sensor_and_diagnostics(site):
    """SPEC §15.1, §15.2 and §15.5 — seven and five hours have different errors."""
    from custom_components.balcony_solar_forecast import diagnostics
    from custom_components.balcony_solar_forecast.const import DATA_KEY_SCOREBOARD
    from custom_components.balcony_solar_forecast.sensor import EngineDailyKwhMaeSensor

    raw = site._store.get_issued(ISO)
    _bind_capacity(site, raw)
    await site._async_nightly_job(START + timedelta(days=1, hours=2))
    first = _dc_review.recent(site)[ISO]
    assert first["mae_wh"] == 10 and first["n"] == 7
    assert first.get("nrmse_pct") == 1.25  # 10 Wh / (370 + 430) Wh
    assert first["squared_error_wh2"] == 700
    assert first["nrmse_n"] == 7 and first["nrmse_wp"] == 800

    tomorrow = DAY + timedelta(days=1)
    start = START + timedelta(days=1)
    curve = {(start + timedelta(hours=h)).isoformat(): 240.0 if 8 <= h <= 16 else 0.0 for h in range(24)}
    second = {**raw, "issued_at": start.isoformat(), "raw_hourly_wh": curve,
              "corrected_hourly_wh": curve, "complete_weather_hours": list(curve)}
    site._store.record_issued(tomorrow.isoformat(), second)
    site.samples = {k: [dict(_row(i), start=(start + timedelta(minutes=5*i)).timestamp())
                        for i in range(120, 180)] for k in site.samples}
    reading = await _actuals.read_dc_day(site.hass, site._site, tomorrow)
    await _dc_review.nightly(site, tomorrow, reading)
    report = _dc_review.recent(site)[tomorrow.isoformat()]
    assert report["n"] == 5 and report["squared_error_wh2"] == 3 * 40**2 + 2 * 20**2
    site.data = {DATA_KEY_SCOREBOARD: site._scoreboard_summary()}
    attrs = EngineDailyKwhMaeSensor(site).extra_state_attributes["dc_observed_hours"]
    assert attrs["nrmse_pct"] == 2.864  # sqrt((700 + 5600) / 12) / 800 * 100
    assert attrs["nrmse_n"] == 12 and attrs["nrmse_wp"] == 800
    assert diagnostics._scoreboard_summary(site, site.data)["dc_observed_hours"] == attrs

    # A legacy day still counts towards MAE. Never borrow today's capacity for it.
    raw.pop("provenance")
    mixed = _dc_review.summary(site)
    assert mixed["n"] == 12 and mixed["nrmse_n"] == 5
    assert mixed["nrmse_pct"] == 4.183


@pytest.mark.parametrize("offset, expected", [(0, 0), (37, 3.78)])
async def test_dc_nrmse_uses_only_metered_capacity(site, offset, expected):
    """SPEC §15.1 — the unmetered 430 Wp panel contributes neither energy nor capacity."""
    m1, m2 = site._site.planes
    site._site = replace(site._site, planes=(m1, replace(m2, actual_entity=None)))
    raw = site._store.get_issued(ISO)
    _bind_capacity(site, raw)
    curve = {key: (100 + 10 * (datetime.fromisoformat(key).hour % 2)) if value else 0
             for key, value in raw["corrected_hourly_wh"].items()}
    curve[START.replace(hour=10).isoformat()] += offset
    raw["per_plane"]["M1"] = {"raw_wh": curve, "corrected_wh": curve}
    report = await _dc_review.historical(site, DAY)
    assert report["n"] == 7
    assert report.get("nrmse_pct") == expected
    assert report["nrmse_wp"] == 370 and report["nrmse_n"] == 7


async def test_dc_nrmse_never_reinterprets_capacity(site):
    """SPEC §15.2 — no fabricated denominator for legacy or incompatible archives."""
    raw = site._store.get_issued(ISO)
    legacy = await _dc_review.historical(site, DAY)
    assert "nrmse_pct" not in legacy and legacy["mae_wh"] == 10
    _bind_capacity(site, raw)
    await site._async_nightly_job(START + timedelta(days=1, hours=2))
    assert _dc_review.summary(site).get("nrmse_pct") == 1.25
    m1, m2 = site._site.planes
    site._site = replace(site._site, planes=(replace(m1, wp=480), m2))
    changed = _dc_review.summary(site)
    assert changed["n"] == 7 and changed["mae_wh"] == 10
    assert "nrmse_pct" not in changed
    assert "nrmse_pct" not in await _dc_review.historical(site, DAY)


@pytest.mark.parametrize("revision", ["expired", "one_missing", "zero", "duplicate"])
async def test_dc_collapse_requires_retained_measurements(site, monkeypatch, revision):
    """SPEC §9.7, §9.8 and §15.2 — 75 % coverage alone cannot disprove earlier production."""
    from custom_components.balcony_solar_forecast import _shadow_trial

    site.samples = {k: [_row(i) if 96 <= i < 108 else dict(_row(i), min=0, mean=0, max=0)
                        for i in range(288)] for k in site.samples}
    now = START + timedelta(days=1, hours=2)
    await site._async_nightly_job(now)
    initial = deepcopy(_dc_review.recent(site)[ISO])
    assert initial["n"] == 9 and initial["observed_wh"] == 200
    assert site._store.has_verified_power(ISO)
    if revision == "expired":
        site.samples = {k: rows[108:] for k, rows in site.samples.items()}
    else:
        for rows in site.samples.values():
            for sample in rows[96:108]:
                sample.update(min=0, mean=0, max=0)
        if revision == "one_missing":
            site.samples["sensor.m1"].pop(96)
        if revision == "duplicate":
            site.samples["sensor.m1"].append(site.samples["sensor.m1"][96])
    verdicts = []

    def assess(*args, before_refresh=False, collapse=None, **kwargs):
        if not before_refresh:
            verdicts.append(collapse)

    monkeypatch.setattr(_shadow_trial, "assess", assess)
    await site._async_nightly_job(now + timedelta(days=1))
    if revision in ("expired", "one_missing"):
        assert _dc_review.recent(site).get(ISO) == initial
        assert _dc_review.exclusions(site) == {}
        assert verdicts == [None]
        fresh = await _dc_review.historical(site, DAY)
        assert fresh["status"] == "available" and fresh["n"] == 8
    else:
        assert _dc_review.exclusions(site) == {ISO: "production_collapse"}
        assert verdicts == [True]


@pytest.mark.parametrize("revision", ["leading", "trailing", "asymmetric", "moved_gap", "zero"])
async def test_dc_collapse_checks_partial_hours_per_module(site, revision):
    """SPEC §9.7, §9.8 and §15.2 — partial intervals contribute to observed DC energy."""
    trailing = revision == "trailing"
    first = 192 if trailing else 96
    site.samples = {k: [_row(i) if first <= i < first + 12 else dict(_row(i), min=0, mean=0, max=0)
                        for i in range(288)] for k in site.samples}
    if trailing:
        site.samples = {k: rows[:201] for k, rows in site.samples.items()}
    elif revision == "asymmetric":
        del site.samples["sensor.m2"][:102]
    elif revision == "moved_gap":
        site.samples["sensor.m1"].pop(99)
    else:
        site.samples = {k: rows[99:] for k, rows in site.samples.items()}
    now = START + timedelta(days=1, hours=2)
    await site._async_nightly_job(now)
    initial = deepcopy(_dc_review.recent(site)[ISO])
    assert initial["n"] == 8
    if revision != "moved_gap":
        assert initial["observed_wh"] == 150
    if trailing:
        site.samples = {k: rows[:192] for k, rows in site.samples.items()}
    elif revision == "leading":
        site.samples = {k: rows[9:] for k, rows in site.samples.items()}
    elif revision == "asymmetric":
        del site.samples["sensor.m1"][:108]  # 50 Wh still present on M2, below 5 % alone.
    else:
        if revision == "moved_gap":
            site.samples["sensor.m1"].insert(99, _row(99))
            site.samples["sensor.m1"].pop(100)
        for rows in site.samples.values():
            for sample in rows:
                sample.update(min=0, mean=0, max=0)
    await site._async_nightly_job(now + timedelta(days=1))
    if revision == "zero":
        assert _dc_review.exclusions(site) == {ISO: "production_collapse"}
    else:
        assert _dc_review.recent(site).get(ISO) == initial
        assert _dc_review.exclusions(site) == {}


@pytest.mark.parametrize("evidence", ["intact", "legacy", "bad_checksum", "invalid_mask"])
async def test_dc_gap_evidence_survives_reload_and_recovers(site, evidence):
    """SPEC §9.7, §15.2 and §16.4 — a missing optional index is not evidence of zero."""
    from custom_components.balcony_solar_forecast.core.provenance import digest

    site.samples = {k: [_row(i) if 96 <= i < 108 else dict(_row(i), min=0, mean=0, max=0)
                        for i in range(288) if i != 99] for k in site.samples}
    now = START + timedelta(days=1, hours=2)
    await site._async_nightly_job(now)
    initial = deepcopy(_dc_review.recent(site)[ISO])
    assert initial["n"] == 8 and initial["quality"] == "internal_gap"
    assert "interval_masks" not in initial
    saved = site._store.dc_reviews()[ISO]
    if evidence == "legacy":
        del saved["interval_masks"], saved["mask_checksum"]
    elif evidence == "bad_checksum":
        saved["mask_checksum"] = "damaged"
    elif evidence == "invalid_mask":
        saved["interval_masks"]["M1"] = "not-hex"
        saved["mask_checksum"] = digest([saved["checksum"], saved["interval_masks"]])
    site._store = ForecastStore(None, "e1", store=FakeStore(deepcopy(site._store._data)))
    await site._store.async_load()
    site.samples = {k: [dict(_row(i), min=0, mean=0, max=0) for i in range(288) if i != 100]
                    for k in site.samples}
    await site._async_nightly_job(now + timedelta(days=1))
    assert _dc_review.recent(site).get(ISO) == initial
    for rows in site.samples.values():
        rows.insert(100, dict(_row(100), min=0, mean=0, max=0))
    await site._async_nightly_job(now + timedelta(days=2))
    assert _dc_review.exclusions(site) == {ISO: "production_collapse"}


async def test_weather_corrections_use_identical_measured_hours(site):
    raw = site._store.get_issued(ISO)
    keys = [f"{ISO}T{h:02d}:00:00+00:00" for h in range(8, 12)]
    raw["cloud_class_by_hour"] = dict.fromkeys(keys, "fog")
    raw["slow_only_hourly_wh"] = dict.fromkeys(keys[:3], 200.0)
    for key in keys:
        raw["corrected_hourly_wh"][key] = 100.0
    site._store.record_issued(ISO, raw)
    await site._async_nightly_job(START + timedelta(days=1, hours=2))
    report = _dc_review.recent(site)[ISO]
    # 08 lacks a complete measurement, 11 a slow-only reference.
    assert report["correction_by_weather"] == {
        "fog": {"n": 2, "raw_mae_wh": 10, "slow_mae_wh": 10, "corrected_mae_wh": 110},
    }
    assert report["n"] == 7
