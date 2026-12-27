"""Local-day headlines without transient intraday uplift."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from homeassistant.util import dt as dt_util

from .const import INTRADAY_NEUTRAL, SLOT_HOURS
from .core import ForecastResult
from .core import bias as bias_mod


@dataclass(frozen=True)
class DayAhead:
    """Fast learner settings used only for results lacking day-ahead watts."""

    scalar: float
    fast_enabled: bool

    def dc_kwh(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's kWh with the transient intraday scalar divided back out.

        ``energy_today_kwh`` must be a STABLE day-ahead expectation, not a live
        nowcast. The intraday scalar is applied forward-only and decays to 1.0
        over ``INTRADAY_APPLY_HORIZON_MINUTES`` (see ``_build_learner_hooks``);
        folding it into a full-day SUM makes the displayed total balloon in the
        morning (the whole large day is still forward, so the scalar has maximum
        leverage) and settle back to the day-ahead floor by early afternoon (the
        big hours are now in the frozen past) — a spurious intraday hump of the
        headline even though the underlying forecast has not changed.

        The engine supplies a second curve with the shademap and day-ahead
        bias and applies physical clipping by inverter group before summing.
        The served watts and Wh curves retain their transient correction.
        """
        return self._today_kwh(
            now, result.slot_starts, result.total_watts,
            result.corrected_unclamped_watts, result.slot_ceilings,
            result.dayahead_watts,
        )

    def ac_kwh(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's day-ahead kWh on the AC basis."""
        return self._today_kwh(
            now, result.slot_starts, result.ac_watts,
            result.ac_corrected_unclamped_watts, result.ac_slot_ceilings,
            result.ac_dayahead_watts,
        )

    def _slot_strips(
        self,
        now: datetime,
        slot_starts: Sequence[datetime],
        watts_series: Sequence[float],
        prereclamp: Sequence[float],
        ceilings: Sequence[float],
        dayahead_watts: Sequence[float] = (),
    ) -> Iterator[tuple[int, float, float]]:
        """Yield ``(index, served_watts, dayahead_watts)`` per local-today slot.

        Prefer the engine's independently group-clipped day-ahead series.
        For results that lack it, retain the legacy aggregate estimator.
        """
        have_dayahead = len(dayahead_watts) == len(watts_series)
        have_prereclamp = len(prereclamp) == len(watts_series)
        have_ceilings = len(ceilings) == len(watts_series)
        local_today = dt_util.as_local(now).date()
        for i, (start, watts) in enumerate(
            zip(slot_starts, watts_series, strict=False)
        ):
            start_utc = dt_util.as_utc(start)
            if dt_util.as_local(start_utc).date() != local_today:
                continue
            if have_dayahead:
                yield i, watts, dayahead_watts[i]
                continue
            factor = self._intraday_factor_for_slot(start_utc, now)
            if have_prereclamp and prereclamp[i] - watts > 1e-6:
                # Re-clamp bit: recover the scalar-free served value from the
                # pre-re-clamp total and cap it at the physical ceiling. Without a
                # ceiling series (older result) keep the served ceiling unchanged.
                if have_ceilings:
                    scalar_free = min(prereclamp[i] / factor, ceilings[i])
                else:
                    scalar_free = watts
            else:
                scalar_free = watts / factor
            yield i, watts, scalar_free

    def _today_kwh(
        self,
        now: datetime,
        slot_starts: Sequence[datetime],
        watts_series: Sequence[float],
        prereclamp: Sequence[float],
        ceilings: Sequence[float],
        dayahead_watts: Sequence[float] = (),
    ) -> float | None:
        """Shared scalar-stripping headline roll-up for one served curve.

        Sums today's local-day slots of the scalar-free per-slot values from
        :meth:`_slot_strips`. Returns None when no slot falls on the
        local today.
        """
        total_wh = 0.0
        seen = False
        for _i, _served, scalar_free in self._slot_strips(
            now, slot_starts, watts_series, prereclamp, ceilings,
            dayahead_watts,
        ):
            seen = True
            total_wh += scalar_free * SLOT_HOURS
        return round(total_wh / 1000.0, 3) if seen else None

    def ac_p10_kwh(
        self, result: ForecastResult, now: datetime
    ) -> float | None:
        """Today's AC P10 headline with the intraday scalar stripped ASYMMETRICALLY.

        Under a large intraday scalar the served band scales up as one, so a spike
        lifted the DAILY P10 above the end-of-day actual (FOR-7: p10 > Ist on 3/6
        days). The P90 daily sensor keeps the scalar (an up-correction may widen
        the optimistic tail); the P10 must not RISE from a high scalar. Per
        local-today slot the served P10 band watts (``result.ac_p10_watts``) are
        scaled by ``min(1, scalar_free/served)`` of the CENTRAL AC strip: a factor
        > 1 divides out (band drops toward its day-ahead value), a factor <= 1
        keeps the served (down-corrected) band. Returns None when no AC band was
        issued this cycle (``ac_p10_watts`` empty) or no slot is today.
        """
        p10w = result.ac_p10_watts
        if not p10w:
            return None
        total_wh = 0.0
        seen = False
        for i, served, scalar_free in self._slot_strips(
            now, result.slot_starts, result.ac_watts,
            result.ac_corrected_unclamped_watts, result.ac_slot_ceilings,
            result.ac_dayahead_watts,
        ):
            if i >= len(p10w):
                continue
            seen = True
            ratio = scalar_free / served if served > 1e-9 else 1.0
            total_wh += p10w[i] * min(1.0, ratio) * SLOT_HOURS
        return round(total_wh / 1000.0, 3) if seen else None

    def _intraday_factor_for_slot(
        self, start_utc: datetime, now: datetime
    ) -> float:
        """Recover the intraday multiplier for legacy DC and AC curves.

        Only an enabled fast learner with a non-neutral scalar affects the
        current or a future slot (age > -15 min). The intraday factor is
        clamped to a positive minimum for safe division.
        """
        scalar = self.scalar
        fast_active = (
            self.fast_enabled
            and scalar != INTRADAY_NEUTRAL
        )
        if not fast_active:
            return 1.0
        age_min = (start_utc - now).total_seconds() / 60.0
        if age_min > -15.0:  # matches the slot_factor gate
            return bias_mod.intraday_factor_at(max(0.0, age_min), scalar)
        return 1.0
