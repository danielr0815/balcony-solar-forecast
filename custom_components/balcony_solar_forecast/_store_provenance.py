"""Shared bootstrap provenance format. Local recovery skips damaged entries."""

from __future__ import annotations

from datetime import date
from typing import Any

from .const import (
    BOOTSTRAP_MAX_RANGE_DAYS,
)
from .core.bootstrap_build import (
    BOOTSTRAP_LEARNERS,
    BOOTSTRAP_WEATHER_SOURCES,
)


def _bootstrap_mapping(raw: Any, label: str) -> dict:
    if not isinstance(raw, dict) or any(not isinstance(key, str) or not key for key in raw):
        raise ValueError(f"{label} must be an object with nonempty string keys")
    return raw


def _bootstrap_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _bootstrap_training_days(raw: Any) -> dict[str, list[str]]:
    days = _bootstrap_mapping(raw, "bootstrap training days")
    if len(days) > BOOTSTRAP_MAX_RANGE_DAYS:
        raise ValueError("too many bootstrap training days")
    if any(
        not _bootstrap_date(day)
        or not isinstance(sources, list)
        or not 1 <= len(sources) <= len(BOOTSTRAP_WEATHER_SOURCES)
        or any(not isinstance(source, str) or source not in BOOTSTRAP_WEATHER_SOURCES
               for source in sources)
        for day, sources in days.items()
    ):
        raise ValueError("invalid bootstrap training date or weather source")
    return {day: sorted(set(sources)) for day, sources in days.items()}


def _coerce_bootstrap_provenance(raw: Any) -> dict:
    """Tolerate damaged local provenance without touching learner states."""
    if not isinstance(raw, dict):
        return {}
    clean = {}
    for learner in BOOTSTRAP_LEARNERS:
        entry = raw.get(learner)
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if status not in ("verified", "geometry", "unverified"):
            continue
        try:
            days = _bootstrap_training_days(entry.get("days"))
        except ValueError:
            continue
        clean[learner] = {"status": status, "days": days}
    return clean
