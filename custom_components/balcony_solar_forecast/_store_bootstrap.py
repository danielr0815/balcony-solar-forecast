"""Strict bootstrap file validation before preview or import."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import Any

from homeassistant.helpers.json import json_bytes

from ._store_provenance import (
    _bootstrap_date,
    _bootstrap_mapping,
    _coerce_bootstrap_provenance,
)
from .const import (
    BOOTSTRAP_KEY_BIAS,
    BOOTSTRAP_KEY_QUANTILE,
    BOOTSTRAP_KEY_SCHEMA,
    BOOTSTRAP_KEY_SHADEMAP,
    BOOTSTRAP_KEY_SITE_SIGNATURE,
    BOOTSTRAP_MAX_BIN_N,
    BOOTSTRAP_SCHEMA_VERSION,
)
from .core.bootstrap_build import (
    BOOTSTRAP_LEARNERS,
    BOOTSTRAP_WEATHER_SOURCES,
)
from .core.types import (
    BiasState,
    QuantileState,
    ShademapBin,
    ShademapState,
    _finite_json_float,
)

_LOGGER = logging.getLogger(f"{__package__}.store")


def _bootstrap_section(payload: dict, section: str, member: str) -> dict:
    raw = _bootstrap_mapping(payload.get(section), section)
    version = raw.get("version", 1)
    if type(version) is not int or version != 1:
        raise ValueError(f"unsupported {section} version {version!r}")
    return _bootstrap_mapping(raw.get(member), f"{section}.{member}")


def _require_bootstrap_sample(raw: Any, label: str, *fields: str) -> None:
    sample = _bootstrap_mapping(raw, label)
    if type(sample.get("n")) is not int or any(
        _finite_json_float(sample.get(field)) is None for field in fields
    ):
        raise ValueError(f"{label} must contain numeric values for n, {', '.join(fields)}")


def _legacy_forecast_origin_unknown(payload: dict) -> bool:
    """Previous exports report weather in aggregate, without proofs per day."""
    weather = payload.get("weather_provenance")
    if not isinstance(weather, dict):
        return True
    ineligible = BOOTSTRAP_WEATHER_SOURCES - {"as_issued", "unknown"}
    if weather.get("weather_source") in (*ineligible, "mixed"):
        return False
    counts = weather.get("hours_by_weather_source")
    return not isinstance(counts, dict) or not ineligible.intersection(counts)


def _validate_bootstrap_training(
    payload: dict,
    training: dict[str, dict[str, list[str]]],
    shade: ShademapState,
    bias: BiasState,
    quantile: QuantileState | None,
) -> None:
    """Reject inconsistent evidence without changing any learner or snapshot."""
    if training["shademap"] and not any(
        sample.n > 0 for bins in shade.channels.values() for sample in bins.values()
    ):
        raise ValueError("bootstrap shademap training days require learned bins")
    if training["bias"] and not any(cell.n > 0 for cell in bias.cells.values()):
        raise ValueError("bootstrap bias training days require learned cells")
    if training["quantile"]:
        quantile_days = {
            day for ring in quantile.bins.values() for day, _ in ring
        } if quantile is not None else set()
        if training["quantile"].keys() != quantile_days:
            raise ValueError("bootstrap quantile training days do not match the sample dates")

    issued_days = {
        day for learner in ("bias", "quantile")
        for day, sources in training[learner].items()
        if sources == ["as_issued"]
    }
    if any(
        training[learner][day] != ["as_issued"]
        for learner in BOOTSTRAP_LEARNERS
        for day in issued_days.intersection(training[learner])
    ):
        raise ValueError("bootstrap learners disagree on the weather for an as-issued day")

    weather = payload.get("weather_provenance")
    if not isinstance(weather, dict):
        return
    sources_claimed = {
        source for sources in training["shademap"].values() for source in sources
    }
    if issued_days:
        sources_claimed.add("as_issued")
    if not sources_claimed:
        return
    reported = weather.get("weather_source")
    if reported in (*BOOTSTRAP_WEATHER_SOURCES, "none") and sources_claimed != {reported}:
        raise ValueError("bootstrap training sources conflict with the range weather source")
    if "hours_by_weather_source" in weather:
        counts = _bootstrap_mapping(weather["hours_by_weather_source"], "bootstrap weather hour counts")
        if any((_finite_json_float(counts.get(source)) or 0) <= 0 for source in sources_claimed):
            raise ValueError("bootstrap training sources are missing from the range weather hours")


def ingest_bootstrap(
    current_shademap: ShademapState,
    current_bias: BiasState,
    payload: Any,
    *,
    expected_signature: str | None = None,
) -> tuple[ShademapState, BiasState]:
    """Strictly validate the import structure, then clamp its numeric values.

    Local store loading remains tolerant. The import needs explicit bias and
    shademap sections, and validates any optional quantile section before a
    caller can snapshot or replace anything (SPEC §12.5).
    """
    if not isinstance(payload, dict):
        raise ValueError("bootstrap payload is not an object")
    # Python's JSON reader accepts arbitrary integers and lone surrogates.
    # HA cannot persist them. Check the original file, including keys, before
    # either preview or apply can create a rollback point.
    try:
        json_bytes(payload)
    except (TypeError, ValueError):
        raise ValueError("bootstrap data cannot be serialized by Home Assistant") from None
    schema = payload.get(BOOTSTRAP_KEY_SCHEMA)
    if type(schema) is not int or schema != BOOTSTRAP_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported bootstrap schema {schema!r} "
            f"(expected {BOOTSTRAP_SCHEMA_VERSION})"
        )
    if BOOTSTRAP_KEY_SITE_SIGNATURE in payload:
        got_sig = payload[BOOTSTRAP_KEY_SITE_SIGNATURE]
        if not isinstance(got_sig, str) or not got_sig:
            raise ValueError("bootstrap site signature must be a nonempty string")
        if expected_signature is not None and got_sig != expected_signature:
            raise ValueError("bootstrap site signature does not match this site configuration")
    elif expected_signature is not None:
        _LOGGER.warning("Bootstrap has no site signature; site compatibility cannot be verified")

    cells = _bootstrap_section(payload, BOOTSTRAP_KEY_BIAS, "cells")
    for cell in cells.values():
        _require_bootstrap_sample(cell, "bias cell", "theta", "covariance")
    channels = _bootstrap_section(payload, BOOTSTRAP_KEY_SHADEMAP, "channels")
    for bins in channels.values():
        for sample in _bootstrap_mapping(bins, "shademap channel").values():
            _require_bootstrap_sample(sample, "shademap bin", "tau")
            if "opaque_evidence" in sample and not ShademapBin.valid_opaque_evidence(
                sample["opaque_evidence"], sample["n"],
            ):
                raise ValueError("shademap opaque_evidence must contain distinct ISO dates within the bin credit")
    if BOOTSTRAP_KEY_QUANTILE in payload:
        bins = _bootstrap_section(payload, BOOTSTRAP_KEY_QUANTILE, "bins")
        for ring in bins.values():
            if not isinstance(ring, list):
                raise ValueError("quantile bin must contain a list of samples")
            for sample in ring:
                if isinstance(sample, (list, tuple)):
                    if len(sample) != 2 or (sample[0] != "" and not _bootstrap_date(sample[0])):
                        raise ValueError("quantile sample must contain an ISO date and a number")
                    sample = sample[1]
                if _finite_json_float(sample) is None:
                    raise ValueError("quantile sample must contain a finite number")

    shade = ShademapState.from_dict(payload[BOOTSTRAP_KEY_SHADEMAP])
    bias = BiasState.from_dict(payload[BOOTSTRAP_KEY_BIAS])
    return _cap_shademap_credit(shade, BOOTSTRAP_MAX_BIN_N), bias


def _cap_shademap_credit(state: ShademapState, max_n: int) -> ShademapState:
    """Return a copy of ``state`` with every bin's ``n`` capped at ``max_n``.

    Uses the dataclass round-trip so tau stays clamped; only the sample count
    is reduced (never raised). A bin already below the cap is untouched.
    """

    capped: dict[str, dict[str, ShademapBin]] = {}
    for chan, bins in state.channels.items():
        capped[chan] = {
            bk: replace(b, n=min(int(b.n), int(max_n)), opaque_evidence=b.opaque_evidence[:max_n])
            for bk, b in bins.items()
        }
    return ShademapState(channels=capped, version=state.version)



@dataclass(frozen=True)
class BootstrapPlan:
    """Validated replacements and the same before/after view for preview and apply."""

    updates: dict[str, tuple[str, dict]]
    provenance: dict
    counts_before: dict[str, dict[str, int]]
    counts_after: dict[str, dict[str, int]]
    date_range: dict[str, str] | None

    def summary(self) -> dict[str, Any]:
        def flat(counts: dict[str, dict[str, int]]) -> dict[str, int]:
            return {
                f"{learner}_{name}": count
                for learner, section in counts.items() for name, count in section.items()
            }

        return {
            **flat(self.counts_after),
            "previous": flat(self.counts_before),
            "date_range": self.date_range,
            "sections": {
                learner: {
                    "action": "replace" if learner in self.updates else "preserve",
                    "before": self.counts_before[learner],
                    "after": self.counts_after[learner],
                }
                for learner in BOOTSTRAP_LEARNERS
            },
            "replaced_learners": list(self.updates),
            "bootstrap_provenance": _coerce_bootstrap_provenance(self.provenance),
        }


def _learner_counts(
    shade: ShademapState, bias: BiasState, quantile: QuantileState,
) -> dict[str, dict[str, int]]:
    return {
        "bias": {"cells": len(bias.cells)},
        "shademap": {
            "channels": len(shade.channels),
            "bins": sum(len(bins) for bins in shade.channels.values()),
            "samples": sum(sample.n for bins in shade.channels.values() for sample in bins.values()),
        },
        "quantile": {
            "bins": len(quantile.bins),
            "samples": sum(len(ring) for ring in quantile.bins.values()),
        },
    }
