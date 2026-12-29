"""In-memory bootstrap service doubles and stubbed data pipeline."""

from __future__ import annotations

from custom_components.balcony_solar_forecast import _bootstrap as bs
from custom_components.balcony_solar_forecast.const import DEFAULT_SITE, DOMAIN
from custom_components.balcony_solar_forecast.core import SiteConfig
from custom_components.balcony_solar_forecast.core.bootstrap_build import (
    BootstrapAccumulator,
)
from custom_components.balcony_solar_forecast.core.types import BiasCell


class _FakeConfig:
    time_zone = "Europe/Berlin"


class _FakeHass:
    def __init__(self, store):
        self.data = {DOMAIN: store}
        self.config = _FakeConfig()

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class _FakeCoordinator:
    def __init__(self, site=None):
        self._site = site if site is not None else SiteConfig.from_dict(DEFAULT_SITE)
        from custom_components.balcony_solar_forecast._operations import (
            LearnerOperations,
        )
        self._operations = LearnerOperations()
        self._bootstrap_lock = self._operations.lock
        self.imported = None

    async def async_import_bootstrap(self, data, *, dry_run=False):
        if not dry_run:
            self.imported = data
        return {
            "replaced_learners": ["shademap"],
            "bootstrap_provenance": {},
            "dry_run": dry_run,
            "applied": not dry_run,
        }


class _Call:
    def __init__(self, data):
        self.data = data


def _canned_acc() -> BootstrapAccumulator:
    acc = BootstrapAccumulator()
    acc.days_used = 5
    acc.days_skipped = 2
    acc.shade = {"M2": {"20:4:0": [0.55, 3]}}
    acc.bias = {"clear|midday": BiasCell(theta=1.1, covariance=0.5, n=4)}
    acc.shade_samples = 9
    acc.quantile_samples = 12
    acc.last_iso_date = "2026-07-01"
    return acc


def _patch_pipeline(monkeypatch, *, weather=("wx",), actuals=None, acc=None):
    """Stub the network + recorder + heavy reconstruction seams."""
    if actuals is None:
        actuals = {"M2": {"2026-06-01T10:00:00+00:00": 100.0}}
    if acc is None:
        acc = _canned_acc()

    async def _fake_weather(hass, site, start, end):
        return list(weather), True

    async def _fake_actuals(hass, site, start, end, *, max_w_out=None):
        return dict(actuals)

    def _fake_build(site, w, ha, svf, tz, hourly_max_w):
        return acc

    monkeypatch.setattr(bs, "_fetch_weather", _fake_weather)
    monkeypatch.setattr(bs, "_read_hourly_actuals", _fake_actuals)
    monkeypatch.setattr(bs, "_build_accumulator", _fake_build)
    return acc
