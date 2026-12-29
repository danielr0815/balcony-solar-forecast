"""Service call doubles and synthetic data for shared HA handler tests."""

from __future__ import annotations

from datetime import date

from balcony_solar_forecast.const import DOMAIN
from homeassistant.core import Context


class _FakeConfig:
    def __init__(self, allowed=True):
        self._allowed = allowed

    def is_allowed_path(self, path):
        return self._allowed


class _FakeHass:
    def __init__(self, store, *, allowed=True):
        self.data = {DOMAIN: store}
        self.config = _FakeConfig(allowed)

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class _FakeCoordinator:
    def __init__(self, *, shademap=None, import_result=None):
        self._shademap = shademap
        self._import_result = import_result
        self.imported = None

    async def async_import_bootstrap(self, data):
        self.imported = data
        return self._import_result if self._import_result is not None else {}

    def get_shademap_state(self):
        return self._shademap


class _Call:
    def __init__(self, data):
        self.data = data
        self.context = Context()


def _shade_site(names, *, shade_groups=None):
    from balcony_solar_forecast.core.types import PlaneConfig, SiteConfig

    shade_groups = shade_groups or {}
    planes = tuple(
        PlaneConfig(
            name=n, azimuth_deg=115.0, tilt_deg=70.0, wp=370.0,
            shade_group=shade_groups.get(n),
        )
        for n in names
    )
    return SiteConfig(latitude=48.5, longitude=12.2, planes=planes, groups=())


class _ShadeCoordinator:
    """Fake coordinator exposing a site + a live shademap state."""

    def __init__(self, site, state):
        self._site = site
        self._state = state

    def get_shademap_state(self):
        return self._state


def _shade_state(channels):
    """{channel: {bin_key: (tau, n)}} -> ShademapState."""
    from balcony_solar_forecast.core.types import ShademapBin, ShademapState

    return ShademapState(channels={
        ch: {k: ShademapBin(tau=t, n=n) for k, (t, n) in bins.items()}
        for ch, bins in channels.items()
    })


def _uniform(tau, *, n=10, count=30):
    return {f"{i}:0:0": (tau, n) for i in range(count)}


class _ShadeProfileCoordinator:
    """Fake coordinator exposing the shade-profile diagram read surface."""

    def __init__(self, *, names, module, day, profile=None):
        self._names = list(names)
        # Stored privately so the test can prove the handler never writes them.
        self._module = module
        self._day = day
        self._profile = profile
        self.calls: list[tuple[str, date]] = []

    @property
    def shade_profile_module(self):
        return self._module

    @property
    def shade_profile_date(self):
        return self._day

    def shade_profile_plane_names(self):
        return list(self._names)

    def build_shade_profile_for(self, module, day):
        self.calls.append((module, day))
        if self._profile is not None:
            return self._profile
        return {
            "module": module,
            "date": day.isoformat(),
            "sample_count": 2,
            "sample_n": [0, 5],
            "transmittance": [1.0, 0.6],
        }


class _IssuedStore:
    """Minimal store stand-in exposing the issued ring's read accessors."""

    def __init__(self, ring):
        self._ring = dict(ring)  # {iso_date: snapshot dict}

    def get_issued(self, iso_date):
        return self._ring.get(iso_date)

    def issued_dates(self):
        # Ascending, exactly like ForecastStore.issued_dates() (sorted(...)).
        return sorted(self._ring)


class _IssuedCoordinator:
    """Fake coordinator carrying just the ``_store`` the handler reads."""

    def __init__(self, ring, *, eta=0.9):
        self._store = _IssuedStore(ring)
        self._eta = eta

    def _effective_inverter_eta(self):
        # Stand-in for the coordinator's CURRENT learned/default eta, used only as
        # the fallback for a legacy snapshot that stored no eta of its own.
        return self._eta


class _ServicesRegistry:
    """``hass.services`` stand-in: keeps the registered handlers invocable."""

    def __init__(self) -> None:
        self.handlers: dict[str, object] = {}

    def has_service(self, domain: str, service: str) -> bool:
        return service in self.handlers

    def async_register(self, domain, service, handler, *args, **kwargs) -> None:
        self.handlers[service] = handler


class _WiredHass(_FakeHass):
    def __init__(self, store, *, allowed=True) -> None:
        super().__init__(store, allowed=allowed)
        self.services = _ServicesRegistry()

    def async_run_hass_job(self, job, call):
        return job.target(call)
