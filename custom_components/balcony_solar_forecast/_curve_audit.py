"""Stage the curve revision audit before publishing a forecast (SPEC §14.4)."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from ._glue_util import _iso
from .const import HEADLINE_REVISION_THRESHOLD_KWH

# The three published AC day-headline keys, indexed by day offset (today=0) —
# the values whose significant revisions the curve audit counts (SPEC §14.4).
_HEADLINE_KEYS_AC = (
    "energy_today_kwh_ac",
    "energy_tomorrow_kwh_ac",
    "energy_d2_kwh_ac",
)


def stage_revisions(
    data: dict[str, Any], now: datetime, fetched_at: datetime | None,
    audit: dict[str, Any], baseline: dict[str, dict[int, float]],
) -> tuple[dict[str, Any], dict[str, dict[int, float]], bool]:
    """Count significant (> 0.5 kWh) revisions of the published AC headlines.

    Compares the three ``energy_{today,tomorrow,d2}_kwh_ac`` values of this
    freshly built payload against the per-target-date baseline of the
    previous tick. Keying on the TARGET CALENDAR DATE (not the day offset)
    is what keeps the midnight rollover from masquerading as a revision:
    tomorrow's value becoming today's value for the same date compares
    equal and counts nothing.

    The counter rolls over lazily on the first tick of a new local day
    (today -> yesterday, restart-safe via the store); ``yesterday`` is
    zeroed when the stored day is not the actual previous day (a multi-day
    gap must not relabel a stale count as "yesterday"). Each revision
    records its provenance: ``payload_refreshed`` is True exactly when this
    tick's fetch REPLACED the weather payload (``_last_fetched_at is now``
    — the keep-richer branch deliberately does not advance it), separating
    real model revisions from learner/bucket noise.
    """
    local_today = dt_util.as_local(now).date()
    today_iso = local_today.isoformat()
    audit = deepcopy(audit)
    baseline = deepcopy(baseline)
    changed = False
    if audit["day"] != today_iso:
        yesterday_iso = (local_today - timedelta(days=1)).isoformat()
        audit["revisions_yesterday"] = (
            audit["revisions_today"]
            if audit["day"] == yesterday_iso
            else {"d0": 0, "d1": 0, "d2": 0}
        )
        audit["revisions_today"] = {"d0": 0, "d1": 0, "d2": 0}
        audit["day"] = today_iso
        changed = True
    # Prune baselines that can never compare again (outside the window
    # yesterday..day-after-tomorrow).
    keep = {
        (local_today + timedelta(days=d)).isoformat() for d in range(-1, 3)
    }
    for date_iso in list(baseline):
        if date_iso not in keep:
            del baseline[date_iso]
    for offset, key in enumerate(_HEADLINE_KEYS_AC):
        new = data.get(key)
        if new is None:
            continue
        date_iso = (local_today + timedelta(days=offset)).isoformat()
        old = baseline.get(date_iso, {}).get(offset)
        if (
            old is not None
            and abs(float(new) - old) > HEADLINE_REVISION_THRESHOLD_KWH
        ):
            audit["revisions_today"][f"d{offset}"] += 1
            audit["last_revision"] = {
                "at": _iso(now),
                "date": date_iso,
                "day_offset": offset,
                "old_kwh": round(old, 3),
                "new_kwh": round(float(new), 3),
                "payload_refreshed": (
                    fetched_at is not None and fetched_at == now
                ),
            }
            changed = True
        baseline.setdefault(date_iso, {})[offset] = float(new)
    return audit, baseline, changed

def summary(
    data: dict[str, Any], now: datetime, eta: tuple[float | None, str], audit: dict[str, Any]
) -> dict[str, Any]:
    """The compact, recorder-friendly audit block for ``self.data``.

    Per local day (d0..d2): the wh_period day sums on BOTH bases (the DC
    ``daily_kwh`` and served-AC ``daily_kwh_ac`` roll-ups are exactly the
    curve sums the bulky — and recorder-excluded — attributes carry) plus
    the published AC state, so a consumer can cross-check
    Σ(wh_period_ac) == state without history access. The eta fields carry
    the shared configured or learned scalar actually applied, if any.
    The implicit per-day eta stays directly visible as
    ac_wh / dc_wh. Revision counters come from the staged revisions.
    """
    local_today = dt_util.as_local(now).date()
    daily_dc = data.get("daily_kwh") or {}
    daily_ac = data.get("daily_kwh_ac") or {}
    days: list[dict[str, Any]] = []
    for offset, key in enumerate(_HEADLINE_KEYS_AC):
        date_iso = (local_today + timedelta(days=offset)).isoformat()
        dc = daily_dc.get(date_iso)
        ac = daily_ac.get(date_iso)
        state = data.get(key)
        if dc is None and ac is None and state is None:
            continue
        days.append(
            {
                "date": date_iso,
                "day_offset": offset,
                "dc_wh": (
                    None if dc is None else round(float(dc) * 1000.0, 1)
                ),
                "ac_wh": (
                    None if ac is None else round(float(ac) * 1000.0, 1)
                ),
                "state_kwh": (
                    None if state is None else round(float(state), 3)
                ),
            }
        )
    effective, source = eta
    last = audit.get("last_revision")
    return {
        "eta_effective": round(effective, 4) if effective is not None else None,
        "eta_source": source,
        "days": days,
        "revisions_today": dict(audit["revisions_today"]),
        "revisions_yesterday": dict(audit["revisions_yesterday"]),
        "last_revision": dict(last) if isinstance(last, dict) else None,
    }
