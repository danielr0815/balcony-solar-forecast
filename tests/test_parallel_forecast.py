"""The passive comparison must follow the published generation through HA."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")

from homeassistant.util import dt as dt_util

from custom_components.balcony_solar_forecast import (
    _services,
    _shadow_trial,
    diagnostics,
)
from custom_components.balcony_solar_forecast.const import DOMAIN
from custom_components.balcony_solar_forecast.core.types import (
    HorizonRow,
    PlaneConfig,
    WeatherSeries,
    WeatherSlot,
)
from tests.helpers.coordinator import _make_coordinator

NOW = datetime(2026, 11, 5, 1, 25, tzinfo=UTC)
DAY = NOW.date()
ISO = DAY.isoformat()


@pytest.fixture
def coord(monkeypatch):
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW)
    c = _make_coordinator()
    c.last_update_success = True
    def plane(name, tilt, tau):
        return PlaneConfig(name, 205, tilt, 430, actual_entity='sensor.'+name.lower(), horizon=(
            HorizonRow(182, 0, 1), HorizonRow(183, 40, tau), HorizonRow(194.99, 40, tau),
            HorizonRow(195, 90, 0), HorizonRow(360, 90, 0),
        ))
    c._site = replace(c._site, planes=(plane('M4', 60, .41), plane('M8', 65, .42)))
    c._store.issued_dates = lambda: sorted(c._store.issued)
    c.hass.data = {DOMAIN: {c.entry.entry_id: c}}
    c.entry.title = 'Test'
    return c


async def publish(c, now=NOW):
    slots = []
    for i in range(96):
        start = now.replace(hour=0, minute=0) + timedelta(minutes=15*i)
        sun = 6 <= start.hour < 17
        slots.append(WeatherSlot(start, 440 if sun else 0, 790 if sun else 0, 90 if sun else 0, 5))
    generation = await c._compute(WeatherSeries(tuple(slots)), now)
    result = generation.result
    c._generation = generation
    c.data = c._build_data(result, result.hourly_wh, now, 'fresh', timedelta(), generation=generation)
    c.data['issued_at'] = now.isoformat()


def service(c, include=True):
    call = SimpleNamespace(data={'date': ISO, 'entry_id': c.entry.entry_id, 'include_planes': include})
    return _services._handle_get_issued_forecast(c.hass, call)['result']


def measured(c, iso=ISO):
    snap = c._store.get_issued(iso)
    actual = {m: dict(v['corrected_wh']) for m, v in snap['per_plane'].items()}
    c._store.record_verified_actuals(
        iso, {m: sum(curve.values()) for m, curve in actual.items()}, actual,
        bindings={m.name: m.actual_entity for m in c._site.planes},
    )
    return actual


async def test_publication_isolated_archived_once_and_scored_against_common_hours(coord):
    await publish(coord)
    production = deepcopy(coord.data)
    generation = coord._last_result
    coord._build_learner_hooks = lambda *a, **k: pytest.fail('must reuse published hooks')
    await coord._snapshot_issued(DAY)
    assert coord.data == production and coord._last_result is generation
    saved = deepcopy(coord._store.issued)
    reply = service(coord)
    trial = reply['shadow_trial']
    assert 'identity' not in trial and 'shadow_trial' not in service(coord, False)
    assert trial['basis'] == 'DC'
    assert all(len(trial['hourly_wh'][m]) == 24 for m in ['M4', 'M8'])
    await coord._snapshot_issued(DAY)
    assert coord._store.issued == saved
    assert _shadow_trial.summary(coord)['pair_production_day']['n'] == 0
    actual = measured(coord)
    _shadow_trial.assess(coord, DAY)
    _shadow_trial.assess(coord, DAY)
    report = (await diagnostics.async_get_config_entry_diagnostics(coord.hass, coord.entry))['shadow_trial']
    assert report['archived_days'] == 1
    assert report['pair_hourly_10_14']['n'] == 4
    assert report['pair_hourly_10_14']['production_mae_wh'] == 0
    assert report['pair_hourly_10_14']['candidate_mae_wh'] > 0
    assert service(coord)['shadow_trial'] == trial
    assert report['hourly']['M4']['n'] == len(actual['M4'])
    del coord._store.hourly_actuals[ISO]['M4'][NOW.replace(hour=11, minute=0).isoformat()]
    _shadow_trial.assess(coord, DAY)
    assert _shadow_trial.summary(coord)['pair_hourly_10_14']['n'] == 3
    assert _shadow_trial.summary(coord)['pair_production_day']['n'] == 0


@pytest.mark.parametrize('reason', ['disabled', 'late', 'different_generation', 'executor'])
async def test_production_survives_without_candidate(coord, monkeypatch, reason):
    await publish(coord)
    if reason == 'disabled':
        coord._scoreboard_enabled = False
    if reason == 'late':
        monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW.replace(hour=9))
    if reason == 'different_generation':
        coord._generation = None
    if reason == 'executor':
        def broken(*args):
            raise RuntimeError('trial unavailable')
        monkeypatch.setattr(_shadow_trial.shadow_trial, 'calculate_curves', broken)
    await coord._snapshot_issued(DAY)
    assert 'shadow_trial' not in service(coord)
    assert service(coord)['available']


async def test_existing_scores_rejected_on_changed_or_late_evidence(coord):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    measured(coord)
    _shadow_trial.assess(coord, DAY)
    assert _shadow_trial.summary(coord)['hourly']['M8']['n'] > 0
    coord._store.record_late_issued(ISO, NOW.isoformat())
    _shadow_trial.assess(coord, DAY)
    assert _shadow_trial.summary(coord)['hourly']['M8']['n'] == 0
    coord._site = replace(coord._site, latitude=coord._site.latitude + 1)
    assert _shadow_trial.summary(coord) is None


async def test_later_candidate_loses_eligibility_even_after_meter_revision(coord, monkeypatch):
    await publish(coord)
    # First production evidence at 02:00 came after the main issue at 01:25,
    # but before the comparison was ready at 02:01.
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW.replace(hour=2, minute=1))
    await coord._snapshot_issued(DAY)
    measured(coord)
    early = NOW.replace(hour=2, minute=0).isoformat()
    coord._store.hourly_actuals[ISO]['M4'][early] = 0.1
    _shadow_trial.assess(coord, DAY)
    coord._store.hourly_actuals[ISO]['M4'][early] = 0
    _shadow_trial.assess(coord, DAY)
    assert _shadow_trial.summary(coord)['hourly']['M4']['n'] == 0
    assert coord._store.confirmed_late_issued(ISO) is None


async def test_automatic_nightly_capture_then_recorder_pair_and_restart(coord, monkeypatch):
    await publish(coord)
    coord._catchup_days = lambda last: [] if last < DAY else [DAY]
    await coord._async_nightly_job(now=NOW)
    raw = coord._store.get_issued(ISO)
    original = deepcopy(raw['shadow_trial']['forecast'])
    assert 'evidence' not in raw['shadow_trial']
    observed = {m: dict(v['corrected_wh']) for m, v in raw['per_plane'].items()}

    async def read(day):
        assert day == DAY
        return {m: sum(curve.values()) for m, curve in observed.items()}, observed

    coord._read_actuals_safe = read
    tomorrow = NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, 'utcnow', lambda: tomorrow)
    coord.data = None
    await coord._async_nightly_job(now=tomorrow)
    evidence = coord._store.get_issued(ISO)['shadow_trial']['evidence']
    assert set(evidence) == {'M4', 'M8', 'pair_hourly_10_14', 'pair_production_day'}
    for stats in evidence.values():
        assert set(stats) == {'n', 'production_abs_error_wh', 'candidate_abs_error_wh'}
        assert stats['production_abs_error_wh'] == 0
        assert all(type(value) in (int, float) for value in stats.values())
    del coord._store.hourly_actuals[ISO]  # The 14-day hourly ring has expired.
    restored = _make_coordinator(coord._store)
    restored._site = coord._site
    summary = _shadow_trial.summary(restored)
    assert summary['pair_hourly_10_14']['n'] == 4
    assert summary['pair_production_day']['n'] == 1
    assert summary['pair_production_day']['production_mae_wh'] == 0
    assert restored._store.get_issued(ISO)['shadow_trial']['forecast'] == original


async def test_archive_weights_samples_and_rejects_invalid_sums(coord, monkeypatch):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    measured(coord)
    _shadow_trial.assess(coord, DAY)

    tomorrow = NOW + timedelta(days=1)
    monkeypatch.setattr(dt_util, 'utcnow', lambda: tomorrow)
    await publish(coord, tomorrow)
    await coord._snapshot_issued(tomorrow.date())
    iso = tomorrow.date().isoformat()
    measured(coord, iso)
    revised = coord._store.hourly_actuals[iso]['M4']
    del revised[tomorrow.replace(hour=11, minute=0).isoformat()]
    for hour in (10, 12, 13):
        revised[tomorrow.replace(hour=hour, minute=0).isoformat()] += 7
    _shadow_trial.assess(coord, tomorrow.date())
    _shadow_trial.assess(coord, tomorrow.date())

    report = _shadow_trial.summary(coord)
    assert report['paired_days'] == 2
    assert report['pair_production_day']['n'] == 1
    window = report['pair_hourly_10_14']
    assert window['n'] == 7
    assert window['production_mae_wh'] == 3  # (4 * 0 + 3 * 7) / 7

    stats = coord._store.get_issued(iso)['shadow_trial']['evidence']['M4']
    for invalid in (float('nan'), float('inf'), -1, True):
        stats['candidate_abs_error_wh'] = invalid
        report = _shadow_trial.summary(coord)
        assert report['paired_days'] == 1
        assert report['pair_hourly_10_14']['n'] == 4


async def test_no_private_payload_or_broken_curve_is_exported(coord):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    trial = coord._store.get_issued(ISO)['shadow_trial']
    trial['forecast']['M4'][NOW.replace(minute=0).isoformat()] = True
    assert 'shadow_trial' not in service(coord)
    assert _shadow_trial.summary(coord) is None


async def test_quarter_archive_is_the_published_dc_curve_and_new_trial_only(coord):
    await publish(coord)
    generation = coord._last_result
    await coord._snapshot_issued(DAY)
    response = service(coord)['shadow_trial']
    quarters = response['quarter_hourly_wh']
    assert quarters['integration_version'] == coord.data['provenance']['integration_version']
    assert 'dc_bindings_sha256' not in quarters
    for plane in generation.plane_results:
        module = plane.name
        assert quarters['production'][module] == {
            slot.isoformat(): watts / 4
            for slot, watts in zip(generation.slot_starts, plane.watts, strict=True)
        }
        for key, hourly in response['hourly_wh'][module].items():
            hour = datetime.fromisoformat(key)
            assert hourly == round(sum(
                quarters['candidate'][module][hour.replace(minute=minute).isoformat()]
                for minute in (0, 15, 30, 45)
            ), 2)

    trial = coord._store.get_issued(ISO)['shadow_trial']
    trial.pop('phase_forecast')  # Prior archived format remains eligible for hourly evidence.
    measured(coord)
    _shadow_trial.assess(coord, DAY, five_minute={})
    assert 'quarter_hourly_wh' not in service(coord)['shadow_trial']
    assert _shadow_trial.summary(coord)['hourly']['M4']['n'] > 0
    assert 'wall_phases' not in _shadow_trial.summary(coord)


async def test_wall_phase_scores_full_common_quarters_independently_and_revises(coord, monkeypatch):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW + timedelta(days=1))
    quarters = service(coord)['shadow_trial']['quarter_hourly_wh']
    key = next(key for key, phase in quarters['phase_by_slot'].items()
               if phase == 'before' and quarters['production']['M4'][key] > 1)
    stamp = datetime.fromisoformat(key)
    hour = stamp.replace(minute=0)
    five_minute = {}
    for module, delta in [('M4', -1), ('M8', 1)]:
        watts = 4 * (quarters['production'][module][key] + delta)
        five_minute[module] = {hour: {
            minute: (watts, watts) for minute in range(stamp.minute, stamp.minute + 15, 5)
        }}

    saved = deepcopy(coord._store.issued)
    review = _shadow_trial.phase_review(coord, DAY, five_minute)
    assert coord._store.issued == saved
    assert review['phases']['before']['n'] == 1
    _shadow_trial.assess(coord, DAY, five_minute=five_minute)
    report = _shadow_trial.summary(coord)
    assert report['hourly']['M4']['n'] == report['pair_production_day']['n'] == 0
    phase = report['wall_phases']['by_integration_version'][quarters['integration_version']]['before']
    assert phase['planned'] == phase['assessed_slots'] > phase['n'] == 1
    assert phase['errors']['M4']['production_bias_wh'] == 1
    assert phase['errors']['M8']['production_bias_wh'] == -1
    assert phase['errors']['pair']['production_mae_wh'] == 0
    assert phase['missing_or_invalid']['both'] == phase['planned'] - 1

    _shadow_trial.assess(coord, DAY)
    assert _shadow_trial.summary(coord) == report

    del five_minute['M8'][hour][stamp.minute]  # Expired Recorder history.
    _shadow_trial.assess(coord, DAY, five_minute=five_minute)
    assert _shadow_trial.summary(coord) == report

    five_minute['M8'][hour][stamp.minute] = None  # Invalid/duplicate Recorder statistic.
    _shadow_trial.assess(coord, DAY, five_minute=five_minute)
    report = _shadow_trial.summary(coord)
    retained = report['wall_phases']['days'][ISO]['phases']['before']
    assert retained['n'] == 0 and retained['missing_or_invalid']['M8'] == 1
    revised = _shadow_trial.phase_review(coord, DAY, five_minute)['phases']['before']
    assert revised['n'] == 0
    assert revised['missing_or_invalid']['M8'] == 1
    _shadow_trial.assess(coord, DAY, five_minute={})
    assert _shadow_trial.summary(coord) == report

    _shadow_trial.assess(coord, DAY, five_minute={}, collapse=True)
    assert _shadow_trial.summary(coord)['wall_phases']['days'][ISO]['status'] == 'collapse_day'
    assert service(coord)['shadow_trial']['quarter_hourly_wh'] == quarters


async def test_quarter_evidence_checks_date_meter_binding_and_permanent_lateness(coord, monkeypatch):
    companion = PlaneConfig('M6', 205, 65, 430, actual_entity='sensor.m6')
    coord._site = replace(coord._site, planes=(*coord._site.planes, companion))
    await publish(coord)
    await coord._snapshot_issued(DAY)
    earlier = NOW.replace(minute=0)
    five_minute = {'M6': {earlier: {10: (12.0, 12.0)}}}  # An incomplete sample on a companion port is enough.
    assert _shadow_trial.phase_review(coord, DAY, five_minute) is None
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW + timedelta(days=1))
    raw = coord._store.get_issued(ISO)
    archive = raw['shadow_trial']['phase_forecast']
    source = archive.pop('dc_bindings_sha256')
    assert _shadow_trial.phase_review(coord, DAY, five_minute) is None
    archive['dc_bindings_sha256'] = source

    measured(coord)
    _shadow_trial.assess(coord, DAY, five_minute=five_minute)
    _shadow_trial.assess(coord, DAY, five_minute={}, collapse=True)
    report = _shadow_trial.summary(coord)
    assert report['hourly']['M4']['n'] > 0
    assert report['wall_phases']['days'][ISO]['status'] == 'late'
    assert report['wall_phases']['excluded_days'] == {'late': 1}


async def test_operating_window_uses_quarters_outside_the_azimuth_plan_and_aligned_energy(coord, monkeypatch):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW + timedelta(days=1))
    quarters = service(coord)['shadow_trial']['quarter_hourly_wh']
    first = NOW.replace(hour=3, minute=0)
    second = first + timedelta(minutes=15)
    assert all(stamp.isoformat() not in quarters['phase_by_slot'] for stamp in (first, second))
    assert quarters['production']['M4'][first.isoformat()] == 0
    assert quarters['candidate']['M8'][first.isoformat()] == 0
    buckets = {
        'M4': {first: {0: (4.0, 4.0), 5: (8.0, 8.0), 10: (12.0, 12.0),
                      15: (80.0, 80.0), 20: (80.0, 80.0), 25: (80.0, 80.0)}},
        'M8': {first: {0: (12.0, 12.0), 5: (12.0, 12.0), 10: (12.0, 12.0),
                      15: (80.0, 80.0), 20: (80.0, 80.0)}},
    }

    _shadow_trial.assess(coord, DAY, five_minute=buckets)
    report = _shadow_trial.summary(coord)['wall_phases']
    window = report['days'][ISO]['operating_window']
    assert window['matched_slots_utc'] == [first.isoformat()]
    assert window['first_slot_utc'] == NOW.replace(minute=30).isoformat()
    assert window['n'] == 1
    assert window['missing_or_invalid']['M8'] == 1
    assert window['energy_wh'] == {
        'M4': {'observed': 2, 'production': 0, 'candidate': 0},
        'M8': {'observed': 3, 'production': 0, 'candidate': 0},
        'pair': {'observed': 5, 'production': 0, 'candidate': 0},
    }
    aggregate = report['operating_window_by_integration_version'][quarters['integration_version']]
    assert aggregate['errors']['pair'] == {
        'production_mae_wh': 5, 'candidate_mae_wh': 5,
        'production_bias_wh': -5, 'candidate_bias_wh': -5,
    }
    assert aggregate['energy_wh'] == window['energy_wh']
    assert all(phase['n'] == 0 for phase in report['days'][ISO]['phases'].values())

    buckets['M8'][first][25] = (80.0, 80.0)
    _shadow_trial.assess(coord, DAY, five_minute=buckets)
    revised = _shadow_trial.summary(coord)['wall_phases']['days'][ISO]['operating_window']
    assert revised['matched_slots_utc'] == [first.isoformat(), second.isoformat()]
    assert revised['energy_wh']['pair']['observed'] == 45
    assert revised['mae_and_bias_wh']['pair']['production_mae_wh'] == 22.5


async def test_disjoint_module_quarters_are_not_zero_error_pairs(coord, monkeypatch):
    await publish(coord)
    await coord._snapshot_issued(DAY)
    monkeypatch.setattr(dt_util, 'utcnow', lambda: NOW + timedelta(days=1))
    hour = NOW.replace(hour=3, minute=0)
    # Both meters reported a real zero, but never in the same quarter.
    buckets = {
        module: {hour: {minute: (0.0, 0.0) for minute in minutes}}
        for module, minutes in [('M4', (0, 5, 10)), ('M8', (15, 20, 25))]
    }
    _shadow_trial.assess(coord, DAY, five_minute=buckets)
    report = _shadow_trial.summary(coord)['wall_phases']
    window = report['days'][ISO]['operating_window']
    assert window['matched_slots_utc'] == []
    assert window['n'] == 0
    for group in ('M4', 'M8', 'pair'):
        assert window['energy_wh'][group] == dict(observed=None, production=None, candidate=None)
        assert window['mae_and_bias_wh'][group] == dict(
            production_mae_wh=None, candidate_mae_wh=None,
            production_bias_wh=None, candidate_bias_wh=None,
        )
