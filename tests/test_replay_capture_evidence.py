"""Plan completeness and prediction inputs remain independent of target outcomes."""
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from scripts.validation.learning_replay import LearnerVariant, replay
from scripts.validation.replay_benchmark import compare


def test_generic_plan_needs_every_paired_target_on_thirty_local_days():
    records, planned = [], []
    for offset in range(30):
        day = datetime(2026, 9, 3, 10, tzinfo=UTC) + timedelta(days=offset)
        issue = (day - timedelta(hours=9)).isoformat()
        for hour in range(2):
            start = (day + timedelta(hours=hour)).isoformat()
            end = (day + timedelta(hours=hour+1)).isoformat()
            target = dict(target_start=start, target_end=end)
            planned.append(target)
            records.append(dict(target, issued_at=issue, available_at=issue,
                                actual_available_at=end, actual_wh=100,
                                forecasts={'raw': 120, 'served': 110},
                                regime={'forecast_weather': 'mixed'},
                                intervals={'served': [80, 110, 125]}))
    bundle = dict(schema_version=1, basis='DC', timezone='UTC', planned_targets=planned,
                  development_end='2026-09-01', selection_end='2026-09-02', models=['raw', 'served'])
    observed_half = [dict(row, actual_wh=None) if i % 2 else row for i, row in enumerate(records)]
    for partial in (dict(bundle, records=observed_half), dict(bundle, records=records[::2])):
        report = compare(partial)
        decision = report['test_comparisons']['served']
        assert decision['status'] == 'insufficient_planned_coverage'
        assert decision['distinct_local_days'] == 0
        assert decision['gain_ci95_wh'] is None
        assert report['splits']['test']['served']['n'] == 30

    complete = compare(dict(bundle, records=records))
    decision = complete['test_comparisons']['served']
    assert decision['status'] == 'promising_requires_regime_review'
    assert decision['distinct_local_days'] == 30
    assert decision['gain_ci95_wh'] == [10, 10]
    evidence = complete['test_comparison_evidence']
    assert evidence['models']['served']['bias_wh'] == 10
    assert evidence['models']['served']['wape'] == .1
    assert evidence['models']['served']['intervals']['mean_width_wh'] == 45
    assert evidence['models']['served']['intervals']['coverage'] == 1
    assert evidence['strata']['forecast_weather']['mixed']['served']['n'] == 60

    # Equal aggregate availability can conceal a candidate-only outage.
    next_day = datetime.fromisoformat(records[-1]['target_start']) + timedelta(days=1, hours=-1)
    next_issue = (next_day - timedelta(hours=9)).isoformat()
    extra = []
    for i, model in enumerate(('raw', 'served')):
        start = next_day + timedelta(hours=i)
        end = (start + timedelta(hours=1)).isoformat()
        target = dict(target_start=start.isoformat(), target_end=end)
        planned.append(target)
        extra.append(dict(target, issued_at=next_issue, available_at=next_issue,
                          actual_available_at=end, actual_wh=None, forecasts={model: 110}))
    report = compare(dict(bundle, records=records + extra))
    assert report['test_comparison_evidence']['availability']['available_targets'] == {'raw': 61, 'served': 61}
    decision = report['test_comparisons']['served']
    assert decision['complete_planned_days'] == 30
    assert decision['status'] == 'availability_regression'

    del bundle['planned_targets']
    assert compare(dict(bundle, records=records))['test_comparisons']['served']['status'] == 'insufficient_planned_coverage'


@pytest.mark.parametrize('declare_periods', [False, True])
def test_generic_plan_counts_entirely_uncaptured_issue_periods(declare_periods):
    records, planned = [], []
    for day in range(31):
        begin = datetime(2026, 9, 3, 12, tzinfo=UTC) + timedelta(days=day)
        end = (begin + timedelta(hours=1)).isoformat()
        target = dict(target_start=begin.isoformat(), target_end=end)
        planned.append(dict(target, issue_periods=['previous_evening', 'intraday']) if declare_periods else target)
        for lead in (17, .25) if day == 30 and not declare_periods else (17,):
            issue = (begin - timedelta(hours=lead)).isoformat()
            records.append(dict(target, issued_at=issue, available_at=issue,
                                actual_available_at=end, actual_wh=100, forecasts={'raw': 50, 'served': 100}))
    report = compare(dict(schema_version=1, basis='DC', timezone='UTC', planned_targets=planned,
                          development_end='2026-09-01', selection_end='2026-09-02',
                          models=['raw', 'served'], records=records))
    decision = report['test_comparisons']['served']
    assert decision['status'] == 'insufficient_planned_coverage'
    paired_days = 0 if declare_periods else 1
    assert decision['complete_planned_days'] == paired_days
    assert report['capture_plan']['test']['intraday'] == dict(planned_targets=31, captured_targets=paired_days,
                                                              paired_targets=paired_days,
                                                              complete_planned_days=paired_days)
    phases, = report['phase_comparisons']['test']
    assert phases['planned_targets'] == 31
    assert phases['paired_targets'] == paired_days


def test_declared_issue_plan_ignores_outside_phases_and_keeps_late_targets():
    planned, records = [], []
    for day in range(30):
        begin = datetime(2026, 9, 3, 12, tzinfo=UTC) + timedelta(days=day)
        end = (begin + timedelta(hours=1)).isoformat()
        target = dict(target_start=begin.isoformat(), target_end=end)
        planned.append(dict(target, issue_periods=['intraday']))
        # A previous-evening curve is outside the plan. The intraday capture
        # on the first day came after start and cannot fill the planned target.
        for issue in (begin - timedelta(hours=17), begin + timedelta(minutes=5 if day == 0 else -5)):
            records.append(dict(target, issued_at=issue.isoformat(), available_at=issue.isoformat(),
                                actual_available_at=end, actual_wh=100, forecasts={'raw': 50, 'served': 100}))
    bundle = dict(schema_version=1, basis='DC', timezone='UTC', planned_targets=planned,
                  development_end='2026-09-01', selection_end='2026-09-02', models=['raw', 'served'], records=records)
    declared = compare(bundle)
    assert declared['test_comparisons']['served']['status'] == 'insufficient_planned_coverage'
    assert declared['omitted']['target_not_fully_future'] == 1
    assert declared['capture_plan']['test'] == {
        'intraday': dict(planned_targets=30, captured_targets=29, paired_targets=29, complete_planned_days=29),
    }
    assert declared['phase_comparisons']['test'] == []
    # Here neither the phase nor its one delayed target has explicit metadata.
    # Its missing forecast is still part of the planned availability denominator.
    del bundle['planned_targets']
    inferred = compare(bundle)['test_comparison_evidence']['availability']
    assert inferred['planned_phase_targets'] == 60
    assert inferred['available_targets'] == {'raw': 59, 'served': 59}


@pytest.mark.parametrize('periods', [None, [], 'intraday', [1], ['typo'], ['earlier', 'earlier'], ['intraday']])
def test_declared_plan_rejects_bad_issue_periods(periods):
    target = dict(target_start='2026-09-03T05:00Z', target_end='2026-09-03T06:00Z', issue_periods=periods)
    with pytest.raises(ValueError, match='planned issue periods'):
        compare(dict(schema_version=1, basis='DC', timezone='UTC', planned_targets=[target],
                     development_end='2026-09-01', selection_end='2026-09-02',
                     models=['raw', 'served'], records=[]))


def test_missing_phases_do_not_qualify_a_thirty_day_candidate():
    records = []
    missing = {p: [] for p in ('previous_evening', 'early_morning', 'intraday')}
    for offset in range(30):
        day = datetime(2026, 9, 3, 9, tzinfo=UTC) + timedelta(days=offset)
        for h in range(12):
            start = day + timedelta(hours=h)
            for phase in missing:
                if phase != 'intraday' or h != 0:
                    missing[phase].append(start.isoformat())
        issue = (day - timedelta(minutes=15)).isoformat()
        end = (day + timedelta(hours=1)).isoformat()
        records.append(dict(issued_at=issue, available_at=issue, target_start=day.isoformat(),
                            target_end=end, actual_available_at=end, actual_wh=120,
                            forecasts={'raw': 80, 'served': 120}))
    report = compare(dict(schema_version=1, basis='DC', timezone='UTC',
                          development_end='2026-09-01', selection_end='2026-09-02',
                          models=['raw', 'served'], records=records, missing_forecast_captures=missing))
    assert report['test_comparisons']['served']['status'] == 'insufficient_planned_coverage'
    scores = report['splits']['test']['served']
    assert (scores['planned_targets'], scores['captured_targets'], scores['n']) == (1080, 30, 30)
    assert scores['complete_calendar_day_totals']['n'] == 0
    counts = report['capture_plan']['test']
    assert sum(v['planned_targets'] for v in counts.values()) == 1080
    assert counts['previous_evening']['captured_targets'] == 0
    assert counts['intraday'] == dict(planned_targets=360, captured_targets=30,
                                     paired_targets=30, complete_planned_days=0)
    assert all(pair['planned_targets'] == 360 and pair['paired_targets'] == 0
               for pair in report['phase_comparisons']['test'])
    assert len(report['phase_comparisons']['test']) == 3


def test_generic_calendar_evidence_accepts_complete_local_dst_days():
    tz = ZoneInfo('Europe/Berlin')
    local = datetime(2026, 3, 10, tzinfo=tz)
    records = []
    for day in range(30):
        begin = (local + timedelta(days=day)).astimezone(UTC)
        end = (local + timedelta(days=day+1)).astimezone(UTC)
        issued = (begin - timedelta(hours=2)).isoformat()
        for i in range((end-begin) // timedelta(hours=1)):
            start = begin + timedelta(hours=i)
            target_end = (start + timedelta(hours=1)).isoformat()
            records.append(dict(issued_at=issued, available_at=issued, target_start=start.isoformat(),
                                target_end=target_end, actual_available_at=target_end, actual_wh=100,
                                forecasts={'raw': 120, 'served': 110}))
    report = compare(dict(schema_version=1, basis='DC', timezone=tz.key, records=records,
                          development_end='2026-03-08', selection_end='2026-03-09',
                          models=['raw', 'served']))
    assert report['test_comparison_evidence']['paired_targets'] == 719
    assert report['test_comparisons']['served']['complete_planned_days'] == 30
    assert report['test_comparisons']['served']['status'] == 'promising_requires_regime_review'


def test_variants_cannot_read_observations_or_evaluation_only_fields():
    start = '2026-09-03T12:00Z'
    row = dict(issued_at=start, target_start=start, target_end='2026-09-03T13:00Z',
               point_wh=90, regime={'forecast_weather': 'clear', 'observed_weather': 'fog'},
               missing_modules=['A'], actual_available_at='2026-09-03T13:05Z')
    def predict(state, issue):
        assert issue['regime'] == {'forecast_weather': 'clear'}
        assert 'actual_available_at' not in issue and 'missing_modules' not in issue
        return issue['point_wh']
    variant = LearnerVariant({}, start, predict, lambda state, label: state)
    result = replay([row], [], {'test': variant})['records'][0]
    assert result['regime']['observed_weather'] == 'fog' and result['forecasts']['test'] == 90


def test_missing_phases_cannot_reverse_the_decision_on_complete_test_days(tmp_path, monkeypatch):
    import json
    import sys

    from scripts.validation import replay_benchmark as benchmark

    records = []
    missing = {phase: [] for phase in ('previous_evening', 'early_morning', 'intraday')}
    for day in range(90):
        start = datetime(2026, 9, 3, 12, tzinfo=UTC) + timedelta(days=day)
        end = (start + timedelta(hours=1)).isoformat()
        for phase, lead in [('previous_evening', 17), ('early_morning', 9), ('intraday', .25)]:
            if day >= 30 and phase != 'intraday':
                missing[phase].append(start.isoformat())
                continue
            issue = (start - timedelta(hours=lead)).isoformat()
            values = {'raw': 110, 'served': 120} if day < 30 else {'raw': 400, 'served': 100}
            records.append(dict(issued_at=issue, available_at=issue, target_start=start.isoformat(),
                                target_end=end, actual_available_at=end, actual_wh=100, forecasts=values))
    bundle = dict(schema_version=1, basis='DC', timezone='UTC', models=['raw', 'served'],
                  development_end='2026-09-01', selection_end='2026-09-02', records=records,
                  missing_forecast_captures=missing)
    decision = compare(bundle)['test_comparisons']['served']
    assert decision['status'] == 'worse'
    assert decision['distinct_local_days'] == 30
    assert decision['gain_ci95_wh'] == [-10, -10]

    from hashlib import sha256
    contents = json.dumps(bundle).encode()
    (tmp_path / 'bundle.json').write_bytes(contents)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps(dict(input=dict(path='bundle.json', sha256=sha256(contents).hexdigest()),
                                       timezone='UTC', basis='DC', captured_at='2026-12-20T00:00Z',
                                       licence='synthetic', source_role='frozen_forecast_and_closed_actual')))
    report = tmp_path / 'report.md'
    monkeypatch.setattr(sys, 'argv', ['benchmark', str(manifest), '--report', str(report),
                                      '--output', str(tmp_path / 'result.json')])
    benchmark.main()
    assert '| test | previous_evening | 90 | 30 | 30 |' in report.read_text()
    assert '| test | intraday | 90 | 90 | 90 |' in report.read_text()
