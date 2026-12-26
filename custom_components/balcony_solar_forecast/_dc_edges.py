"""Conservative Recorder evidence for the boundaries of a Hoymiles operating day."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import _dc_counters
from ._actuals import _five_minute_buckets
from ._meter_bindings import conflicting_meters, dc_bindings
from .const import CHANNEL_PLAUSIBILITY_MAX_WP_FRAC
from .core.measurement_quality import power_watts
from .core.solpos import sun_position

_LOGGER = logging.getLogger(__name__)
_STEP = timedelta(minutes=5)
_SYNC = timedelta(seconds=2)
_WAKE_GAP_MAX = timedelta(minutes=1)
# The archived 2-port devices woke at or below 0.9 W and became unavailable
# after a reading at or below 0.6 W. Treat these as bounded evidence.
_EDGE_MAX_W = 1.0
_TWILIGHT_DEGREES = 4.0


@dataclass(frozen=True)
class _Port:
    power: str
    error: str
    counters: _dc_counters.CounterBinding
    valid_from: datetime
    registry_id: str


@dataclass(frozen=True)
class _PowerSpan:
    first_at: datetime
    first_w: float
    last_at: datetime
    last_w: float
    off_at: datetime | None
    known_asleep: bool
    transitions: tuple[tuple[datetime, bool], ...]


def _registry_pairs(hass, powers):
    counter_bindings = _dc_counters.resolve_bindings(hass, powers)
    if not counter_bindings:
        return {}, {}
    registry = er.async_get(hass)
    groups = defaultdict(list)
    ports = {}
    for module, entity in powers.items():
        power = registry.async_get(entity)
        if power is None or power.platform != _dc_counters._PLATFORM:
            continue
        match = _dc_counters._POWER_ID.fullmatch(power.unique_id)
        if match is None:
            continue
        groups[power.config_entry_id, power.device_id].append(module)
        error_unique_id = match[1] + ".error_code"
        error_id = registry.async_get_entity_id("sensor", power.platform, error_unique_id)
        error = registry.async_get(error_id) if error_id else None
        binding = counter_bindings.get(module)
        if (binding is not None and error is not None and not error.disabled
                and error.platform == power.platform and error.unique_id == error_unique_id
                and error.device_id == power.device_id and error.config_entry_id == power.config_entry_id):
            ports[module] = _Port(entity, error_id, binding, max(binding.valid_from, error.modified_at), error.id)
    pairs = [tuple(group) for group in groups.values() if len(group) == 2 and all(m in ports for m in group)]
    return {m: ports[m] for pair in pairs for m in pair}, {pair[0]: pair[1] for pair in pairs}


def _history_values(rows, entity, valid_from, before, end):
    """Keep ordered original events and ignore entries predating the binding."""
    result = []
    previous = before
    for row in rows:
        at = row.last_updated
        if at.tzinfo is None or row.entity_id != entity:
            return None
        at = at.astimezone(UTC)
        if at >= end:
            break
        if at <= previous:
            return None
        previous = at
        if at >= valid_from:
            result.append((at, row.state, row.attributes))
    return result


def _power_span(history, port, before, start, end):
    rows = _history_values(history.get(port.power, ()), port.power, port.valid_from, before, end)
    if rows is None:
        return None
    observed = None
    transitions = []
    first = last = None
    for at, state, attrs in rows:
        watts = None if state == "unavailable" else power_watts(state)
        if state != "unavailable" and (watts is None or attrs.get("unit_of_measurement") != "W"):
            return None
        online = watts is not None
        if at < start:
            observed = online
            continue
        if online != observed:
            transitions.append((at, online))
        observed = online
        if watts is not None:
            last = at, watts
            if first is None:
                first = last
    if first is None or last is None:
        return None
    first_at, first_w = first
    last_at, last_w = last
    asleep = any(state == "unavailable" and at < first_at for at, state, _ in rows)
    # A previous unavailable state is evidence only if the next observed
    # online transition is this day's first reading.
    known_asleep = asleep and (first_at, True) in transitions
    off_at = transitions[-1][0] if transitions and not transitions[-1][1] else None
    return _PowerSpan(first_at, first_w, last_at, last_w, off_at, known_asleep,
                      tuple(transitions))


def _pair_status(start_status, end_status, issue=None):
    if issue is None:
        issue = "sleep_consistent" if start_status == end_status == "sleep_consistent" else "edges_unverified"
    return {"status": issue, "start_status": start_status, "end_status": end_status}


def _same_events(first, second):
    return len(first) == len(second) and all(
        a_type == b_type and abs(a - b) <= _SYNC
        for (a, a_type), (b, b_type) in zip(first, second, strict=True)
    )


def _internal_transitions(span):
    return tuple((at, online) for at, online in span.transitions if span.first_at < at <= span.last_at)


def _wake_gap(span):
    events = _internal_transitions(span)
    if len(events) == 2:
        (down, _), (up, _) = events
        if up - down <= _WAKE_GAP_MAX and up - span.first_at <= _STEP:
            return down, up
    return None


def _counter_wake_gap(history, port, gap, bounds):
    events = _dc_counters._events(history.get(port.counters.daily, ()), port.counters.daily,
                                  bounds, port.counters.valid_from)
    counter_span = _dc_counters._span(events[1], 0) if events else None
    return bool(counter_span and counter_span[1] and all(
        abs(first - second) <= _SYNC for first, second in zip(gap, counter_span[1], strict=True)
    ))


def _counters_match_span(history, port, start, end, span):
    rows = history.get(port.counters.daily, ())
    online = [row.last_updated for row in rows
              if start <= row.last_updated < end and row.state != "unavailable"]
    return bool(online and abs(online[0] - span.first_at) <= _SYNC
                and (span.off_at is None or online[-1] <= span.off_at + _SYNC))


def _errors_clear(history, port, before, start, end, span, gap):
    rows = _history_values(history.get(port.error, ()), port.error, port.valid_from, before, end)
    if rows is None:
        return False
    # Require a same-day zero close to wake and a continuous benign state
    # through the last power reading. A fault during the day vetoes evidence.
    first_zero = last_zero = None
    terminal_code = None
    for at, code, _ in rows:
        if at < start:
            continue
        if at <= span.last_at:
            terminal_code = code
        if code == "0":
            first_zero = at if first_zero is None else first_zero
            if at <= span.last_at:
                last_zero = at
        elif code != "unavailable" or (
            first_zero is not None and at < span.last_at
            and (gap is None or not gap[0] - _SYNC <= at <= gap[1] + _SYNC)
        ):
            return False
    if (terminal_code != "0" or first_zero is None
            or not span.first_at - _SYNC <= first_zero <= span.first_at + _STEP):
        return False
    return gap is None or (last_zero is not None and gap[1] - _SYNC <= last_zero)


def _bucket_status(rows, span, start, end, max_w):
    samples = {
        hour + timedelta(minutes=minute): sample
        for hour, offsets in _five_minute_buckets(rows).items()
        for minute, sample in offsets.items()
        if start <= hour + timedelta(minutes=minute) and hour + timedelta(minutes=minute) + _STEP <= end
    }
    if not samples:
        return "missing_statistics", None, None
    first, last = min(samples), max(samples)
    if len(samples) != (last - first) // _STEP + 1 or any(
        sample is None or sample[1] > max_w for sample in samples.values()
    ):
        return "internal_statistics_gap", None, None
    first_sample, last_sample = samples[first], samples[last]
    assert first_sample is not None and last_sample is not None
    final_at = span.off_at if span.off_at is not None else span.last_at
    if not first <= span.first_at < first + _STEP or not last <= final_at <= last + _STEP:
        return "statistics_history_mismatch", None, None
    return None, first_sample[1], last_sample[1]


def _twilight(at, site, rising):
    elevation = sun_position(at, site.latitude, site.longitude)[1]
    later = sun_position(at + _STEP, site.latitude, site.longitude)[1]
    return abs(elevation) <= _TWILIGHT_DEGREES and (later > elevation if rising else later < elevation)


def _edge_status(spans, maxima, site, *, rising):
    if rising:
        if not all(span.known_asleep for span in spans):
            return "wake_transition_missing"
        stamps = [span.first_at for span in spans]
        low = all(span.first_w <= _EDGE_MAX_W for span in spans)
    else:
        stamps = [span.off_at for span in spans if span.off_at is not None]
        if len(stamps) != len(spans):
            return "sleep_transition_missing"
        low = all(span.last_w <= _EDGE_MAX_W for span in spans)
        if any(not timedelta(0) <= at - span.last_at <= _STEP
               for at, span in zip(stamps, spans, strict=True)):
            return "stale_power_before_sleep"
    if abs(stamps[0] - stamps[1]) > _SYNC:
        return "asymmetric_port_transition"
    if not low or any(value > _EDGE_MAX_W for value in maxima):
        return "edge_power_high"
    if not all(_twilight(at, site, rising) for at in stamps):
        return "outside_twilight"
    return "sleep_consistent"


def _pair_evidence(pair, ports, history, stats, site, wp, bounds):
    before, start, end, _ = bounds
    spans = [_power_span(history, ports[m], before, start, end) for m in pair]
    if any(span is None for span in spans):
        return {m: _pair_status("power_history_missing", "power_history_missing", "power_history_missing") for m in pair}
    limits = {m: wp[m] * CHANNEL_PLAUSIBILITY_MAX_WP_FRAC for m in pair}
    hours = (end - start).total_seconds() / 3600
    counters = {m: _dc_counters.measure(ports[m].counters, history, bounds, hours * limits[m]) for m in pair}

    def result(start_status, end_status, issue=None):
        evidence = {m: _pair_status(start_status, end_status, issue) for m in pair}
        for m, span in zip(pair, spans, strict=True):
            evidence[m].update(first_power_at=span.first_at.isoformat(), last_power_at=span.last_at.isoformat())
            if span.off_at is not None:
                evidence[m]["unavailable_at"] = span.off_at.isoformat()
            if transitions := _internal_transitions(span):
                evidence[m]["internal_transitions"] = [
                    {"at": at.isoformat(), "available": online} for at, online in transitions
                ]
        for m, observation in counters.items():
            if observation is not None:
                evidence[m].update(counter_wh=observation.wh, counter_basis=_dc_counters.BASIS)
        return evidence

    gaps = [_wake_gap(span) for span in spans]
    internal = [_internal_transitions(span) for span in spans]
    if any(internal) and (not _same_events(*internal) or not all(gaps)):
        return result("internal_power_outage", "internal_power_outage", "internal_power_outage")
    if any(gap and not _counter_wake_gap(history, ports[m], gap, bounds)
           for m, gap in zip(pair, gaps, strict=True)):
        return result("wake_gap_unverified", "wake_gap_unverified", "wake_gap_unverified")
    stats_checks = [_bucket_status(stats.get(m), span, start, end, limits[m])
                    for m, span in zip(pair, spans, strict=True)]
    if issue := next((issue for issue, _, _ in stats_checks if issue), None):
        return result(issue, issue, issue)
    start_status = _edge_status(spans, [row[1] for row in stats_checks], site, rising=True)
    end_status = _edge_status(spans, [row[2] for row in stats_checks], site, rising=False)
    if start_status != "sleep_consistent" or end_status != "sleep_consistent":
        return result(start_status, end_status)
    if not all(_errors_clear(history, ports[m], before, start, end, span, gap)
               for m, span, gap in zip(pair, spans, gaps, strict=True)):
        return result(start_status, end_status, "error_code_unverified")
    if not all(counters[m] is not None and _counters_match_span(history, ports[m], start, end, span)
               for m, span in zip(pair, spans, strict=True)):
        return result(start_status, end_status, "counter_unverified")
    return result(start_status, end_status)


async def async_edge_evidence(coord, day: date, stats: dict[str, list[dict]]) -> dict[str, dict]:
    """Describe corroborated edge observations without altering any power statistics."""
    from homeassistant.components.recorder import get_instance, history

    from ._nightly import _local_day_bounds

    site = coord._site
    hass = coord.hass
    conflicts = conflicting_meters(site)
    powers = {m: entity for m, entity in dc_bindings(site).items() if entity not in conflicts}
    evidence = {plane.name: _pair_status("unsupported_port_pair", "unsupported_port_pair", "unsupported_port_pair")
                for plane in site.planes}
    ports, pairs = _registry_pairs(hass, powers)
    if not pairs:
        return evidence
    before = dt_util.as_utc(_local_day_bounds(day - timedelta(days=1))[0])
    start, end = map(dt_util.as_utc, _local_day_bounds(day))
    after = min(dt_util.utcnow(), dt_util.as_utc(_local_day_bounds(day + timedelta(days=1))[1]))
    pairs = {a: b for a, b in pairs.items()
             if ports[a].valid_from < start and ports[b].valid_from < start}
    if not pairs or after <= end:
        return evidence
    bounds = before, start, end, after
    wp = {plane.name: plane.wp for plane in site.planes}
    entities = sorted({entity for first, second in pairs.items() for m in (first, second)
                       for entity in (ports[m].power, ports[m].error, ports[m].counters.daily, ports[m].counters.total)})

    def collect():
        rows = history.get_significant_states(
            hass, before, after, entity_ids=entities, include_start_time_state=False,
            significant_changes_only=False,
        )
        return {module: proof for pair in pairs.items() for module, proof in
                _pair_evidence(pair, ports, rows, stats, site, wp, bounds).items()}

    try:
        proof = await get_instance(hass).async_add_executor_job(collect)
    except Exception:
        _LOGGER.debug("Could not read Hoymiles edge history", exc_info=True)
        proof = {m: _pair_status("recorder_error", "recorder_error", "recorder_error")
                 for first, second in pairs.items() for m in (first, second)}
    if (coord._site is site and _registry_pairs(hass, powers)[0] == ports
            and tuple(map(dt_util.as_utc, _local_day_bounds(day))) == (start, end)):
        evidence.update(proof)
    return evidence
