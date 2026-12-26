"""Canonical HA meter IDs and detection of ambiguous physical bindings."""
from __future__ import annotations

from collections import Counter

ISSUE_MEASUREMENT_BINDINGS = "measurement_bindings"


def meter_id(value: object) -> str | None:
    """Match HA's case-insensitive entity lookup for configured sensor IDs."""
    return (value.strip().lower() or None) if isinstance(value, str) else None


def dc_bindings(site) -> dict[str, str]:
    """Configured module-to-DC-sensor IDs, including ambiguous bindings."""
    return {
        plane.name: entity
        for plane in getattr(site, "planes", ()) or ()
        if (entity := meter_id(getattr(plane, "actual_entity", None))) is not None
    }


def ac_binding(site) -> str | None:
    return meter_id(getattr(site, "ac_actual_entity", None))


def conflicting_meters(site) -> set[str]:
    """All sensors shared by multiple DC modules or between DC and AC."""
    dc = Counter(
        entity for plane in getattr(site, "planes", ()) or ()
        if (entity := meter_id(getattr(plane, "actual_entity", None))) is not None
    )
    ac = ac_binding(site)
    if ac:
        dc[ac] += 1
    return {entity for entity, count in dc.items() if count > 1}


def usable_ac_binding(site) -> str | None:
    entity = ac_binding(site)
    return entity if entity not in conflicting_meters(site) else None
