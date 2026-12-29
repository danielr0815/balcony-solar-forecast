"""Open-Meteo client + payload parsing for Balcony Solar Forecast.

Owner: glue. One call every 30 min pulls the raw irradiance components
(GHI/DNI/DHI + 2 m temperature) at 15-min resolution plus the hourly
cloud / visibility / snow context. We transpose locally (SPEC §3), so the
fetch does NOT use Open-Meteo's server-side GTI param — hence there is no
azimuth conversion here; the only API-boundary convention in play is
``timezone=UTC`` and the fixed ``models=icon_seamless``.

The module is split so the *pure* parts — URL building, payload SHAPE
validation and the typed parse into a ``WeatherSeries`` — are importable
and unit-testable WITHOUT aiohttp (which only ships inside Home Assistant).
``aiohttp`` is imported lazily inside the network coroutine.

Timestamps: Open-Meteo returns local-naive ISO strings, but we request
``timezone=UTC``, so every ``time`` entry is a UTC wall-clock without a
suffix; we attach ``timezone.utc``. Interval semantics: minutely_15 and
hourly values are backward-averaged means over the interval that *ends* at
the stamped time for radiation — Open-Meteo documents shortwave_radiation
as the mean of the *preceding* 15 min. We therefore shift each 15-min
sample so ``WeatherSlot.start`` is the interval START (stamp − 15 min),
matching the core's "value = mean over [start, start+15min)" contract.
"""

from __future__ import annotations

import asyncio
import logging
import math
import random
from datetime import UTC, datetime, timedelta

from .const import (
    ENSEMBLE_FORECAST_DAYS,
    ENSEMBLE_GHI_VAR,
    ENSEMBLE_MODEL,
    ENSEMBLE_URL,
    OPEN_METEO_HOURLY,
    OPEN_METEO_MINUTELY_15,
    OPEN_METEO_MODEL,
    OPEN_METEO_URL,
    SLOT_MINUTES,
)
from .core.bias import valid_visibility
from .core.types import WeatherSeries, WeatherSlot

_LOGGER = logging.getLogger(__name__)

# Retry policy (SPEC §3: backoff with jitter, bounded tries).
MAX_TRIES = 3
_BASE_BACKOFF_SECONDS = 1.0
_MAX_BACKOFF_SECONDS = 20.0
_REQUEST_TIMEOUT_SECONDS = 30.0
# A server-requested wait (429 Retry-After) longer than this must NOT stall the
# recompute tick — raise immediately; the coordinator keeps serving the
# last-good cache and retries on its own cadence (SPEC §13 degradation ladder).
_RETRY_AFTER_MAX_INLINE_SECONDS = 30.0

_NEAR_TERM = timedelta(hours=24)


class FetchError(Exception):
    """Raised when a forecast could not be fetched or validated.

    ``retryable`` marks transient failures (network, 5xx, 429, malformed body)
    versus permanent ones (other 4xx client errors); the coordinator degrades
    the same way for both, but the flag aids logging and future backoff tuning.
    ``retry_after`` carries a server-requested wait in seconds (from a 429
    Retry-After header) when one was parseable; it stays None otherwise.
    """

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


# ---------------------------------------------------------------------------
# Pure helpers (no aiohttp) — URL, validation, parse
# ---------------------------------------------------------------------------


def build_params(latitude: float, longitude: float, forecast_days: int) -> dict[str, str]:
    """Build the Open-Meteo query params (SPEC §3, one call).

    Kept as an ordered dict of *strings* so it is trivially comparable in
    tests and free of client-library quirks. No azimuth/tilt params: we
    fetch raw components and transpose locally.
    """
    return {
        "latitude": _fmt_coord(latitude),
        "longitude": _fmt_coord(longitude),
        "minutely_15": ",".join(OPEN_METEO_MINUTELY_15),
        "hourly": ",".join(OPEN_METEO_HOURLY),
        "models": OPEN_METEO_MODEL,
        "forecast_days": str(int(forecast_days)),
        # UTC day rollover can precede local midnight. Include the preceding
        # UTC day to retain the whole current local day after the response shifts.
        "past_days": "1",
        "timezone": "UTC",
    }


def _fmt_coord(value: float) -> str:
    """Format a coordinate with enough precision, trimming noise."""
    return f"{float(value):.6f}"


def _require(payload: dict, key: str) -> dict:
    """Return ``payload[key]`` as a dict or raise a non-retryable FetchError."""
    block = payload.get(key)
    if not isinstance(block, dict):
        raise FetchError(
            f"Open-Meteo payload missing '{key}' block", retryable=False
        )
    return block


def _require_array(block: dict, key: str, expected_len: int | None) -> list:
    """Return ``block[key]`` as a list, checking length when given."""
    arr = block.get(key)
    if not isinstance(arr, list):
        raise FetchError(
            f"Open-Meteo array '{key}' missing or not a list", retryable=False
        )
    if expected_len is not None and len(arr) != expected_len:
        raise FetchError(
            f"Open-Meteo array '{key}' length {len(arr)} != {expected_len}",
            retryable=False,
        )
    return arr


def validate_payload(payload: object) -> None:
    """Validate the SHAPE of an Open-Meteo response (SPEC §3: not just 200).

    Checks that the ``minutely_15`` and ``hourly`` blocks exist, that every
    requested variable array is present, that each array matches its own
    ``time`` array length, and that the ``time`` arrays themselves are
    non-empty. Value contents (None allowed) are checked at parse time.
    Raises a non-retryable ``FetchError`` on any structural problem — a
    malformed body will not fix itself on retry.
    """
    if not isinstance(payload, dict):
        raise FetchError("Open-Meteo payload is not a JSON object", retryable=False)

    m15 = _require(payload, "minutely_15")
    hourly = _require(payload, "hourly")

    m15_time = _require_array(m15, "time", None)
    if not m15_time:
        raise FetchError("Open-Meteo minutely_15.time is empty", retryable=False)
    n15 = len(m15_time)
    for var in OPEN_METEO_MINUTELY_15:
        _require_array(m15, var, n15)

    h_time = _require_array(hourly, "time", None)
    if not h_time:
        raise FetchError("Open-Meteo hourly.time is empty", retryable=False)
    nh = len(h_time)
    for var in OPEN_METEO_HOURLY:
        _require_array(hourly, var, nh)


def forecast_coverage(weather: WeatherSeries, now: datetime) -> tuple[int, datetime, int]:
    """Prefer usable intervals in [now, now+24h), then the whole open horizon.

    A long tail must not outweigh a gap tomorrow or a single expiring slot
    today. Yesterday's samples lie outside both windows.
    """
    end = now + _NEAR_TERM
    step = timedelta(minutes=SLOT_MINUTES)
    near = total = 0
    last_end = now
    for slot in weather.slots:
        if slot.usable and slot.start + step > now:
            total += 1
            if slot.start < end:
                near += 1
                last_end = slot.start + step  # parse_weather enforces increasing time
    return near, last_end, total


def has_near_term_weather(weather: WeatherSeries, now: datetime) -> bool:
    return forecast_coverage(weather, now)[0] > 0


def require_forecast(weather: WeatherSeries, now: datetime) -> tuple[int, datetime, int]:
    """An outage can recover on retry. A real nighttime zero is a measurement."""
    coverage = forecast_coverage(weather, now)
    if not coverage[0]:
        raise FetchError("Payload has no usable future weather intervals in the next 24 hours")
    return coverage


def radiation_coverage(payload: dict) -> int:
    """Count non-null shortwave-radiation samples in a payload (0 if absent).

    A structural diagnostic only. Cache selection uses forecast_coverage.
    """
    m15 = payload.get("minutely_15") if isinstance(payload, dict) else None
    if not isinstance(m15, dict):
        return 0
    swr = m15.get("shortwave_radiation")
    if not isinstance(swr, list):
        return 0
    return sum(1 for v in swr if v is not None)


def _parse_time(value: object) -> datetime:
    """Parse an Open-Meteo (UTC, no suffix) ISO time into an aware UTC dt."""
    if not isinstance(value, str):
        raise FetchError(f"Non-string time value: {value!r}", retryable=False)
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as err:
        raise FetchError(
            f"Unparseable time '{value}': {err}", retryable=False
        ) from err
    # timezone=UTC requested: naive stamps are UTC wall-clock.
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _regular_times(values: list, step: timedelta) -> list[datetime]:
    """Reject duplicate, reversed, off-grid and gapped provider time axes."""
    times = [_parse_time(value) for value in values]
    if any(stamp.second or stamp.microsecond
           or stamp.minute % int(step.total_seconds() / 60) for stamp in times):
        raise FetchError("Open-Meteo time axis is off the expected grid", retryable=False)
    if any(right - left != step for left, right in zip(times, times[1:], strict=False)):
        raise FetchError("Open-Meteo time axis is not regular and increasing", retryable=False)
    return times


def _to_float(value: object) -> float | None:
    """Coerce an Open-Meteo scalar to float; None/absent stays None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _hourly_lookup(hourly: dict, var: str) -> dict[datetime, float | None]:
    """Map hour-start UTC datetimes to a scalar for one hourly variable."""
    times = hourly["time"]
    values = hourly[var]
    out: dict[datetime, float | None] = {}
    for t, v in zip(times, values, strict=False):
        out[_parse_time(t)] = _to_float(v)
    return out


def parse_weather(payload: dict) -> WeatherSeries:
    """Parse a validated Open-Meteo payload into a ``WeatherSeries``.

    Each 15-min radiation sample is a backward-average whose stamp marks the
    interval END; we shift by −15 min so ``WeatherSlot.start`` is the
    interval START (core contract). Hourly context (clouds/visibility/snow)
    is carried onto each 15-min slot by flooring the slot start to its hour;
    ``snowfall`` is already centimetres in the Open-Meteo hourly block
    (``hourly_units.snowfall == "cm"``) and is passed through unchanged onto
    the slot; ``snow_depth`` is metres. Missing radiation marks a slot unusable
    even though the numeric radiation fields have zero placeholders. Missing
    temperature or visibility stays None, so a gap cannot be used for physics
    or mistaken for fog (SPEC §8).
    """
    validate_payload(payload)  # defensive: parse never trusts an unchecked body

    m15 = payload["minutely_15"]
    hourly = payload["hourly"]

    times = _regular_times(m15["time"], timedelta(minutes=SLOT_MINUTES))
    _regular_times(hourly["time"], timedelta(hours=1))
    ghi = m15[OPEN_METEO_MINUTELY_15[0]]  # shortwave_radiation
    dni = m15[OPEN_METEO_MINUTELY_15[1]]  # direct_normal_irradiance
    dhi = m15[OPEN_METEO_MINUTELY_15[2]]  # diffuse_radiation
    temp = m15[OPEN_METEO_MINUTELY_15[3]]  # temperature_2m

    cloud_low = _hourly_lookup(hourly, "cloud_cover_low")
    cloud_mid = _hourly_lookup(hourly, "cloud_cover_mid")
    cloud_high = _hourly_lookup(hourly, "cloud_cover_high")
    visibility = _hourly_lookup(hourly, "visibility")
    snowfall = _hourly_lookup(hourly, "snowfall")
    snow_depth = _hourly_lookup(hourly, "snow_depth")

    slots: list[WeatherSlot] = []
    for i, stamp in enumerate(times):
        # Stamp = interval end (backward-averaged); slot start = stamp − 15 min.
        start = stamp - timedelta(minutes=SLOT_MINUTES)
        hour_key = start.replace(minute=0, second=0, microsecond=0)
        ghi_value = _to_float(ghi[i])
        dni_value = _to_float(dni[i])
        dhi_value = _to_float(dhi[i])
        # snowfall is already cm (hourly); snow_depth stays metres.
        slots.append(
            WeatherSlot(
                start=start,
                ghi=max(0.0, ghi_value or 0.0),
                dni=max(0.0, dni_value or 0.0),
                dhi=max(0.0, dhi_value or 0.0),
                radiation_complete=(
                    ghi_value is not None and dni_value is not None and dhi_value is not None
                ),
                ghi_present=ghi_value is not None,
                temp_c=_to_float(temp[i]),
                cloud_low=cloud_low.get(hour_key) or 0.0,
                cloud_mid=cloud_mid.get(hour_key) or 0.0,
                cloud_high=cloud_high.get(hour_key) or 0.0,
                visibility_m=valid_visibility(visibility.get(hour_key)),
                snowfall_cm=snowfall.get(hour_key) or 0.0,
                snow_depth_m=snow_depth.get(hour_key) or 0.0,
            )
        )
    return WeatherSeries(slots=tuple(slots))


# ---------------------------------------------------------------------------
# Ensemble weather (v0.16, SPEC §11.3) — separate endpoint, pure URL + parse
# ---------------------------------------------------------------------------


def build_ensemble_params(latitude: float, longitude: float) -> dict[str, str]:
    """Build the Open-Meteo ENSEMBLE query params (v0.16, SPEC §11.3).

    Only ``shortwave_radiation`` is requested (the members' GHI); the beam /
    diffuse recomposition per member is second-order and deliberately skipped —
    the ensemble contributes a per-slot RELATIVE spread, not a full engine pass.
    ``timezone=UTC`` matches the main fetch so stamps share one convention.
    """
    return {
        "latitude": _fmt_coord(latitude),
        "longitude": _fmt_coord(longitude),
        "hourly": ENSEMBLE_GHI_VAR,
        "models": ENSEMBLE_MODEL,
        "forecast_days": str(int(ENSEMBLE_FORECAST_DAYS)),
        "timezone": "UTC",
    }


def _ensemble_member_keys(hourly: dict) -> list[str]:
    """Every ``shortwave_radiation*`` array key in the ensemble hourly block.

    The live shape (recorded 2026-07-11, icon_seamless) carries the control
    member under the bare ``shortwave_radiation`` key plus the perturbed
    ``shortwave_radiation_member01`` .. ``_member39`` — ALL are treated as
    ensemble members (40 total), so the control run counts as one member.
    """
    return [
        k for k in hourly
        if isinstance(k, str) and k.startswith(ENSEMBLE_GHI_VAR)
    ]


def validate_ensemble(payload: object) -> None:
    """Validate the SHAPE of an Open-Meteo ENSEMBLE response (not just HTTP 200).

    Requires the ``hourly`` block, a non-empty ``time`` array, at least one
    ``shortwave_radiation*`` member array, and every member array to match the
    ``time`` length. Raises a non-retryable ``FetchError`` on any structural
    problem — a malformed body will not fix itself on retry. Value contents
    (None allowed) are handled at parse time. Mirrors ``validate_payload`` so the
    ensemble fetch degrades exactly like the main fetch.
    """
    if not isinstance(payload, dict):
        raise FetchError(
            "Open-Meteo ensemble payload is not a JSON object", retryable=False
        )
    hourly = _require(payload, "hourly")
    times = _require_array(hourly, "time", None)
    if not times:
        raise FetchError("Open-Meteo ensemble hourly.time is empty", retryable=False)
    n = len(times)
    member_keys = _ensemble_member_keys(hourly)
    if not member_keys:
        raise FetchError(
            "Open-Meteo ensemble carries no shortwave_radiation members",
            retryable=False,
        )
    for key in member_keys:
        _require_array(hourly, key, n)


def parse_ensemble(payload: dict) -> dict[str, list[float]]:
    """Parse a validated ensemble payload into ``{iso_utc_hour_start: [member GHI]}``.

    Each hourly stamp marks the interval END (backward mean; verified against the
    main /forecast API which stamps identically), so the key is shifted −1 h to
    the interval START — matching ``WeatherSlot.start`` hour keys, so the member
    GHI of an hour lines up with the deterministic GHI aggregated from the 15-min
    WeatherSeries for the SAME hour. Every ``shortwave_radiation*`` array (the
    control member under the bare key plus the perturbed ``_memberNN``) is one
    member; a None / non-numeric member value at an hour is dropped from that
    hour's list (so the per-hour member count can vary), and a negative GHI is
    clamped to 0. Never trusts an unchecked body (validates first). Returns a
    fresh dict; the caller keys the deterministic GHI the same way.
    """
    validate_ensemble(payload)  # defensive: parse never trusts an unchecked body
    hourly = payload["hourly"]
    times = hourly["time"]
    member_keys = _ensemble_member_keys(hourly)
    out: dict[str, list[float]] = {}
    for i, t in enumerate(times):
        # Stamp = interval end (backward mean); hour start = stamp − 1 h.
        hour_start = _parse_time(t) - timedelta(hours=1)
        members: list[float] = []
        for key in member_keys:
            v = _to_float(hourly[key][i])
            if v is None:
                continue
            members.append(max(0.0, v))
        out[hour_start.isoformat()] = members
    return out


# ---------------------------------------------------------------------------
# Network (aiohttp) — imported lazily so the pure parts test without it
# ---------------------------------------------------------------------------


def _backoff_delay(attempt: int) -> float:
    """Exponential backoff with full jitter for retry ``attempt`` (1-based)."""
    ceiling = min(_MAX_BACKOFF_SECONDS, _BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))
    return random.uniform(0.0, ceiling)


def _parse_retry_after(value: object) -> float | None:
    """Non-negative seconds from a Retry-After header, or None. Never raises.

    Only the delta-seconds form (RFC 7231) is honoured; an HTTP-date or any
    non-numeric value yields None — a plain retryable error with no server
    wait attached. A negative value is clamped to 0.
    """
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


class OpenMeteoFetcher:
    """Async Open-Meteo client with SHAPE validation and bounded retries.

    The ``aiohttp.ClientSession`` is injected (HA supplies a shared one via
    ``async_get_clientsession``); the fetcher never owns or closes it.
    """

    def __init__(
        self,
        session,
        *,
        url: str = OPEN_METEO_URL,
        ensemble_url: str = ENSEMBLE_URL,
    ) -> None:
        self._session = session
        self._url = url
        self._ensemble_url = ensemble_url

    async def async_fetch(
        self, latitude: float, longitude: float, forecast_days: int
    ) -> WeatherSeries:
        """Fetch, validate and parse one forecast into a ``WeatherSeries``.

        Retries transient failures up to ``MAX_TRIES`` with jittered backoff;
        a 4xx or a structurally invalid body fails fast (non-retryable).
        Always raises ``FetchError`` on failure — never returns partial data.
        """
        payload = await self._async_fetch_payload(
            latitude, longitude, forecast_days
        )
        return parse_weather(payload)

    async def async_fetch_raw(
        self, latitude: float, longitude: float, forecast_days: int, *, now: datetime | None = None,
    ) -> dict:
        """Fetch + validate and return the raw payload (for the last-good store)."""
        return await self._async_fetch_payload(latitude, longitude, forecast_days, now=now)

    async def async_fetch_ensemble_raw(
        self, latitude: float, longitude: float
    ) -> dict:
        """Fetch + SHAPE-validate one ENSEMBLE payload (v0.16, SPEC §11.3).

        Shares the main fetch's bounded-retry / backoff / 429 machinery but
        targets the ensemble endpoint and validates the ensemble shape. Raises
        ``FetchError`` on failure — the coordinator catches it and degrades to the
        learned bands, never touching the main degradation ladder.
        """
        params = build_ensemble_params(latitude, longitude)
        return await self._fetch_validated(
            params, validate_ensemble, url=self._ensemble_url
        )

    async def _async_fetch_payload(
        self, latitude: float, longitude: float, forecast_days: int, *, now: datetime | None = None,
    ) -> dict:
        """Fetch + SHAPE-validate one payload with bounded retries.

        Transient failures retry up to ``MAX_TRIES`` with jittered exponential
        backoff. A 429 carrying a parseable ``Retry-After`` overrides the
        jitter — we honour the server's wait exactly, but only inline it when
        it is short enough (<= ``_RETRY_AFTER_MAX_INLINE_SECONDS``) to hold the
        recompute tick open; a longer wait is re-raised immediately so the
        coordinator keeps serving the last-good cache and retries on its own
        cadence (SPEC §13). Non-retryable errors (other 4xx, malformed body)
        fail fast.
        """
        params = build_params(latitude, longitude, forecast_days)
        reference = now if now is not None else datetime.now(UTC)

        def validate_forecast(body: dict) -> None:
            require_forecast(parse_weather(body), reference)

        return await self._fetch_validated(params, validate_forecast)

    async def _fetch_validated(
        self, params: dict[str, str], validate, *, url: str | None = None
    ) -> dict:
        """Shared bounded-retry GET+validate loop (main + ensemble endpoints).

        ``url`` None targets ``self._url`` (the main /forecast endpoint) via the
        two-arg ``_request_once`` call the retry tests drive; a non-None ``url``
        (the ensemble endpoint) is passed through. ``validate`` is the SHAPE
        validator to run on each success body. See ``_async_fetch_payload`` for
        the retry / Retry-After semantics.
        """
        import aiohttp  # lazy: only present inside Home Assistant

        last_error: FetchError | None = None
        for attempt in range(1, MAX_TRIES + 1):
            try:
                if url is None:
                    payload = await self._request_once(aiohttp, params)
                else:
                    payload = await self._request_once(aiohttp, params, url=url)
                validate(payload)
                return payload
            except FetchError as err:
                last_error = err
                if not err.retryable or attempt == MAX_TRIES:
                    raise
                if err.retry_after is not None:
                    # A too-long server wait must not stall the tick (SPEC §13).
                    if err.retry_after > _RETRY_AFTER_MAX_INLINE_SECONDS:
                        raise
                    delay = err.retry_after
                else:
                    delay = _backoff_delay(attempt)
                _LOGGER.debug(
                    "Open-Meteo fetch attempt %d/%d failed (%s); retrying in %.1fs",
                    attempt,
                    MAX_TRIES,
                    err,
                    delay,
                )
                await asyncio.sleep(delay)
        # Unreachable: the loop either returns or raises.
        raise last_error or FetchError("Open-Meteo fetch failed")

    async def _request_once(
        self, aiohttp, params: dict[str, str], *, url: str | None = None
    ) -> dict:
        """One HTTP GET; classify errors into retryable / non-retryable.

        ``url`` defaults to the main endpoint (``self._url``); the ensemble fetch
        passes its own endpoint through.
        """
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.get(
                url or self._url, params=params, timeout=timeout
            ) as resp:
                status = resp.status
                if status >= 500:
                    raise FetchError(
                        f"Open-Meteo server error {status}", retryable=True
                    )
                # 429 is a transient rate limit, NOT a permanent client error:
                # honour Retry-After when the server sends a parseable seconds
                # value so we do not hammer it inside the backoff budget.
                if status == 429:
                    raise FetchError(
                        "Open-Meteo rate limited (429)",
                        retryable=True,
                        retry_after=_parse_retry_after(
                            resp.headers.get("Retry-After")
                        ),
                    )
                if status >= 400:
                    raise FetchError(
                        f"Open-Meteo client error {status}", retryable=False
                    )
                try:
                    return await resp.json()
                except (aiohttp.ContentTypeError, ValueError):
                    raise FetchError(
                        "Open-Meteo returned non-JSON body", retryable=True
                    ) from None
        except FetchError:
            raise
        except TimeoutError:
            raise FetchError(
                "Open-Meteo request timed out", retryable=True
            ) from None
        except aiohttp.ClientError:
            raise FetchError(
                "Open-Meteo request failed", retryable=True
            ) from None
