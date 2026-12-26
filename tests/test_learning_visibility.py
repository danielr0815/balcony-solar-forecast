"""Learning-visibility gates (0.23.1) — SPEC §10/§9.8/§14.6.

Owner: glue (``_channel_health``). The failure these guard is a status LIE, not
a crash: ``const.DEFAULT_SITE`` ships eight of the reference plant's Hoymiles
entity ids, and ``_actuals`` discards the WHOLE day for BOTH learners as soon as
one configured channel is unusable. An install that adopts the shipped default
therefore throws away every single night forever while the entities keep
reporting ``cold_start`` and the learners keep reporting "active".

Two detectors, tested from both sides:

  * the setup-time channel-presence check — a missing ``actual_entity`` must
    raise a repair issue that NAMES the plane and the entity id, and a complete
    configuration must clear it;
  * the nightly discard streak — reaching ``LEARNING_STALLED_STREAK_DAYS``
    structurally discarded days must raise the issue matching the gate that
    fired (dead / frozen / low-coverage, each with its own remedy), one accepted
    day must reset it, and a FRESH INSTALL with no history must stay silent.

That last one is the whole design constraint: a new, correctly configured plant
legitimately has no complete long-term-statistics days yet, and the nightly
catch-up sweep reaches back into history that predates the installation. Both
sides are asserted here — the fresh install is silent, the permanently dead
channel is not.

The coordinator is built via ``__new__`` with only the attributes these paths
touch (the same pattern as ``test_coordinator_learning``); the store round-trip
goes through the REAL ``ForecastStore`` validators so the persistence claim is
tested against the shipped schema, not against a fake.
"""

from __future__ import annotations

from datetime import date

import pytest

pytest.importorskip("homeassistant")

from custom_components.balcony_solar_forecast import (  # noqa: E402
    _channel_health,
    _nightly,
)
from custom_components.balcony_solar_forecast.const import (  # noqa: E402
    DROPOUT_REASON_DEAD_CHANNEL,
    DROPOUT_REASON_FROZEN_CHANNEL,
    DROPOUT_REASON_LOW_COVERAGE,
    DROPOUT_REASONS,
    INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS,
    ISSUE_ACTUAL_ENTITY_MISSING,
    ISSUE_ETA_OUT_OF_BAND,
    ISSUE_LEARNING_STALLED_BY_REASON,
    ISSUE_LEARNING_STALLED_DEAD_CHANNEL,
    ISSUE_LEARNING_STALLED_FROZEN_CHANNEL,
    ISSUE_LEARNING_STALLED_LOW_COVERAGE,
    ISSUE_TRANSLATION_PLACEHOLDERS,
    LEARNING_STALLED_STREAK_DAYS,
    STORE_KEY_LEARNING_HEALTH,
)
from custom_components.balcony_solar_forecast.core.types import (  # noqa: E402
    DriftState,
    PlaneConfig,
    SiteConfig,
)

_DAY = date(2026, 7, 20)


# ---------------------------------------------------------------------------
# Fakes: only what the two detectors touch.
# ---------------------------------------------------------------------------


class _FakeStates:
    def __init__(self, known: set[str] | None = None) -> None:
        self._known = set(known or ())

    def get(self, entity_id: str):
        return object() if entity_id in self._known else None


class _FakeHass:
    def __init__(self, known: set[str] | None = None) -> None:
        self.states = _FakeStates(known)


class _FakeEntityRegistry:
    def __init__(self, known: set[str]) -> None:
        self._known = set(known)

    def async_get(self, entity_id: str):
        return object() if entity_id in self._known else None


class _RegistryHass(_FakeHass):
    """``hass`` whose ENTITY REGISTRY is reachable, unlike :class:`_FakeHass`.

    ``er.async_get`` is a ``@singleton(DATA_REGISTRY)`` lookup in ``hass.data``,
    so seeding that key hands ``_entity_known`` a real registry hit instead of
    the ``except`` path every other fake here falls into.
    """

    def __init__(
        self, states: set[str] | None = None, registered: set[str] | None = None
    ) -> None:
        from homeassistant.helpers import entity_registry as er

        super().__init__(states)
        self.data: dict = {er.DATA_REGISTRY: _FakeEntityRegistry(registered or set())}


class _HealthStore:
    """Store stand-in for the learning-health section + the issued ring."""

    def __init__(self) -> None:
        self.health = _channel_health_neutral()
        self.issued: dict[str, dict] = {}

    def get_learning_health(self) -> dict:
        return dict(self.health)

    def set_learning_health(self, health: dict) -> None:
        self.health = dict(health)

    def get_issued(self, iso: str):
        return self.issued.get(iso)


def _channel_health_neutral() -> dict:
    from custom_components.balcony_solar_forecast.store import (
        _empty_learning_health,
    )

    return _empty_learning_health()


class _Coord:
    """Minimal coordinator surface: site, store, hass, repair-issue helpers."""

    def __init__(self, *, site=None, store=None, hass=None) -> None:
        self._site = site if site is not None else _site()
        self._store = store if store is not None else _HealthStore()
        self.hass = hass if hass is not None else _FakeHass()
        self._last_actuals_dropout: dict | None = None
        self._channel_health: dict = {"available": False}
        self.raised: list[tuple[str, dict | None]] = []
        self.deleted: list[str] = []

    def _raise_repair_issue(self, issue_id, placeholders=None) -> None:
        self.raised.append((issue_id, placeholders))

    def _delete_repair_issue(self, issue_id) -> None:
        self.deleted.append(issue_id)

    # Delegates, exactly as the real coordinator wires them.
    def _inverter_cal_source(self) -> str:
        return "synthetic-meter"

    def _record_actuals_outcome(self, day, *, accepted) -> None:
        _channel_health.record_actuals_outcome(self, day, accepted=accepted)

    def learning_health_summary(self) -> dict:
        return _channel_health.learning_health_summary(self)


def _site(*, entities=("sensor.m1", "sensor.m2"), ac_entity=None) -> SiteConfig:
    planes = tuple(
        PlaneConfig(
            name=f"M{i + 1}",
            azimuth_deg=115.0,
            tilt_deg=70.0,
            wp=370.0,
            actual_entity=eid,
        )
        for i, eid in enumerate(entities)
    )
    return SiteConfig(
        latitude=48.5,
        longitude=12.2,
        planes=planes,
        groups=(),
        ac_actual_entity=ac_entity,
    )


def _issue_ids(coord) -> list[str]:
    return [i for i, _p in coord.raised]


def _run_streak(coord, reason: str, days: int, *, start_day: date = _DAY) -> None:
    """Discard ``days`` consecutive days for ``reason``, all of them days we ran."""
    from datetime import timedelta

    for offset in range(days):
        day = start_day + timedelta(days=offset)
        coord._store.issued[day.isoformat()] = {"issued_at": "x"}
        coord._last_actuals_dropout = {
            "reason": reason,
            "modules": ["M2"],
            "entities": ["sensor.m2"],
        }
        coord._record_actuals_outcome(day, accepted=False)


# ---------------------------------------------------------------------------
# (1) Setup-time measurement-channel presence check.
# ---------------------------------------------------------------------------


def test_missing_actual_entity_raises_issue_naming_plane_and_entity():
    """The copied reference site: the issue must name WHICH plane and WHICH id.

    "A channel is missing" is not actionable; "M2 (sensor.m2)" is, because it
    tells the operator exactly which row of the object editor to fix.
    """
    coord = _Coord(hass=_FakeHass({"sensor.m1"}))  # sensor.m2 does not exist

    summary = coord_check(coord)

    assert _issue_ids(coord) == [ISSUE_ACTUAL_ENTITY_MISSING]
    placeholders = coord.raised[0][1]
    assert placeholders["count"] == "1"
    assert placeholders["configured"] == "2"
    assert placeholders["channels"] == "M2 (sensor.m2)"
    assert summary["missing"] == ["M2 (sensor.m2)"]
    assert summary["configured"] == 2


def test_every_missing_channel_is_listed_not_just_the_first():
    """A wholesale copy of the reference site misses ALL of them at once."""
    coord = _Coord(hass=_FakeHass(set()))

    coord_check(coord)

    channels = coord.raised[0][1]["channels"]
    assert "M1 (sensor.m1)" in channels
    assert "M2 (sensor.m2)" in channels
    assert coord.raised[0][1]["count"] == "2"


def test_all_channels_present_clears_the_issue():
    """A complete configuration raises nothing and DELETES a stale issue."""
    coord = _Coord(hass=_FakeHass({"sensor.m1", "sensor.m2"}))

    summary = coord_check(coord)

    assert coord.raised == []
    assert ISSUE_ACTUAL_ENTITY_MISSING in coord.deleted
    assert summary["missing"] == []


def test_unavailable_entity_counts_as_present():
    """An entity that EXISTS but currently has no value is a device problem, not
    a configuration problem — the streak detector's job, not this check's."""
    coord = _Coord(hass=_FakeHass({"sensor.m1", "sensor.m2"}))

    coord_check(coord)

    assert coord.raised == []


def test_plane_without_actual_entity_is_not_counted():
    """A plane with no channel configured is a deliberate choice, not a fault."""
    coord = _Coord(
        site=_site(entities=("sensor.m1", None)),
        hass=_FakeHass({"sensor.m1"}),
    )

    summary = coord_check(coord)

    assert coord.raised == []
    assert summary["configured"] == 1


def test_missing_ac_meter_is_diagnostics_only_no_repair_issue():
    """The AC meter is optional and self-gating: it must NOT raise a card that
    competes with the one that actually blocks learning — but it MUST be visible
    in the diagnostics dump."""
    coord = _Coord(
        site=_site(ac_entity="sensor.ac_meter"),
        hass=_FakeHass({"sensor.m1", "sensor.m2"}),
    )

    summary = coord_check(coord)

    assert coord.raised == []
    assert summary["ac_configured"] is True
    assert summary["ac_missing"] is True


def test_present_ac_meter_is_not_reported_missing():
    """The true negative. Without it, ``ac_missing = bool(ac_entity)`` — every
    configured AC meter flagged as absent — passes, and the dump (the ONLY
    carrier of this verdict, since it deliberately raises no card) lies."""
    coord = _Coord(
        site=_site(ac_entity="sensor.ac_meter"),
        hass=_FakeHass({"sensor.m1", "sensor.m2", "sensor.ac_meter"}),
    )

    summary = coord_check(coord)

    assert summary["ac_configured"] is True
    assert summary["ac_missing"] is False


def test_no_ac_meter_configured_is_not_missing():
    """``ac_configured`` false must not drag ``ac_missing`` true with it."""
    coord = _Coord(hass=_FakeHass({"sensor.m1", "sensor.m2"}))

    summary = coord_check(coord)

    assert summary["ac_configured"] is False
    assert summary["ac_missing"] is False


def test_entity_known_only_to_the_registry_counts_as_present():
    """THE cold-start false-alarm guard, on the branch that implements it.

    A disabled / restoring entity has a registry entry but NO state object. The
    docstring promises that counts as PRESENT — otherwise every restart, and
    every entity the operator disabled on purpose, raises "channel missing".
    Every other fake in this module has no ``hass.data``, so the registry lookup
    lands in ``except`` and returns False: this branch was never executed.
    """
    coord = _Coord(hass=_RegistryHass(states=set(), registered={"sensor.m1",
                                                               "sensor.m2"}))

    summary = coord_check(coord)

    assert coord.raised == []
    assert summary["missing"] == []


def test_entity_in_neither_states_nor_registry_is_missing():
    """The other side: with a WORKING registry, an unknown id is still missing —
    the registry branch must answer, not merely never say no."""
    coord = _Coord(hass=_RegistryHass(states={"sensor.m1"}, registered=set()))

    summary = coord_check(coord)

    assert summary["missing"] == ["M2 (sensor.m2)"]
    assert _issue_ids(coord) == [ISSUE_ACTUAL_ENTITY_MISSING]


def test_a_failed_check_publishes_unknown_instead_of_last_nights_summary():
    """Honest unknown beats confident stale: if the check itself blows up, the
    diagnostics dump must not keep serving the previous run's verdict."""

    class _ExplodingSite:
        @property
        def planes(self):
            raise RuntimeError("boom")

    coord = _Coord(hass=_FakeHass({"sensor.m1", "sensor.m2"}))
    good = coord_check(coord)
    assert good["available"] is True  # a summary IS standing

    coord._site = _ExplodingSite()
    summary = coord_check(coord)

    assert summary == {"available": False}
    assert coord._channel_health == {"available": False}


def coord_check(coord) -> dict:
    return _channel_health.check_actual_channels(coord)


# ---------------------------------------------------------------------------
# (2) Nightly discard streak.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reason", "issue_id"),
    [
        (DROPOUT_REASON_DEAD_CHANNEL, ISSUE_LEARNING_STALLED_DEAD_CHANNEL),
        (DROPOUT_REASON_FROZEN_CHANNEL, ISSUE_LEARNING_STALLED_FROZEN_CHANNEL),
        (DROPOUT_REASON_LOW_COVERAGE, ISSUE_LEARNING_STALLED_LOW_COVERAGE),
    ],
)
def test_streak_at_threshold_raises_the_issue_for_that_reason(reason, issue_id):
    """Each gate gets its OWN issue because each has a different remedy."""
    coord = _Coord()

    _run_streak(coord, reason, LEARNING_STALLED_STREAK_DAYS)

    assert _issue_ids(coord) == [issue_id]
    placeholders = coord.raised[0][1]
    assert placeholders["days"] == str(LEARNING_STALLED_STREAK_DAYS)
    assert placeholders["channels"] == "M2 (sensor.m2)"
    assert coord._store.health["last_discard_reason"] == reason


def test_streak_below_threshold_stays_silent():
    """One bad night is weather/maintenance, not a broken installation."""
    coord = _Coord()

    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS - 1)

    assert coord.raised == []
    assert coord._store.health["discard_streak"] == LEARNING_STALLED_STREAK_DAYS - 1


def test_accepted_day_resets_streak_and_clears_every_stalled_issue():
    """The first day that passes the gates ends the alarm — that is the whole
    contract of a self-clearing issue."""
    coord = _Coord()
    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS)
    coord.deleted.clear()

    coord._record_actuals_outcome(date(2026, 8, 1), accepted=True)

    assert coord._store.health["discard_streak"] == 0
    assert coord._store.health["last_discard_reason"] is None
    assert coord._store.health["last_accepted_day"] == "2026-08-01"
    # Every reason-specific card goes, not just the one that happened to be up.
    for issue_id in ISSUE_LEARNING_STALLED_BY_REASON.values():
        assert issue_id in coord.deleted


def test_changed_reason_mid_streak_replaces_the_stale_card():
    """A stale card would send the operator after the wrong fix."""
    coord = _Coord()
    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS)
    coord.deleted.clear()
    coord.raised.clear()

    _run_streak(
        coord,
        DROPOUT_REASON_FROZEN_CHANNEL,
        1,
        start_day=date(2026, 8, 1),
    )

    assert _issue_ids(coord) == [ISSUE_LEARNING_STALLED_FROZEN_CHANNEL]
    assert ISSUE_LEARNING_STALLED_DEAD_CHANNEL in coord.deleted
    assert ISSUE_LEARNING_STALLED_FROZEN_CHANNEL not in coord.deleted


def test_fresh_install_without_history_never_raises():
    """THE false-alarm case. A brand-new install's first nightly sweep walks back
    over days that predate the installation; every one of them is empty and every
    one of them is discarded. None of that is a defect, so none of it may count.

    Modelled exactly: the dropouts are real, but the issued ring has no entry for
    those days — we were not running, so we cannot have measured them.
    """
    coord = _Coord()

    for offset in range(LEARNING_STALLED_STREAK_DAYS * 2):
        from datetime import timedelta

        coord._last_actuals_dropout = {
            "reason": DROPOUT_REASON_DEAD_CHANNEL,
            "modules": ["M1"],
            "entities": ["sensor.m1"],
        }
        coord._record_actuals_outcome(_DAY + timedelta(days=offset), accepted=False)

    assert coord.raised == []
    assert coord._store.health["discard_streak"] == 0


def test_dead_channel_on_a_running_install_does_raise():
    """The other side of the same coin: identical dropouts, but on days we DID
    issue a forecast for. Silence here would be the original bug."""
    coord = _Coord()

    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS)

    assert _issue_ids(coord) == [ISSUE_LEARNING_STALLED_DEAD_CHANNEL]


def test_resweeping_an_unrecorded_day_does_not_double_count():
    """A discarded day is never recorded, so the catch-up sweep re-reads it every
    night. Counting it again each time would fire the issue after two real days."""
    coord = _Coord()
    coord._store.issued[_DAY.isoformat()] = {"issued_at": "x"}
    dropout = {
        "reason": DROPOUT_REASON_DEAD_CHANNEL,
        "modules": ["M1"],
        "entities": ["sensor.m1"],
    }

    for _ in range(LEARNING_STALLED_STREAK_DAYS * 2):
        coord._last_actuals_dropout = dict(dropout)
        coord._record_actuals_outcome(_DAY, accepted=False)

    assert coord._store.health["discard_streak"] == 1
    assert coord.raised == []


def test_read_failure_without_a_dropout_reason_is_not_counted():
    """A recorder IO failure is not a label-gate verdict about the channels."""
    coord = _Coord()
    coord._store.issued[_DAY.isoformat()] = {"issued_at": "x"}
    coord._last_actuals_dropout = None

    coord._record_actuals_outcome(_DAY, accepted=False)

    assert coord._store.health["discard_streak"] == 0


def test_store_without_the_health_section_is_a_noop():
    """A store that cannot carry the section must never crash the nightly job.

    It must also not be swallowed silently: the streak is the only thing that
    makes the three stalled cards fire, so a store that cannot hold it is a
    defect that belongs in the log at WARNING, not at debug.
    """

    class _Bare:
        pass

    coord = _Coord(store=_Bare())
    coord._last_actuals_dropout = {"reason": DROPOUT_REASON_DEAD_CHANNEL}

    coord._record_actuals_outcome(_DAY, accepted=False)  # must not raise

    assert coord.raised == []


def test_bookkeeping_failure_is_logged_loudly(caplog):
    """Regression guard for the silent-skip design this replaced."""
    import logging

    class _Bare:
        pass

    coord = _Coord(store=_Bare())
    coord._last_actuals_dropout = {"reason": DROPOUT_REASON_DEAD_CHANNEL}

    with caplog.at_level(logging.WARNING, logger=_channel_health.__name__):
        coord._record_actuals_outcome(_DAY, accepted=False)

    assert any(r.levelno >= logging.WARNING for r in caplog.records)


# ---------------------------------------------------------------------------
# (2b) One card per root cause: the presence card outranks the streak card.
# ---------------------------------------------------------------------------


def test_streak_card_is_suppressed_while_the_presence_card_stands():
    """A copied reference site has ONE root and needs ONE card.

    The missing channel raises ``actual_entity_missing`` at setup and then
    trips the dead-channel gate every night forever; adding a second card a
    working week later dilutes the signal without adding a single fact — the
    presence card already names those exact channels (SPEC §10).
    """
    coord = _Coord()
    coord._channel_health = {
        "available": True,
        "configured": 2,
        "missing": ["M2 (sensor.m2)"],
    }

    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS)

    assert coord.raised == []
    # Suppressed, NOT unmeasured: the dump still carries the full streak.
    assert coord._store.health["discard_streak"] == LEARNING_STALLED_STREAK_DAYS
    assert coord._store.health["last_discard_reason"] == DROPOUT_REASON_DEAD_CHANNEL


def test_streak_card_appears_once_the_channels_resolve():
    """The suppression must lift, or fixing the ids would hide a REAL stall.

    Same store, same streak: the only thing that changed is that the presence
    check now finds every channel — a streak that persists past that has a
    different cause and must get its own card.
    """
    coord = _Coord()
    coord._channel_health = {"available": True, "configured": 2, "missing": []}

    _run_streak(coord, DROPOUT_REASON_FROZEN_CHANNEL, LEARNING_STALLED_STREAK_DAYS)

    assert _issue_ids(coord) == [ISSUE_LEARNING_STALLED_FROZEN_CHANNEL]


def test_suppression_needs_a_completed_presence_check():
    """An unavailable summary is not evidence of a missing channel — treating
    "we do not know" as "the other card has it" would suppress forever."""
    coord = _Coord()
    coord._channel_health = {"available": False, "missing": ["M2 (sensor.m2)"]}

    _run_streak(coord, DROPOUT_REASON_DEAD_CHANNEL, LEARNING_STALLED_STREAK_DAYS)

    assert _issue_ids(coord) == [ISSUE_LEARNING_STALLED_DEAD_CHANNEL]


# ---------------------------------------------------------------------------
# (3) Persistence across a restart, through the REAL store validators.
# ---------------------------------------------------------------------------


class _DiskStub:
    """The four ``Store`` coroutines ``ForecastStore`` injects in tests."""

    def __init__(self) -> None:
        self.delay_saves = 0

    async def async_load(self):
        return None

    def async_delay_save(self, data_func, delay) -> None:
        self.delay_saves += 1

    async def async_save(self, data) -> None:  # pragma: no cover - unused
        pass

    async def async_remove(self) -> None:  # pragma: no cover - unused
        pass


def _real_store():
    """A REAL ``ForecastStore`` on an in-memory disk stub (no hass needed)."""
    from custom_components.balcony_solar_forecast.store import ForecastStore

    return ForecastStore(None, "entry", store=_DiskStub())  # type: ignore[arg-type]


def test_detector_runs_on_the_real_forecast_store_not_just_a_stand_in():
    """THE binding test: the detector against the SHIPPED store object.

    Every other test here hands the detector a hand-written stand-in, so a
    rename of ``ForecastStore.get_learning_health`` / ``set_learning_health``
    — or a set-method that quietly stops writing — left the whole suite green
    while in the real installation the streak never advances, all three
    ``learning_stalled_*`` cards are dead and ``store_stats()`` reports
    ``learning_health.available: false`` forever. That is exactly the
    "falsely unavailable" lie SPEC §14.6 records as fixed.
    """
    from datetime import timedelta

    store = _real_store()
    coord = _Coord(store=store)

    for offset in range(LEARNING_STALLED_STREAK_DAYS):
        day = _DAY + timedelta(days=offset)
        store.record_issued(day.isoformat(), {"status": "ok"})  # a day we ran
        coord._last_actuals_dropout = {
            "reason": DROPOUT_REASON_DEAD_CHANNEL,
            "modules": ["M2"],
            "entities": ["sensor.m2"],
        }
        coord._record_actuals_outcome(day, accepted=False)

    last_day = _DAY + timedelta(days=LEARNING_STALLED_STREAK_DAYS - 1)

    # (a) The real store actually holds what the detector wrote.
    health = store.get_learning_health()
    assert health["discard_streak"] == LEARNING_STALLED_STREAK_DAYS
    assert health["last_discard_reason"] == DROPOUT_REASON_DEAD_CHANNEL
    assert health["last_discard_modules"] == ["M2"]
    assert health["last_discard_day"] == last_day.isoformat()

    # (b) The diagnostics accessor reads it back through the same real store.
    summary = coord.learning_health_summary()
    assert summary["available"] is True
    assert summary["discard_streak"] == LEARNING_STALLED_STREAK_DAYS
    assert summary["last_discard_reason"] == DROPOUT_REASON_DEAD_CHANNEL
    assert summary["last_discard_day"] == last_day.isoformat()

    # (c) The card fired off real persisted state.
    assert _issue_ids(coord) == [ISSUE_LEARNING_STALLED_DEAD_CHANNEL]

    # (d) An accepted day resets it — through the real setter.
    good_day = last_day + timedelta(days=1)
    coord._record_actuals_outcome(good_day, accepted=True)

    health = store.get_learning_health()
    assert health["discard_streak"] == 0
    assert health["last_discard_reason"] is None
    assert health["last_accepted_day"] == good_day.isoformat()
    assert coord.learning_health_summary()["last_accepted_day"] == (
        good_day.isoformat()
    )
    # And the write was scheduled, not just kept in memory.
    assert store._store.delay_saves > 0


def test_fresh_install_guard_reads_the_real_issued_ring():
    """``_day_was_ours`` must ask the SHIPPED ring, not a fake ``get_issued``.

    Same real store, same dropouts — but nothing recorded in the issued ring,
    so none of the days were ours and the streak must stay at zero.

    The all-zero half alone does NOT discriminate: rename
    ``ForecastStore.get_issued`` and the ``AttributeError`` lands in
    ``record_actuals_outcome``'s outer handler, so the streak is *also* zero and
    the assertion still passes. The second half is therefore a POSITIVE control
    on the same real ring — exactly one day is recorded via ``record_issued``,
    and exactly that day must count.
    """
    from datetime import timedelta

    store = _real_store()
    coord = _Coord(store=store)

    for offset in range(LEARNING_STALLED_STREAK_DAYS * 2):
        coord._last_actuals_dropout = {
            "reason": DROPOUT_REASON_DEAD_CHANNEL,
            "modules": ["M2"],
            "entities": ["sensor.m2"],
        }
        coord._record_actuals_outcome(_DAY + timedelta(days=offset), accepted=False)

    assert store.get_learning_health()["discard_streak"] == 0
    assert coord.raised == []

    # --- Positive control: ONE day in the real ring, and only that one counts.
    store = _real_store()
    coord = _Coord(store=store)
    ours = _DAY + timedelta(days=3)
    store.record_issued(ours.isoformat(), {"status": "ok"})

    for offset in range(LEARNING_STALLED_STREAK_DAYS * 2):
        coord._last_actuals_dropout = {
            "reason": DROPOUT_REASON_DEAD_CHANNEL,
            "modules": ["M2"],
            "entities": ["sensor.m2"],
        }
        coord._record_actuals_outcome(_DAY + timedelta(days=offset), accepted=False)

    health = store.get_learning_health()
    # Exactly one: the days before ``ours`` predate us, the days after it are
    # not in the ring either. A guard stuck on False makes this 0, a guard stuck
    # on True (or a ring read that silently swallows its own error) makes it 10.
    assert health["discard_streak"] == 1
    assert health["last_discard_day"] == ours.isoformat()
    assert health["last_discard_reason"] == DROPOUT_REASON_DEAD_CHANNEL
    # One structurally discarded day is far below the threshold, so still silent.
    assert coord.raised == []


def test_learning_health_survives_a_restart():
    """The streak is worthless if a nightly HA restart resets it to zero."""
    from custom_components.balcony_solar_forecast.store import validate_state

    coord = _Coord()
    _run_streak(coord, DROPOUT_REASON_LOW_COVERAGE, 3)

    # Simulate the on-disk round-trip through the shipped validator.
    from custom_components.balcony_solar_forecast.store import _empty_state

    on_disk = _empty_state()
    on_disk[STORE_KEY_LEARNING_HEALTH] = coord._store.health
    reloaded = validate_state(on_disk)[STORE_KEY_LEARNING_HEALTH]

    assert reloaded["discard_streak"] == 3
    assert reloaded["last_discard_reason"] == DROPOUT_REASON_LOW_COVERAGE
    assert reloaded["last_discard_modules"] == ["M2"]
    assert reloaded["last_discard_day"] == "2026-07-22"


def test_store_predating_the_feature_reads_back_neutral():
    """ADDITIVE within v3: a store written before 0.23.1 has no such key and must
    load to the neutral section without touching any other section."""
    from custom_components.balcony_solar_forecast.store import (
        _empty_state,
        validate_state,
    )

    on_disk = _empty_state()
    del on_disk[STORE_KEY_LEARNING_HEALTH]

    health = validate_state(on_disk)[STORE_KEY_LEARNING_HEALTH]

    assert health["discard_streak"] == 0
    assert health["last_discard_reason"] is None
    assert health["last_accepted_day"] is None


def test_corrupt_health_section_degrades_to_neutral():
    """validate-and-clamp on load (SPEC §16.4): garbage never crashes setup."""
    from custom_components.balcony_solar_forecast.store import (
        _empty_state,
        validate_state,
    )

    on_disk = _empty_state()
    on_disk[STORE_KEY_LEARNING_HEALTH] = {
        "discard_streak": -7,
        "last_discard_reason": "not_a_reason",
        "last_discard_modules": "M1",
        "last_discard_day": 42,
    }

    health = validate_state(on_disk)[STORE_KEY_LEARNING_HEALTH]

    assert health["discard_streak"] == 0
    assert health["last_discard_reason"] is None
    assert health["last_discard_modules"] == []
    assert health["last_discard_day"] is None


# ---------------------------------------------------------------------------
# (4) Diagnostics surface.
# ---------------------------------------------------------------------------


def test_learning_health_summary_carries_cause_modules_streak_and_threshold():
    """Remote diagnosis without log access is the whole point (SPEC §14.6)."""
    coord = _Coord()
    _run_streak(coord, DROPOUT_REASON_FROZEN_CHANNEL, 2)

    summary = coord.learning_health_summary()

    assert summary["available"] is True
    assert summary["discard_streak"] == 2
    assert summary["last_discard_reason"] == DROPOUT_REASON_FROZEN_CHANNEL
    assert summary["last_discard_modules"] == ["M2"]
    assert summary["last_discard_day"] == "2026-07-21"
    assert summary["streak_threshold"] == LEARNING_STALLED_STREAK_DAYS


def test_diagnostics_blocks_carry_learning_health_and_channel_presence():
    """The two accessors the diagnostics dump already uses must carry the new
    fields — no third code path (SPEC §14.6)."""
    from custom_components.balcony_solar_forecast.coordinator import (
        BalconySolarCoordinator,
    )

    c = BalconySolarCoordinator.__new__(BalconySolarCoordinator)
    c._store = _HealthStore()
    c._site = _site()
    c.hass = _FakeHass({"sensor.m1"})
    c._last_actuals_dropout = None
    c._channel_health = {"available": False}
    c.raised = []
    c.deleted = []
    c._raise_repair_issue = lambda i, p=None: c.raised.append(i)
    c._delete_repair_issue = lambda i: c.deleted.append(i)
    c._bias_state = None
    c._quantile_state = None
    c._shademap_state = None

    c.async_check_actual_channels()

    stats = c.store_stats()
    assert stats["learning_health"]["available"] is True
    assert stats["learning_health"]["streak_threshold"] == LEARNING_STALLED_STREAK_DAYS

    learners = c.learner_state_summary()
    assert learners["actual_channels"]["missing"] == ["M2 (sensor.m2)"]


# ---------------------------------------------------------------------------
# (5) The reason plumbing in _actuals: the gate must SAY which one fired.
# ---------------------------------------------------------------------------


def _rows(hours: int, value: float = 100.0, *, start_hour: int = 6) -> list[dict]:
    """Hourly LTS rows with epoch-SECOND ``start`` values (in-process format)."""
    from datetime import UTC, datetime

    return [
        {
            "start": datetime(2026, 7, 20, start_hour + h, tzinfo=UTC).timestamp(),
            "mean": value + h,  # varying, so the frozen gate does not fire
        }
        for h in range(hours)
    ]


@pytest.mark.parametrize(
    ("stats", "reason", "module"),
    [
        ({"sensor.m1": _rows(12)}, DROPOUT_REASON_DEAD_CHANNEL, "M2"),
        (
            {"sensor.m1": _rows(12), "sensor.m2": [
                {"start": r["start"], "mean": 42.0} for r in _rows(12)
            ]},
            DROPOUT_REASON_FROZEN_CHANNEL,
            "M2",
        ),
        (
            {"sensor.m1": _rows(12), "sensor.m2": _rows(2)},
            DROPOUT_REASON_LOW_COVERAGE,
            "M2",
        ),
    ],
)
def test_actuals_gate_reports_which_gate_discarded_the_day(stats, reason, module):
    """Without this the streak detector could only say "nothing again" — which is
    the log line that was already there and that nobody acted on."""
    from custom_components.balcony_solar_forecast._actuals import _actuals_from_stats

    dropout: dict = {}
    daily, hourly = _actuals_from_stats(
        stats,
        {"M1": "sensor.m1", "M2": "sensor.m2"},
        expected_daylight_hours=12,
        day=_DAY,
        dropout_out=dropout,
    )

    assert (daily, hourly) == ({}, {})
    assert dropout["reason"] == reason
    assert dropout["modules"] == [module]
    assert dropout["entities"] == ["sensor.m2"]


def test_accepted_day_leaves_the_dropout_slot_empty():
    """A clean day must not look like a discard to the streak detector."""
    from custom_components.balcony_solar_forecast._actuals import _actuals_from_stats

    dropout: dict = {}
    daily, _hourly = _actuals_from_stats(
        {"sensor.m1": _rows(12), "sensor.m2": _rows(12, 50.0)},
        {"M1": "sensor.m1", "M2": "sensor.m2"},
        expected_daylight_hours=12,
        day=_DAY,
        dropout_out=dropout,
    )

    assert daily  # the day was accepted
    assert dropout == {}


def test_every_dropout_reason_has_a_repair_issue():
    """A new gate that forgets its issue id would stall learning invisibly again
    — exactly the class of bug this whole tranche exists to end."""
    assert set(ISSUE_LEARNING_STALLED_BY_REASON) == set(DROPOUT_REASONS)


# ---------------------------------------------------------------------------
# (6) The nightly job actually calls the detector.
# ---------------------------------------------------------------------------


def test_nightly_records_the_outcome_of_every_actuals_read(monkeypatch):
    """Wiring guard: the detector is worthless if the nightly never feeds it."""
    from types import SimpleNamespace

    from custom_components.balcony_solar_forecast.core.types import ScoreboardState

    calls: list[tuple[date, bool]] = []

    class _Coordinator:
        def __init__(self) -> None:
            self.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
            self._store = _NightlyStore()
            self._scoreboard_state = ScoreboardState()
            self._drift_state = DriftState()
            self._site = _site(entities=("sensor.m1", None))
            self.data = None

        def _load_learner_states(self):
            pass

        def _persist_scoreboard_state(self):
            pass

        async def _snapshot_issued(self, today):
            pass

        def _catchup_days(self, latest):
            return [latest]

        async def _read_actuals_safe(self, day):
            return {"M1": 1000.0}, {"M1": {"h": 1.0}}

        def _record_actuals_outcome(self, day, *, accepted):
            calls.append((day, accepted))

        async def _train_and_guard(self, day):
            pass

        async def _score_scoreboard_day(self, day):
            pass

        async def _train_inverter_cal(self, day):
            pass

    class _NightlyStore:
        def __init__(self) -> None:
            self.actuals: dict[str, dict] = {}
            self.hourly: dict[str, dict] = {}

        def has_verified_power(self, iso):
            return self.has_verified_actuals(iso)

        def has_verified_actuals(self, iso):
            return iso in self.actuals

        def is_day_trained(self, iso):
            return False

        def record_verified_actuals(self, iso, daily, hourly, **_evidence):
            self.actuals[iso] = daily
            self.hourly[iso] = hourly

        def actuals_bindings(self, iso):
            return None

        def get_actuals(self, iso):
            return self.actuals.get(iso)

        def get_issued(self, iso):
            return None

    import asyncio
    from datetime import UTC, datetime

    coord = _Coordinator()
    asyncio.run(
        _nightly.async_nightly_job(coord, datetime(2026, 7, 21, 1, 30, tzinfo=UTC))
    )

    assert calls == [(date(2026, 7, 20), True)]


# ---------------------------------------------------------------------------
# (7) Entry setup actually schedules the channel check — both branches.
#
# Without these, replacing the ``async_schedule_channel_health_check()`` call in
# ``async_setup_entry`` with ``pass`` left the whole suite green: detector (1)
# would run in NO real installation and nothing would notice. The deferral to
# EVENT_HOMEASSISTANT_STARTED is the load-bearing part (it is the reason the
# check does not hang off ``_reconcile_config_fingerprint``), so both branches
# and the unsubscribe bookkeeping are pinned here.
# ---------------------------------------------------------------------------


class _OnceBus:
    """``async_listen_once`` with HA's real removal semantics.

    HA's ``_OneTimeListener`` removes itself BEFORE invoking the callback, so
    the unsub handed back to the caller is already spent once the event fired;
    calling it again reaches ``EventBus._async_remove_listener``, which logs
    "Unable to remove unknown job listener" as an ERROR with traceback. This
    fake raises on that second removal so the guard is tested, not assumed.
    """

    def __init__(self) -> None:
        self.listeners: dict[str, list] = {}
        self.unsub_calls = 0

    def async_listen_once(self, event_type, callback_):
        self.listeners.setdefault(event_type, []).append(callback_)

        def _unsub() -> None:
            self.unsub_calls += 1
            self.listeners[event_type].remove(callback_)  # ValueError if spent

        return _unsub

    def fire(self, event_type, event=None) -> None:
        for callback_ in list(self.listeners.get(event_type, ())):
            self.listeners[event_type].remove(callback_)  # HA removes first
            callback_(event)


class _StartupHass:
    def __init__(self, state) -> None:
        self.state = state
        self.bus = _OnceBus()


class _StartupEntry:
    def __init__(self) -> None:
        self.unloads: list = []

    def async_on_unload(self, func) -> None:
        self.unloads.append(func)

    def run_unloads(self) -> None:
        for func in self.unloads:
            func()


def _scheduling_coordinator(state):
    """Real ``async_schedule_channel_health_check`` on a bare coordinator."""
    from custom_components.balcony_solar_forecast.coordinator import (
        BalconySolarCoordinator,
    )

    coord = BalconySolarCoordinator.__new__(BalconySolarCoordinator)
    coord.hass = _StartupHass(state)
    coord.entry = _StartupEntry()
    checks: list[int] = []
    coord.async_check_actual_channels = lambda: checks.append(1)
    return coord, checks


def test_setup_entry_schedules_the_channel_health_check(monkeypatch):
    """Wiring guard: detector (1) is inert unless entry setup arms it."""
    import asyncio

    from custom_components import balcony_solar_forecast as integration

    calls: list[str] = []

    class _StubCoordinator:
        def __init__(self, hass, entry, *, fetcher, store) -> None:
            self.hass = hass

        async def async_prime_from_store(self) -> None:
            pass

        async def async_config_entry_first_refresh(self) -> None:
            pass

        def async_start_nightly_job(self) -> None:
            calls.append("nightly")

        def async_start_panel_observer(self) -> None:
            pass

        def async_schedule_channel_health_check(self) -> None:
            calls.append("channel_health")

        async def async_startup_catchup(self) -> None:
            pass

    class _StubStore:
        def __init__(self, hass, entry_id) -> None:
            pass

        async def async_load(self) -> None:
            pass

    class _ConfigEntries:
        async def async_forward_entry_setups(self, entry, platforms) -> None:
            pass

    class _Hass:
        def __init__(self) -> None:
            self.data: dict = {}
            self.bus = _OnceBus()
            self.config_entries = _ConfigEntries()

    class _Entry(_StartupEntry):
        entry_id = "abc"

        def async_create_background_task(self, hass, coro, name=None) -> None:
            coro.close()  # never scheduled here; do not warn about it

        def add_update_listener(self, listener):
            return lambda: None

    monkeypatch.setattr(integration, "OpenMeteoFetcher", lambda session: object())
    monkeypatch.setattr(integration, "ForecastStore", _StubStore)
    monkeypatch.setattr(integration, "BalconySolarCoordinator", _StubCoordinator)
    monkeypatch.setattr(
        integration, "async_get_clientsession", lambda hass: object()
    )

    assert asyncio.run(integration.async_setup_entry(_Hass(), _Entry())) is True
    assert "channel_health" in calls


def test_channel_check_runs_at_once_when_home_assistant_is_running():
    from homeassistant.core import CoreState

    coord, checks = _scheduling_coordinator(CoreState.running)
    coord.async_schedule_channel_health_check()

    assert checks == [1]
    assert coord.hass.bus.listeners == {}  # nothing deferred
    assert coord.entry.unloads == []


def test_channel_check_is_deferred_until_home_assistant_started():
    """Cold boot: checking before the inverter integration registered its
    entities would raise a false 'channel missing' alarm on every restart."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import CoreState

    coord, checks = _scheduling_coordinator(CoreState.starting)
    coord.async_schedule_channel_health_check()

    assert checks == []  # not yet — HA is still starting
    assert len(coord.hass.bus.listeners[EVENT_HOMEASSISTANT_STARTED]) == 1

    coord.hass.bus.fire(EVENT_HOMEASSISTANT_STARTED)

    assert checks == [1]


def test_unload_after_the_deferred_check_fired_does_not_unsubscribe_again():
    """A spent one-time unsub called again logs an ERROR + traceback — on the
    exact path the repair card recommends (boot -> reconfigure -> reload)."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import CoreState

    coord, checks = _scheduling_coordinator(CoreState.starting)
    coord.async_schedule_channel_health_check()
    coord.hass.bus.fire(EVENT_HOMEASSISTANT_STARTED)

    coord.entry.run_unloads()  # must not raise

    assert checks == [1]
    assert coord.hass.bus.unsub_calls == 0


def test_unload_before_start_detaches_the_pending_listener():
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import CoreState

    coord, checks = _scheduling_coordinator(CoreState.starting)
    coord.async_schedule_channel_health_check()

    coord.entry.run_unloads()

    assert coord.hass.bus.unsub_calls == 1
    assert coord.hass.bus.listeners[EVENT_HOMEASSISTANT_STARTED] == []

    coord.hass.bus.fire(EVENT_HOMEASSISTANT_STARTED)
    assert checks == []  # detached: a dead entry never runs the check


# ---------------------------------------------------------------------------
# (8) The recorder read actually PUBLISHES its verdict to the coordinator.
#
# ``async_read_actuals`` computes the dropout dict inside the recorder executor
# and hands it over with a single assignment to ``coord._last_actuals_dropout``.
# That assignment is the ONLY bridge to detector (2): without it the slot stays
# None forever, ``record_actuals_outcome`` takes its "no gate fired" early exit
# every night, the streak never advances and all three repair cards are dead
# code in every real installation. Deleting the line left the whole suite green,
# because every test above either calls ``_actuals_from_stats`` directly or sets
# the slot by hand. These drive the real function end to end instead.
# ---------------------------------------------------------------------------


class _FakeRecorderInstance:
    """Recorder stand-in: runs the executor job inline."""

    async def async_add_executor_job(self, target, *args):
        return target(*args)


def _patch_recorder_statistics(monkeypatch, stats_by_entity: dict[str, list[dict]]):
    """Patch both lookups ``async_read_actuals`` resolves at call time."""
    import homeassistant.components.recorder as rec_mod
    import homeassistant.components.recorder.statistics as stats_mod

    from tests.helpers.recorder import power_metadata

    monkeypatch.setattr(stats_mod, "get_metadata", power_metadata)
    monkeypatch.setattr(rec_mod, "get_instance", lambda hass: _FakeRecorderInstance())

    def _fake_statistics_during_period(
        hass, start, end, stat_ids, period, units, types
    ):
        return {
            eid: rows for eid, rows in stats_by_entity.items() if eid in stat_ids
        }

    monkeypatch.setattr(
        stats_mod, "statistics_during_period", _fake_statistics_during_period
    )


def _full_day_rows(value: float = 100.0) -> list[dict]:
    """Five-minute means for 24 hours, with a varying hourly signal."""
    return [
        {"start": row["start"] + slot * 300, "min": row["mean"], "mean": row["mean"], "max": row["mean"]}
        for row in _rows(24, value, start_hour=0)
        for slot in range(12)
    ]


def test_async_read_actuals_publishes_the_dropout_to_the_coordinator(monkeypatch):
    """THE bridge. A day the gates discarded must leave the reason on the
    coordinator, or the streak detector can never count a single day."""
    import asyncio

    from custom_components.balcony_solar_forecast._actuals import async_read_actuals

    coord = _Coord()
    # sensor.m2 delivers nothing at all -> dead-channel gate.
    _patch_recorder_statistics(monkeypatch, {"sensor.m1": _full_day_rows()})

    daily, hourly = asyncio.run(async_read_actuals(coord, _DAY))

    assert (daily, hourly) == ({}, {})
    dropout = coord._last_actuals_dropout
    assert dropout["reason"] == DROPOUT_REASON_DEAD_CHANNEL
    assert dropout["modules"] == ["M2"]
    assert dropout["entities"] == ["sensor.m2"]
    assert "2026-07-20T12:00:00+00:00" in dropout["missing_hours"]


def test_async_read_actuals_clears_the_slot_on_an_accepted_day(monkeypatch):
    """The other direction: a good day must not leave last night's verdict
    standing, or one bad night would count forever."""
    import asyncio

    from custom_components.balcony_solar_forecast._actuals import async_read_actuals

    coord = _Coord()
    coord._last_actuals_dropout = {
        "reason": DROPOUT_REASON_FROZEN_CHANNEL,
        "modules": ["M2"],
        "entities": ["sensor.m2"],
    }
    _patch_recorder_statistics(
        monkeypatch,
        {"sensor.m1": _full_day_rows(), "sensor.m2": _full_day_rows(50.0)},
    )

    daily, hourly = asyncio.run(async_read_actuals(coord, _DAY))

    assert set(daily) == {"M1", "M2"} and daily["M1"] > 0.0
    assert set(hourly) == {"M1", "M2"}
    assert coord._last_actuals_dropout is None


def test_async_read_actuals_without_channels_clears_the_slot(monkeypatch):
    """The early exit (no plane carries an ``actual_entity``) is not a gate
    verdict either — a stale reason surviving it would be counted as one."""
    import asyncio

    from custom_components.balcony_solar_forecast._actuals import async_read_actuals

    coord = _Coord(site=_site(entities=(None, None)))
    coord._last_actuals_dropout = {"reason": DROPOUT_REASON_LOW_COVERAGE}
    _patch_recorder_statistics(monkeypatch, {})

    assert asyncio.run(async_read_actuals(coord, _DAY)) == ({}, {})
    assert coord._last_actuals_dropout is None


# ---------------------------------------------------------------------------
# (9) The placeholders survive the trip into the issue registry — and the
#     translations actually have a slot for every one of them.
#
# Every test above monkeypatches ``_raise_repair_issue``, so dropping
# ``translation_placeholders=`` from the real one left the suite green while the
# repair dialog would render "{count} of {configured} configured measurement
# channels ..." verbatim. Naming the plane, the entity id and the day count is
# the entire value of these cards, so both halves are pinned here: the kwarg
# reaches ``ir.async_create_issue``, and the shipped en/de text formats with
# exactly those keys and no leftover slot.
# ---------------------------------------------------------------------------


class _FakeIssueRegistry:
    """``ir`` stand-in that records what the coordinator hands the registry."""

    def __init__(self, severity) -> None:
        self.created: list[dict] = []
        self.deleted: list[str] = []
        self.IssueSeverity = severity

    def async_create_issue(self, hass, domain, issue_id, **kwargs) -> None:
        self.created.append({"domain": domain, "issue_id": issue_id, **kwargs})

    def async_delete_issue(self, hass, domain, issue_id) -> None:
        self.deleted.append(issue_id)


def _registry_coordinator(monkeypatch, *, hass=None, site=None):
    """Real coordinator methods (incl. ``_raise_repair_issue``), fake registry."""
    from homeassistant.helpers import issue_registry as real_ir

    from custom_components.balcony_solar_forecast import coordinator as coord_mod

    registry = _FakeIssueRegistry(real_ir.IssueSeverity)
    monkeypatch.setattr(coord_mod, "ir", registry)

    coord = coord_mod.BalconySolarCoordinator.__new__(coord_mod.BalconySolarCoordinator)
    coord.hass = hass if hass is not None else _FakeHass({"sensor.m1"})
    coord._site = site if site is not None else _site()
    coord._store = _HealthStore()
    coord._last_actuals_dropout = None
    coord._channel_health = {"available": False}
    coord.entry = _RegistryEntry()
    return coord, registry


class _RegistryEntry:
    entry_id = "entry42"


def _render(issue_key: str, placeholders: dict, lang: str) -> str:
    """Format the SHIPPED translation with the captured placeholders.

    ``str.format`` raises on a slot the code does not fill, which is exactly the
    "renders as a raw slug" failure this pins — and the returned text is then
    asserted to carry the concrete, actionable values.
    """
    import json
    from pathlib import Path

    import custom_components.balcony_solar_forecast as pkg

    path = Path(pkg.__file__).parent / "translations" / f"{lang}.json"
    entry = json.loads(path.read_text(encoding="utf-8"))["issues"][issue_key]
    return f"{entry['title']}\n{entry['description']}".format(**placeholders)


@pytest.mark.parametrize("lang", ("en", "de"))
def test_missing_channel_card_reaches_the_registry_fully_rendered(monkeypatch, lang):
    """Detector (1), through the REAL ``_raise_repair_issue``."""
    coord, registry = _registry_coordinator(monkeypatch)  # sensor.m2 unknown

    coord.async_check_actual_channels()

    assert len(registry.created) == 1
    created = registry.created[0]
    assert created["issue_id"] == f"{ISSUE_ACTUAL_ENTITY_MISSING}_entry42"
    assert created["translation_key"] == ISSUE_ACTUAL_ENTITY_MISSING
    placeholders = created["translation_placeholders"]
    assert set(placeholders) == set(
        ISSUE_TRANSLATION_PLACEHOLDERS[ISSUE_ACTUAL_ENTITY_MISSING]
    )
    text = _render(ISSUE_ACTUAL_ENTITY_MISSING, placeholders, lang)
    assert "M2 (sensor.m2)" in text  # the row of the editor to fix
    assert "{" not in text


@pytest.mark.parametrize("lang", ("en", "de"))
def test_stalled_card_reaches_the_registry_fully_rendered(monkeypatch, lang):
    """Detector (2), same path: the day count and the channel must survive."""
    coord, registry = _registry_coordinator(
        monkeypatch, hass=_FakeHass({"sensor.m1", "sensor.m2"})
    )

    _run_streak(coord, DROPOUT_REASON_FROZEN_CHANNEL, LEARNING_STALLED_STREAK_DAYS)

    created = [
        c
        for c in registry.created
        if c["translation_key"] == ISSUE_LEARNING_STALLED_FROZEN_CHANNEL
    ]
    assert len(created) == 1
    placeholders = created[0]["translation_placeholders"]
    assert set(placeholders) == set(
        ISSUE_TRANSLATION_PLACEHOLDERS[ISSUE_LEARNING_STALLED_FROZEN_CHANNEL]
    )
    text = _render(ISSUE_LEARNING_STALLED_FROZEN_CHANNEL, placeholders, lang)
    assert str(LEARNING_STALLED_STREAK_DAYS) in text
    assert "M2 (sensor.m2)" in text
    assert "{" not in text


# ---------------------------------------------------------------------------
# (10) η out-of-band watchdog (SPEC §10): a persistently implausible measured
#      AC/DC ratio is a METERING defect (mis-scaled DC ports, an AC meter that
#      also sees house load), not an inverter property. The nightly calibration
#      refuses the folds silently; this detector makes the pattern visible
#      after INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS consecutive days and clears
#      it on the first day back in band.
# ---------------------------------------------------------------------------


def _eta_day(coord, day: date, median: float, *, ours: bool = True) -> None:
    """One nightly calibration verdict: the day's MEDIAN raw AC/DC ratio."""
    if ours:
        coord._store.issued[day.isoformat()] = {"status": "ok"}
    _channel_health.record_eta_calibration_outcome(coord, day, median_ratio=median)


def test_eta_oob_streak_raises_at_threshold_with_actionable_placeholders():
    from datetime import timedelta

    coord = _Coord()
    for offset in range(INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS - 1):
        _eta_day(coord, _DAY + timedelta(days=offset), 0.77)
    assert coord.raised == []  # below the threshold: silent
    assert coord._store.get_learning_health()["eta_oob_streak"] == (
        INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS - 1
    )

    last = _DAY + timedelta(days=INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS - 1)
    _eta_day(coord, last, 0.77)
    assert _issue_ids(coord) == [ISSUE_ETA_OUT_OF_BAND]
    placeholders = coord.raised[0][1]
    assert set(placeholders) == set(
        ISSUE_TRANSLATION_PLACEHOLDERS[ISSUE_ETA_OUT_OF_BAND]
    )
    assert placeholders["days"] == str(INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS)
    assert placeholders["last_day"] == last.isoformat()
    assert placeholders["median"].startswith("0.77")
    assert "0.90" in placeholders["band"] and "0.99" in placeholders["band"]

    # Idempotent: the catch-up sweep re-processes the same day — counted once.
    _eta_day(coord, last, 0.77)
    assert len(coord.raised) == 1
    assert coord._store.get_learning_health()["eta_oob_streak"] == (
        INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS
    )


def test_eta_oob_in_band_day_resets_and_deletes():
    from datetime import timedelta

    coord = _Coord()
    for offset in range(INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS):
        # > INVERTER_CAL_MAX: the AC meter also sees house load.
        _eta_day(coord, _DAY + timedelta(days=offset), 1.35)
    assert _issue_ids(coord) == [ISSUE_ETA_OUT_OF_BAND]

    good = _DAY + timedelta(days=INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS)
    _eta_day(coord, good, 0.96)
    assert coord.deleted == [ISSUE_ETA_OUT_OF_BAND]
    health = coord._store.get_learning_health()
    assert health["eta_oob_streak"] == 0
    assert health["eta_oob_last_day"] is None


def test_eta_oob_predating_days_never_count():
    """Fresh-install guard, same contract as the discard streak: a day we never
    issued a forecast for is pre-install history — its (legacy) metering says
    nothing about TODAY's wiring."""
    from datetime import timedelta

    coord = _Coord()
    for offset in range(INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS * 2):
        _eta_day(coord, _DAY + timedelta(days=offset), 0.77, ours=False)
    assert coord.raised == []
    assert coord._store.get_learning_health()["eta_oob_streak"] == 0


def test_eta_oob_streak_survives_on_the_real_store():
    """The eta keys ride the SAME persisted learning_health section (the shipped
    coercer must not strip them) and come back through the diagnostics summary."""
    store = _real_store()
    coord = _Coord(store=store)
    store.record_issued(_DAY.isoformat(), {"status": "ok"})

    _channel_health.record_eta_calibration_outcome(coord, _DAY, median_ratio=0.77)

    health = store.get_learning_health()
    assert health["eta_oob_streak"] == 1
    assert health["eta_oob_last_day"] == _DAY.isoformat()
    assert health["eta_oob_last_median"] == pytest.approx(0.77)
    assert coord.learning_health_summary()["eta_oob_streak"] == 1


@pytest.mark.parametrize("lang", ("en", "de"))
def test_eta_oob_card_reaches_the_registry_fully_rendered(lang):
    """The shipped translation formats with exactly the raised placeholders —
    no leftover slot, and the concrete median/band/day survive."""
    from datetime import timedelta

    coord = _Coord()
    for offset in range(INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS):
        _eta_day(coord, _DAY + timedelta(days=offset), 0.77)
    ((issue_id, placeholders),) = coord.raised
    assert issue_id == ISSUE_ETA_OUT_OF_BAND
    text = _render(ISSUE_ETA_OUT_OF_BAND, placeholders, lang)
    assert "{" not in text
    assert "0.77" in text
