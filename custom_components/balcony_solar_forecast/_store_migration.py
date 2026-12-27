"""Dispatch local schema versions and migrate older stores additively."""

from __future__ import annotations

import logging
from typing import Any

from ._store_state import (
    _CURRENT_SCHEMA,
    _SCHEMA_KEY,
    _coerce_actuals_ring,
    _coerce_issued_ring,
    _coerce_last_payload,
    _empty_state,
    _validate_learner_sections,
    _validate_v3,
)
from .const import (
    STORAGE_DATA_VERSION,
    STORAGE_DATA_VERSION_V2,
    STORE_KEY_ACTUALS_LOG,
    STORE_KEY_HOURLY_ACTUALS,
    STORE_KEY_ISSUED_LOG,
    STORE_KEY_LAST_PAYLOAD,
)

_LOGGER = logging.getLogger(f"{__package__}.store")


_SCHEMA_V2 = STORAGE_DATA_VERSION_V2  # == 2 (learner sections)
_LEGACY_SCHEMA = STORAGE_DATA_VERSION  # == 1


def validate_state(raw: Any) -> dict[str, Any]:
    """Coerce a loaded blob into a well-formed CURRENT-schema (v3) state.

    Never raises (SPEC §16.4). Handles:
      * non-dict / missing-schema blobs -> empty neutral state;
      * a v1 blob -> migrated v1->v2->v3 (rings kept, learner + scoreboard/
        quantile sections injected at neutral defaults);
      * a v2 blob -> migrated v2->v3 ADDITIVELY: EVERY v2 key (rings + all four
        learner sections + hourly actuals + trained_days) carried through
        byte-faithful, the three v3 sections default-injected empty (SPEC §16.1
        CRITICAL: never drop/reset live learner state);
      * a v3 blob -> validated + clamped in place;
      * an unknown (future) schema -> discarded to empty (warned).

    Every learner / scoreboard / quantile section is passed through its dataclass
    ``from_dict`` so a corrupt section yields neutral factors (1.0 / empty bins /
    empty ring) — never a setup crash.
    """
    if not isinstance(raw, dict):
        return _empty_state()

    version = raw.get(_SCHEMA_KEY)

    if version == _LEGACY_SCHEMA:
        # v1 -> v2 (learner sections) -> v3 (scoreboard/quantile sections).
        return _migrate_v2_to_v3(_migrate_v1_to_v2(raw))

    if version == _SCHEMA_V2:
        return _migrate_v2_to_v3(raw)

    if version == _CURRENT_SCHEMA:
        return _validate_v3(raw)

    # Unknown / missing / future schema: discard but never crash setup.
    if version is not None:
        _LOGGER.warning(
            "Discarding forecast store: schema %s not in {%s, %s, %s}; "
            "starting from an empty, well-formed state",
            version,
            _LEGACY_SCHEMA,
            _SCHEMA_V2,
            _CURRENT_SCHEMA,
        )
    return _empty_state()


def _migrate_v1_to_v2(raw: dict[str, Any]) -> dict[str, Any]:
    """Lossless additive migration of a v1 blob to the v2 schema.

    The three v1 rings (last payload, issued log, actuals log) are preserved
    exactly; the four learner sections are injected at their neutral defaults.
    A live v1 install therefore keeps every byte of its warm cache and history
    across the upgrade (SPEC §16.1).
    """
    _LOGGER.info(
        "Migrating forecast store schema %s -> %s (additive; learner state "
        "injected at neutral defaults)",
        _LEGACY_SCHEMA,
        _SCHEMA_V2,
    )
    state = _empty_state()
    state[STORE_KEY_LAST_PAYLOAD] = _coerce_last_payload(
        raw.get(STORE_KEY_LAST_PAYLOAD)
    )
    state[STORE_KEY_ISSUED_LOG] = _coerce_issued_ring(raw.get(STORE_KEY_ISSUED_LOG))
    state[STORE_KEY_ACTUALS_LOG] = _coerce_actuals_ring(
        raw.get(STORE_KEY_ACTUALS_LOG)
    )
    # v1 had no hourly-actuals ring; a freshly-migrated install starts empty.
    state[STORE_KEY_HOURLY_ACTUALS] = {}
    # Learner + v3 sections stay at the neutral defaults already set by
    # _empty_state(): a freshly-migrated v1 install has learned nothing yet.
    # (The schema key is re-stamped to _CURRENT_SCHEMA by the following
    # _migrate_v2_to_v3 pass in validate_state.)
    return state


def _migrate_v2_to_v3(raw: dict[str, Any]) -> dict[str, Any]:
    """ADDITIVE v2 -> v3 migration (SPEC §16.1 CRITICAL — never reset learners).

    EVERY v2 key (the three v1 rings + hourly actuals + all four learner
    sections + trained_days) is carried through BYTE-FAITHFUL via
    :func:`_validate_learner_sections` (the clamping round-trip is the identity
    on clean data — the live 851-bin shademap / 12-cell bias / drift / rollback /
    trained_days survive intact). The three v3 sections are default-injected
    empty. Re-stamps the schema key to v3. Never raises.
    """
    _LOGGER.info(
        "Migrating forecast store schema %s -> %s (additive; scoreboard + "
        "quantile sections injected empty; all learner state preserved)",
        _SCHEMA_V2,
        _CURRENT_SCHEMA,
    )
    state = _empty_state()  # already carries empty v3 sections
    _validate_learner_sections(raw, state)
    # v3 sections stay at the empty defaults from _empty_state() (a v2 install
    # has no scoreboard / quantile history yet).
    return state
