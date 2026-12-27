#!/usr/bin/env python3
"""Check that targeted tests reject semantic mutations in a temporary copy."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = Path("custom_components/balcony_solar_forecast")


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
)


def mutate(source: str, case: Mutation) -> str:
    if source.count(case.before) != 1:
        raise ValueError(f"{case.name}: expected a single mutation site in {case.file}")
    result = source.replace(case.before, case.after, 1)
    compile(result, case.file, "exec")
    return result


def run_tests(root: Path, targets: list[str], report: Path) -> subprocess.CompletedProcess[str]:
    report.unlink(missing_ok=True)
    return subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:homeassistant",
         *targets, "--tb=short", "--junitxml", str(report)], cwd=root, text=True, capture_output=True,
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


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="bsf-mutations-") as tmp:
        root = Path(tmp)
        for name in ("custom_components", "tests", "scripts"):
            shutil.copytree(ROOT / name, root / name,
                            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        shutil.copy2(ROOT / "pyproject.toml", root / "pyproject.toml")
        report = root / "result.xml"
        baseline = run_tests(root, [case.test for case in CASES], report)
        results = test_results(report)
        outcome_tags = {"failure", "error", "skipped"}
        failed = any(child.tag in outcome_tags for case in results for child in case)
        if baseline.returncode or len(results) != len(CASES) or failed:
            print("Mutation baseline failed:\n" + baseline.stdout + baseline.stderr)
            return 1
        for case in CASES:
            path = root / COMPONENT / case.file
            original = path.read_text(encoding="utf-8")
            path.write_text(mutate(original, case), encoding="utf-8")
            try:
                result = run_tests(root, [case.test], report)
            finally:
                path.write_text(original, encoding="utf-8")
            if result.returncode != 1 or not semantic_failure(test_results(report), case.test):
                print(f"Mutation {case.name} survived or failed non-semantically:\n"
                      + result.stdout + result.stderr)
                return 1
            print(f"Killed {case.name}: {case.test}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
