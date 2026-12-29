#!/usr/bin/env python3
"""Check that targeted tests reject semantic mutations in a temporary copy."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = Path("custom_components/balcony_solar_forecast")
DEFAULT_JOBS = 2
MAX_JOBS = 8


class Mutation(NamedTuple):
    name: str
    file: str
    before: str
    after: str
    test: str


CASES = (
    Mutation(
        "group-clamp", "core/electrical.py",
        "if total <= limit or total <= 0.0:",
        "if total > limit or total <= 0.0:",
        "tests/core/test_electrical.py::test_clamp_two_430w_modules_cannot_exceed_800",
    ),
    Mutation(
        "stale-label", "_glue_util.py",
        "if age > LABEL_FROZEN_STALE_SECONDS:",
        "if age < 0:",
        "tests/test_coordinator_learning.py::test_usable_power_rejects_frozen_stale_sensor",
    ),
    Mutation(
        "catchup-gap", "_nightly.py",
        "return [latest - timedelta(days=offset)\n"
        "            for offset in reversed(range(NIGHTLY_CATCHUP_MAX_DAYS))]",
        "return [latest]",
        "tests/test_review_orchestration.py::test_nightly_retries_older_gap_after_newer_actuals_were_recorded",
    ),
    Mutation(
        "recorder-dimension", "_actuals.py",
        '        elif (entry[1].get("unit_class") not in (None, PowerConverter.UNIT_CLASS)\n'
        '              or entry[1].get("unit_of_measurement") not in PowerConverter.VALID_UNITS):\n'
        '            reason = "not_power"\n',
        "",
        "tests/test_mutation_contracts.py::test_recorder_power_query_excludes_foreign_dimensions",
    ),
    Mutation(
        "import-schema", "_store_bootstrap.py",
        "if type(schema) is not int or schema != BOOTSTRAP_SCHEMA_VERSION:",
        "if type(schema) is not int:",
        "tests/test_store_v2.py::test_bootstrap_rejects_wrong_schema",
    ),
    Mutation(
        "issue-time-grid", "_scoreboard_glue.py",
        "return start <= first < edge_end and not (first - start) % timedelta(minutes=SLOT_MINUTES)",
        "return start <= first < edge_end",
        "tests/test_review_issue_history.py::test_issued_leading_edge_requires_evidence_before_first_score[off_grid]",
    ),
    Mutation(
        "learner-admin", "_services.py",
        "async_register_admin_service(\n            hass,\n            DOMAIN,\n            SERVICE_ROLLBACK_LEARNERS,",
        "hass.services.async_register(\n            DOMAIN,\n            SERVICE_ROLLBACK_LEARNERS,",
        "tests/test_review_ha_persistence.py::test_dashboard_service_registers_through_ha_admin_helper",
    ),
    Mutation(
        "seasonal-requires-leafed", "_site_validation.py",
        'if seasonal and tau is None:',
        'if seasonal and tau is None and key != CONF_HZ_TAU_LEAFED:',
        "tests/test_data_boundaries.py::test_seasonal_horizon_requires_leafed_tau_even_with_zero_bare_tau",
    ),
    Mutation(
        "editor-bool-is-not-wattage", "_site_validation.py",
        'if type(raw) not in (int, float) or not low <= raw <= high:',
        'if not isinstance(raw, (int, float)) or not low <= raw <= high:',
        "tests/test_data_boundaries.py::test_advanced_editor_rejects_boolean_wp_before_conversion",
    ),
    Mutation(
        "cloud-energy-first-tie", "core/learning_inputs.py",
        'classes = {h: max(w, key=w.__getitem__) for h, w in weights.items()}',
        'classes = {h: max(reversed(w), key=w.__getitem__) for h, w in weights.items()}',
        "tests/test_data_boundaries.py::test_hourly_diagnostics_choose_energy_and_keep_first_class_on_tie",
    ),
    Mutation(
        "zero-band-keeps-source", "_sensor_forecast.py",
        'if self.native_value is None:',
        'if not self.native_value:',
        "tests/test_data_boundaries.py::test_p10_band_source_tracks_authoritative_value_even_at_zero",
    ),
    Mutation(
        "legacy-comparison-keeps-newest", "_store_state.py",
        'return _trim_ring(out, _ACTUALS_RING_DAYS)',
        'return {day: out[day] for day in sorted(out)[:_ACTUALS_RING_DAYS]}',
        "tests/test_data_boundaries.py::test_legacy_comparison_ring_retains_latest_valid_days",
    ),
    Mutation(
        "intraday-sample-ratio-cap", "core/bias.py",
        'ratio = min(m_kc / f_kc, INTRADAY_SCALAR_MAX)',
        'ratio = m_kc / f_kc',
        "tests/test_learning_boundaries.py::test_intraday_meter_spike_matches_sample_at_upper_ratio_limit",
    ),
    Mutation(
        "eta-group-headroom-equality", "_nightly.py",
        'if eta * group_dc >= (',
        'if eta * group_dc > (',
        "tests/test_learning_boundaries.py::test_eta_calibration_checks_each_inverter_at_its_clip_threshold[400.0-0]",
    ),
    Mutation(
        "daylight-coverage-counts-night", "_actuals.py",
        'len(observed & expected_daylight_hour_keys)',
        'len(observed)',
        "tests/test_learning_boundaries.py::test_night_hours_cannot_replace_one_missing_daylight_hour",
    ),
    Mutation(
        "drift-reseed-unsets-disable", "core/config_fingerprint.py",
        'fast_loss_streak=0, loss_evidence={}, collapse_frozen_date=None, version=2,',
        'fast_loss_streak=0, loss_evidence={}, collapse_frozen_date=None, version=2, slow_disabled=False,',
        "tests/test_learning_boundaries.py::test_new_config_fingerprint_resets_comparison_evidence_only",
    ),
    Mutation(
        "dc-p90-uses-ac-series", "_forecast_payload.py",
        'p90w = result.p90_watts',
        'p90w = result.ac_p90_watts',
        "tests/test_learning_boundaries.py::test_changing_only_ac_band_output_preserves_dc_band_payload",
    ),
    Mutation(
        "fixed-cell-zero-ross", "core/electrical.py",
        'ross_coeff if ross_coeff is not None else ROSS_COEFF',
        'ross_coeff or ROSS_COEFF',
        "tests/core/test_electrical.py::test_fixed_cell_temperature_preserves_exact_stc_proportions",
    ),
    Mutation(
        "correct-before-clip", "core/engine.py",
        'correction = electrical.correct_groups(cor_clamped, groups, factor=factor)',
        'correction = electrical.correct_groups(cor_unclamped, groups, factor=factor)',
        "tests/core/test_engine_clamp.py::TestFactorAtOrBelowOne::test_down_factor_is_bit_exact_clamped_times_factor",
    ),
    Mutation(
        "empty-pair-energy", "core/shadow_trial_phases.py",
        'value if row["n"] else None',
        'value if row["n"] else 0',
        "tests/test_parallel_forecast.py::test_disjoint_module_quarters_are_not_zero_error_pairs",
    ),
    Mutation(
        "missing-reference-mae", "core/scoreboard.py",
        '"model_mae_wh": _mean(model_errors),',
        '"model_mae_wh": _mean(model_errors) or 0,',
        "tests/test_ac_score.py::test_ac_reference_distinguishes_no_pair_from_perfect_zero_across_leap_day",
    ),
    Mutation(
        "shade-threshold-equality", "core/shadeprofile.py",
        'if tau < tau_threshold:',
        'if tau <= tau_threshold:',
        "tests/core/test_shadeprofile.py::test_transmission_at_threshold_is_clear_until_strictly_exceeded",
    ),
    Mutation(
        "compensating-poa-components", "core/transpose.py",
        '"beam": beam,\n        "circumsolar": circumsolar,\n        "isotropic": isotropic,',
        '"beam": isotropic,\n        "circumsolar": circumsolar,\n        "isotropic": beam,',
        "tests/core/test_golden.py::test_pvlib_components_cannot_compensate_each_other",
    ),
    Mutation(
        "cloud-layer-loss", "core/bias.py",
        'mid = float(cloud_mid) if _is_finite(cloud_mid) else 0.0',
        'mid = float(cloud_mid) if _is_finite(cloud_low) else 0.0',
        "tests/core/test_bias.py::test_missing_cloud_layer_keeps_other_layers_and_real_fog",
    ),
    Mutation(
        "zero-temperature", "fetcher.py",
        'temp_c=_to_float(temp[i]),',
        'temp_c=_to_float(temp[i]) or None,',
        "tests/test_fetcher_shapes.py::test_structural_coverage_is_distinct_from_usable_weather",
    ),
    Mutation(
        "hourly-grid-gap", "fetcher.py",
        '_regular_times(hourly["time"], timedelta(hours=1))',
        'tuple(_parse_time(t) for t in hourly["time"])',
        "tests/test_review_weather.py::test_invalid_time_axis_never_replaces_last_good_weather[hourly-gap]",
    ),
    Mutation(
        "premature-retry-stop", "fetcher.py",
        "if not err.retryable or attempt == MAX_TRIES:",
        "if not err.retryable or attempt == MAX_TRIES - 1:",
        "tests/test_fetcher_retry.py::test_retry_limit_is_inclusive[exhausted]",
    ),
    Mutation(
        "ac-conversion-efficiency", "core/electrical.py",
        "scale_ac = eta * scale_dc",
        "scale_ac = scale_dc",
        "tests/core/test_engine_ac.py::TestAcUnclipped::test_ac_is_eta_times_dc_everywhere_below_the_limit",
    ),
    Mutation(
        "dc-clip-uses-ac-limit", "core/electrical.py",
        "clip_point = group.ac_limit_w / eta",
        "clip_point = group.ac_limit_w",
        "tests/core/test_engine_ac.py::TestAcClipped::test_clipped_ac_equals_limit_and_dc_uses_physical_clip",
    ),
    Mutation(
        "ac-band-exceeds-ceiling", "core/engine.py",
        "min(w, ac_slot_ceilings[i]) for i, w in enumerate(ac_p90_w)",
        "w for w in ac_p90_w",
        "tests/core/test_engine_ac.py::TestAcBands::test_ac_p90_watts_capped_at_ac_ceiling",
    ),
    Mutation(
        "weak-signal-full-strength", "core/bias.py",
        "INTRADAY_LOW_LIGHT_STRENGTH * (robust_ratio - INTRADAY_NEUTRAL)",
        "robust_ratio - INTRADAY_NEUTRAL",
        "tests/core/test_winter_intraday.py::test_sustained_low_power_corrects_conservatively[20.0-10.0-1.5]",
    ),
    Mutation(
        "weak-signal-use-maximum", "core/bias.py",
        "_clamp(median(ratios), INTRADAY_SCALAR_MIN, INTRADAY_SCALAR_MAX)",
        "_clamp(max(ratios), INTRADAY_SCALAR_MIN, INTRADAY_SCALAR_MAX)",
        "tests/core/test_winter_intraday.py::test_lone_meter_spike_cannot_set_the_weak_signal_strength",
    ),
    Mutation(
        "weak-signal-conflicting-ratios", "core/bias.py",
        "if max(above, below) < INTRADAY_LOW_LIGHT_MIN_AGREEMENT * slots_needed:",
        "if max(above, below) == 0:",
        "tests/core/test_winter_intraday.py::test_conflicting_weak_ratios_remain_neutral",
    ),
    Mutation(
        "weak-signal-expired-window", "core/bias.py",
        "if last_slot < now_slot - 1:",
        "if last_slot < now_slot - 2:",
        "tests/core/test_winter_intraday.py::test_neutral_without_recent_continuous_measured_signal[measurements3]",
    ),
    Mutation(
        "weak-signal-denominator-at-floor", "core/bias.py",
        "if float(modeled_wh) <= INTRADAY_MIN_MODELED_WH:",
        "if float(modeled_wh) < INTRADAY_MIN_MODELED_WH:",
        "tests/core/test_winter_intraday.py::test_low_light_rejects_a_modeled_denominator_at_the_minimum",
    ),
    Mutation(
        "weak-signal-half-regular", "core/bias.py",
        "if weak_slots <= slots_needed // 2:",
        "if weak_slots < slots_needed // 2:",
        "tests/core/test_winter_intraday.py::test_low_light_does_not_bridge_a_window_with_half_regular_power",
    ),
    Mutation(
        "intraday-future-label", "core/bias.py",
        "if age_min < 0.0 or age_min > INTRADAY_TRAILING_WINDOW_MINUTES:",
        "if age_min > INTRADAY_TRAILING_WINDOW_MINUTES:",
        "tests/core/test_bias.py::test_intraday_future_samples_dropped",
    ),
    Mutation(
        "duplicate-recorder-bin-keeps-value", "_actuals.py",
        "if (start.minute not in samples and low is not None and mean is not None",
        "if (low is not None and mean is not None",
        "tests/test_review_nightly_evidence.py::test_recorder_partial_or_duplicate_coverage_does_not_create_hour[13]",
    ),
    Mutation(
        "recorder-edge-ignores-maximum", "_actuals.py",
        "samples[start.minute] = min(max(mean, low), high), high",
        "samples[start.minute] = min(max(mean, low), high), mean",
        "tests/test_review_nightly_evidence.py::test_recorder_checks_all_bucket_extrema_including_day_edges[0-single_peak]",
    ),
    Mutation(
        "eta-calibration-folds-outliers", "core/inverter_cal.py",
        "if rf < INVERTER_CAL_MIN or rf > INVERTER_CAL_MAX:",
        "if rf < 0.0:",
        "tests/core/test_inverter_cal.py::TestUpdate::test_out_of_band_ratios_are_dropped_not_folded",
    ),
    Mutation(
        "eta-minimum-load-is-excluded", "core/inverter_cal.py",
        "dc < INVERTER_CAL_MIN_LOAD_W",
        "dc <= INVERTER_CAL_MIN_LOAD_W",
        "tests/core/test_inverter_cal.py::TestEligibleRatio::test_at_min_load_is_eligible",
    ),
    Mutation(
        "repeat-training-day", "_nightly.py",
        "    if coord._store.is_day_trained(iso):\n"
        "        _LOGGER.debug(\"Training for %s already recorded; skipping\", iso)\n"
        "        return\n",
        "",
        "tests/test_training_idempotence_rollback.py::test_train_and_guard_second_run_is_noop",
    ),
    Mutation(
        "consume-day-without-actuals", "core/training_plan.py",
        "context.has_issued and context.has_actuals,",
        "context.has_issued,",
        "tests/test_training_idempotence_rollback.py::test_day_without_actuals_is_retried_later",
    ),
    Mutation(
        "train-empirical-on-collapse", "core/training_plan.py",
        "TrainingPlan(True, not context.collapsed, not context.collapsed,",
        "TrainingPlan(True, not context.collapsed, True,",
        "tests/test_correction_stack_regressions.py::test_collapse_day_is_quarantined_from_quantiles_and_drift",
    ),
    Mutation(
        "auto-disable-loses-bias-rollback", "_nightly.py",
        "        coord._restore_layer_snapshot(LEARNER_LAYER_DAY_AHEAD, decision.day_ahead_start)\n",
        "",
        "tests/test_training_idempotence_rollback.py::test_auto_disable_restores_pre_streak_state",
    ),
    Mutation(
        "auto-disable-keeps-dependent-quantiles", "_nightly.py",
        "        coord._quantile_state = QuantileState()\n        coord._persist_quantile_state()",
        "        coord._persist_quantile_state()",
        "tests/test_correction_stack_regressions.py::test_auto_disable_invalidates_states_dependent_on_removed_layers",
    ),
    Mutation(
        "slow-disable-sticks-after-reenable", "core/learner_config.py",
        "drift = replace(drift, slow_disabled=False, slow_loss_streak=0)",
        "drift = replace(drift, slow_loss_streak=0)",
        "tests/test_nightly_guards.py::test_rebuild_learner_config_clears_slow_disable_on_reenable",
    ),
    Mutation(
        "intraday-ignores-shademap", "core/intraday.py",
        "(plane.slow_watts or plane.raw_watts or plane.watts)",
        "(plane.raw_watts or plane.slow_watts or plane.watts)",
        "tests/test_correction_stack_regressions.py::test_intraday_references_slow_only_curve_not_raw",
    ),
    Mutation(
        "train-on-old-model", "_nightly.py",
        "if not _issued_matches_learning_basis(coord, issued):\n            # Leave the date unconsumed.",
        "if not issued:\n            # Leave the date unconsumed.",
        "tests/test_nightly_issued_compatibility.py::test_nightly_catchup_uses_issued_compatibility_only_for_forecast_learners[changed_model]",
    ),
    Mutation(
        "quantile-training-keeps-old-bins", "core/quantiles.py",
        "_trim_ring(bins[key], cutoff=cutoff)",
        "_trim_ring(bins[key], cutoff=\"\")",
        "tests/core/test_correction_stack_regressions.py::test_quantile_training_expires_untouched_old_bins",
    ),
    Mutation(
        "quantile-one-day-counts-as-mature", "core/quantiles.py",
        "n < QUANTILE_MIN_SAMPLES or effective_days < QUANTILE_MIN_DAYS",
        "n < QUANTILE_MIN_SAMPLES",
        "tests/core/test_quantiles.py::TestDayGate::test_bursty_single_day_stays_collapsed",
    ),
    Mutation(
        "ensemble-narrows-trained-band", "core/ensembleband.py",
        "lo = min(learned.p10, f10)",
        "lo = max(learned.p10, f10)",
        "tests/core/test_ensembleband.py::test_fuse_never_narrows_when_ensemble_tighter",
    ),
    Mutation(
        "utc-hour-midpoint-at-start", "core/daylight.py",
        "cur+timedelta(minutes=30)",
        "cur",
        "tests/test_review_measurement_quality.py::test_half_hour_timezone_does_not_shift_recorder_solar_midpoints",
    ),
)


def mutate(source: str, case: Mutation) -> str:
    if not case.before or case.before == case.after:
        raise ValueError(f"{case.name}: mutation must change the source")
    if source.count(case.before) != 1:
        raise ValueError(f"{case.name}: expected a single mutation site in {case.file}")
    result = source.replace(case.before, case.after, 1)
    compile(result, case.file, "exec")
    return result


def run_tests(root: Path, targets: list[str], report: Path) -> subprocess.CompletedProcess[str]:
    report.unlink(missing_ok=True)
    return subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:homeassistant",
         *targets, "--tb=short", "-o", "junit_family=xunit2", "--junitxml", str(report)],
        cwd=root, text=True, capture_output=True,
        env={k: v for k, v in os.environ.items()
             if k not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD"}},
        timeout=120,
    )


def test_results(report: Path) -> list[ET.Element]:
    try:
        return ET.parse(report).findall(".//testcase")
    except (OSError, ET.ParseError):
        return []


def semantic_failure(results: list[ET.Element], target: str) -> bool:
    """Require the selected test's own assertion, never an exception in its subject."""
    if len(results) != 1:
        return False
    case, = results
    failure = case.find("failure")
    if failure is None or case.find("error") is not None or case.find("skipped") is not None:
        return False
    # --tb=short lists frames in call order. Match the innermost frame, not
    # arbitrary exception names in pytest's source excerpts.
    frames = re.findall(r"^(.+?\.py):\d+: in (\S+)", failure.text or "", re.M)
    file, *_, function = target.partition("[")[0].split("::")
    if not frames or (frames[-1][0].replace("\\", "/"), frames[-1][1]) != (file, function):
        return False
    return failure.get("message", "").startswith(("assert ", "AssertionError", "Failed: DID NOT RAISE "))


def case_groups(case: Mutation) -> set[str]:
    path = Path(case.file)
    return {path.stem, "core" if path.parts[0] == "core" else "ha"}


def unique_case_names(cases: tuple[Mutation, ...]) -> set[str]:
    names: set[str] = set()
    for case in cases:
        if case.name in names:
            raise ValueError(f"Duplicate mutation case name: {case.name}")
        names.add(case.name)
    return names


def select_cases(names: list[str], groups: list[str]) -> tuple[Mutation, ...]:
    unknown_names = set(names) - unique_case_names(CASES)
    unknown_groups = set(groups) - {group for case in CASES for group in case_groups(case)}
    if unknown_names or unknown_groups:
        raise ValueError(f"Unknown mutation cases {sorted(unknown_names)} or groups {sorted(unknown_groups)}")
    selected = CASES if not names and not groups else tuple(
        case for case in CASES if case.name in names or case_groups(case).intersection(groups)
    )
    if not selected:
        raise ValueError("No mutation cases selected")
    return selected


def junit_identity(target: str) -> tuple[str, str]:
    node, bracket, parameter = target.partition("[")
    file, *classes, test = node.split("::")
    return (".".join([file.removesuffix(".py").replace("/", "."), *classes]), test + bracket + parameter)


def result_identity(result: ET.Element) -> tuple[str, str]:
    return result.get("classname", ""), result.get("name", "")


def baseline_passed(results: list[ET.Element], targets: list[str]) -> bool:
    expected = sorted(junit_identity(target) for target in targets)
    outcomes = {"failure", "error", "skipped"}
    return (sorted(map(result_identity, results)) == expected
            and all(child.tag not in outcomes for result in results for child in result))


def run_case(snapshot: Path, work: Path, case: Mutation) -> tuple[bool, float, str]:
    started = perf_counter()
    try:
        # Every probe starts from the same pristine snapshot. Tests can create
        # caches or modify their copy without leaving state for another probe.
        with tempfile.TemporaryDirectory(dir=work, prefix="case-") as tmp:
            root = shutil.copytree(snapshot, Path(tmp) / "source")
            path = root / COMPONENT / case.file
            path.write_text(mutate(path.read_text(encoding="utf-8"), case), encoding="utf-8")
            report = Path(tmp) / "result.xml"
            result = run_tests(root, [case.test], report)
            results = test_results(report)
            if (result.returncode == 1
                    and [result_identity(item) for item in results] == [junit_identity(case.test)]
                    and semantic_failure(results, case.test)):
                return True, perf_counter() - started, f"Killed {case.name}: {case.test}"
            detail = (f"Mutation {case.name} survived or failed non-semantically:\n"
                      + result.stdout + result.stderr)
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError) as err:
        detail = f"Mutation {case.name} could not run: {err}"
    return False, perf_counter() - started, detail


def load_timings(path: Path) -> dict[str, float]:
    """Use measured case durations from a successful JSON report."""
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        print(f"Mutation timings unavailable ({path}): {err}", file=sys.stderr)
        return {}
    if not isinstance(summary, dict) or summary.get("success") is not True or not isinstance(summary.get("cases"), list):
        print(f"Mutation timings unavailable ({path}): expected a successful mutation report", file=sys.stderr)
        return {}

    timings = {}
    for row in summary["cases"]:
        if not isinstance(row, dict) or row.get("success") is not True:
            continue
        name, duration = row.get("name"), row.get("duration_seconds")
        if isinstance(name, str) and type(duration) in (float, int) and 0 < duration < math.inf:
            try:
                timings[name] = float(duration)
            except OverflowError:
                continue
    return timings


def run_cases(cases: tuple[Mutation, ...], jobs: int, timings: dict[str, float] | None = None) -> list[dict]:
    unique_case_names(cases)
    with tempfile.TemporaryDirectory(prefix="bsf-mutations-") as tmp:
        work = Path(tmp)
        snapshot = work / "snapshot"
        snapshot.mkdir()
        for name in ("custom_components", "tests", "scripts"):
            shutil.copytree(ROOT / name, snapshot / name,
                            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        shutil.copy2(ROOT / "pyproject.toml", snapshot / "pyproject.toml")
        baseline_root = shutil.copytree(snapshot, work / "baseline")
        targets = list(dict.fromkeys(case.test for case in cases))
        report = work / "baseline.xml"
        started = perf_counter()
        baseline = run_tests(baseline_root, targets, report)
        if baseline.returncode or not baseline_passed(test_results(report), targets):
            print("Mutation baseline failed:\n" + baseline.stdout + baseline.stderr, file=sys.stderr)
            return [{"name": case.name, "success": False, "duration_seconds": 0.0} for case in cases]
        print(f"Mutation baseline passed ({len(targets)} tests, {perf_counter() - started:.2f}s)", flush=True)

        # Submit expensive probes first to reduce the tail. Stable sorting keeps
        # ties and new cases in declaration order. Report in declaration order.
        schedule = sorted(cases, key=lambda case: (timings or {}).get(case.name, 0), reverse=True)
        with ThreadPoolExecutor(max_workers=min(jobs, len(cases))) as workers:
            futures = {case.name: workers.submit(run_case, snapshot, work, case) for case in schedule}
            outcomes = []
            for case in cases:
                success, elapsed, detail = futures[case.name].result()
                print(detail, file=sys.stdout if success else sys.stderr, flush=True)
                outcomes.append({"name": case.name, "success": success, "duration_seconds": elapsed})
            return outcomes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", default=[], help="Select a named case (repeatable)")
    parser.add_argument("--group", action="append", default=[], help="Select a file stem, core or ha (repeatable)")
    parser.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help=f"Parallel probes (1–{MAX_JOBS}, default {DEFAULT_JOBS})")
    parser.add_argument("--timings", type=Path, help="Prioritize longer probes using an earlier successful JSON report")
    parser.add_argument("--report", type=Path, help="Write a JSON summary")
    args = parser.parse_args(argv)
    started = perf_counter()
    outcomes = []
    try:
        cases = select_cases(args.case, args.group)
        if not 1 <= args.jobs <= MAX_JOBS:
            raise ValueError(f"--jobs must be between 1 and {MAX_JOBS}")
    except ValueError as err:
        print(err, file=sys.stderr)
    else:
        try:
            timings = load_timings(args.timings) if args.timings is not None else None
            outcomes = run_cases(cases, args.jobs, timings)
        except (OSError, subprocess.SubprocessError) as err:
            print(f"Mutation baseline could not run: {err}", file=sys.stderr)
            outcomes = [{"name": case.name, "success": False, "duration_seconds": 0.0} for case in cases]
    success = bool(outcomes) and all(case["success"] for case in outcomes)
    if args.report is not None:
        summary = {"success": success, "duration_seconds": perf_counter() - started, "cases": outcomes}
        try:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        except OSError as err:
            print(f"Could not write mutation report: {err}", file=sys.stderr)
            return 1
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
