"""Config and options flow for the Balcony Solar Forecast integration.

One config entry per named site (SPEC §2). Initial setup offers a guided
location/panel/inverter flow and the advanced ``site`` object editor. Both
produce the same structural data, with HA location and neutral open-sky
defaults. Every plane, horizon table and inverter group remains editable
and generic (SPEC §2, §7.8); nothing is persisted until final submission.

The submitted site draft is validated before ``SiteConfig.from_dict`` normalizes
it. Invalid object fields report the location inside the draft.

Structural setup — location, the fetch/recompute cadences and the full ``site``
object — lives in ``entry.data`` and is edited AFTER setup through the
reconfigure flow (``async_step_reconfigure``, the HA quality-scale pattern),
which writes it straight back into ``entry.data`` via
``hass.config_entries.async_update_entry`` (the entry's update listener then
fires the single reload — the flow never schedules one itself). Editing
structural data into ``entry.options`` (the legacy options behaviour)
permanently shadowed ``entry.data`` through the
``{**entry.data, **entry.options}`` merge every reader uses.

The options flow is therefore slimmed to RUNTIME TUNABLES only: the three
learner kill switches (fast learner / shademap learning / day-ahead bias —
SPEC §9 "Kill-Switches je Lernschicht im Options-Flow"; all default ON per the
2026-07-06 operator decision to build v0.3 early) and the v0.4 quantile kill
switch (SPEC §11.2), the ensemble and the opt-in nightly step limit. Modern
HA 2026 pattern: the framework supplies ``self.config_entry`` as a read-only
property — we never assign it. Turning a switch off writes ``False`` into the
entry options; the coordinator resolves every tunable via ``LearnerConfig`` from
``{**entry.data, **entry.options}`` on the next reload.

Azimuth here is the INTERNAL convention (0 = North, clockwise). The rany2 UI
uses the same 0=N numbers. This flow does no conversion from foreign azimuth
conventions (SPEC §20.1).
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import selector

from ._meter_bindings import meter_id
from ._site_validation import SiteValidationError, validate_site
from .const import (
    CONF_AC_ACTUAL_ENTITY,
    CONF_AC_ACTUAL_INVERT,
    CONF_DAY_AHEAD_BIAS_ENABLED,
    CONF_ENSEMBLE_ENABLED,
    CONF_FAST_LEARNER_ENABLED,
    CONF_FETCH_INTERVAL,
    CONF_LATITUDE,
    CONF_LIMIT_DAY_AHEAD_UPDATES,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_QUANTILES_ENABLED,
    CONF_RECOMPUTE_INTERVAL,
    CONF_SITE,
    CONF_SITE_ALBEDO,
    CONF_SITE_BEAM_GAIN,
    CONF_SLOW_LEARNER_ENABLED,
    DEFAULT_DAY_AHEAD_BIAS_ENABLED,
    DEFAULT_ENSEMBLE_ENABLED,
    DEFAULT_FAST_LEARNER_ENABLED,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_QUANTILES_ENABLED,
    DEFAULT_SLOW_LEARNER_ENABLED,
    DOMAIN,
    FETCH_INTERVAL_SECONDS,
    INVERTER_EFFICIENCY_MAX,
    INVERTER_EFFICIENCY_MIN,
    RECOMPUTE_INTERVAL_SECONDS,
    SITE_ALBEDO_MAX,
    SITE_ALBEDO_MIN,
    SITE_BEAM_GAIN_MAX,
    SITE_BEAM_GAIN_MIN,
    SITE_MAX_PLANES,
)
from .core.measurement_quality import power_source_problem
from .core.types import SiteConfig

# Re-export so consumers/tests can import the validation surface from here too.
__all__ = [
    "BalconySolarForecastConfigFlow",
    "BalconySolarForecastOptionsFlow",
    "SiteValidationError",
    "validate_site",
]

# Sensible bounds for the update-interval selectors (seconds).
_MIN_FETCH_SECONDS = 300  # 5 min — stay well under Open-Meteo's daily budget
_MAX_FETCH_SECONDS = 21600  # 6 h
_MIN_RECOMPUTE_SECONDS = 60  # 1 min
_MAX_RECOMPUTE_SECONDS = 3600  # 1 h

# The five STRUCTURAL keys that belong in ``entry.data`` (edited via the
# reconfigure flow), never in ``entry.options``. Stale copies left in options —
# e.g. by the legacy options flow that used to edit the site there — would
# silently shadow the just-reconfigured data through the ``{**data, **options}``
# merge every reader uses, so the reconfigure step strips them out of options in
# the SAME atomic ``async_update_entry`` call.
_STRUCTURAL_OPTION_KEYS = frozenset(
    {
        CONF_LATITUDE,
        CONF_LONGITUDE,
        CONF_FETCH_INTERVAL,
        CONF_RECOMPUTE_INTERVAL,
        CONF_SITE,
    }
)


# The separate selectors own these values. The object editor omits their
# copies, and omission on submit explicitly clears the corresponding value.
_SITE_FORM_FIELDS = (CONF_AC_ACTUAL_ENTITY, CONF_AC_ACTUAL_INVERT, CONF_SITE_ALBEDO, CONF_SITE_BEAM_GAIN)


def _interval_selector(minimum: int, maximum: int) -> selector.Selector:
    """A seconds number-box for an update interval."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement="s",
        )
    )


def _site_selector() -> selector.Selector:
    """Object selector for the full editable site config."""
    return selector.ObjectSelector(selector.ObjectSelectorConfig())


def _bool_selector() -> selector.Selector:
    """A plain on/off toggle for a learner / feature kill switch."""
    return selector.BooleanSelector()


def _guided_number(minimum: float, maximum: float, unit: str | None = None) -> selector.Selector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step="any", mode=selector.NumberSelectorMode.BOX,
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _guided_select(
    options: list[str] | list[selector.SelectOptionDict], *, translation_key: str | None = None,
) -> selector.SelectSelector:
    config = selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
    if translation_key:
        config["translation_key"] = translation_key
    return selector.SelectSelector(config)


def _guided_panel_schema(values: dict[str, Any], groups: list[dict[str, Any]], *, editing: bool) -> vol.Schema:
    fields = {
        vol.Required("name", default=values["name"]): str,
        vol.Required("azimuth_deg", default=values.get("azimuth_deg", 180)): _guided_number(0, 360, "°"),
        vol.Required("tilt_deg", default=values.get("tilt_deg", 30)): _guided_number(0, 90, "°"),
        vol.Required("wp", default=values.get("wp", 400)): _guided_number(.1, 100000, "Wp"),
        vol.Optional("actual_entity", description={"suggested_value": values.get("actual_entity")}):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
    }
    if groups:
        # Selector values are positions within this private draft, with "0"
        # reserved for a new group so no user-defined name can collide with it.
        # The frontend prefers a translated key when available, otherwise the
        # operator's actual group label is used.
        fields[vol.Required("group", default=values.get("group", "1"))] = _guided_select([
            selector.SelectOptionDict(value="0", label="New inverter"),
            *(selector.SelectOptionDict(value=str(i), label=g["name"]) for i, g in enumerate(groups, 1)),
        ], translation_key="guided_group")
    if not editing:
        fields[vol.Required("add_panel", default=values.get("add_panel", False))] = _bool_selector()
    return vol.Schema(fields)


def _guided_group_schema(values: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required("name", default=values["name"]): str,
        vol.Required("ac_limit_w", default=values.get("ac_limit_w", 800)): _guided_number(.1, 100000, "W"),
        vol.Required("inverter_efficiency", default=values.get("inverter_efficiency", DEFAULT_INVERTER_EFFICIENCY)):
            _guided_number(INVERTER_EFFICIENCY_MIN, INVERTER_EFFICIENCY_MAX),
        vol.Optional(CONF_AC_ACTUAL_ENTITY, description={"suggested_value": values.get(CONF_AC_ACTUAL_ENTITY)}):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
    })


def _next_guided_name(prefix: str, items: list[dict[str, Any]]) -> str:
    used = {item["name"] for item in items}
    return next(name for n in range(1, len(used) + 2) if (name := f"{prefix} {n}") not in used)


def _guided_replace_panel(
    site: dict[str, Any], index: int | None, plane: dict[str, Any] | None, group: dict[str, Any] | None,
) -> dict[str, Any]:
    """Change one panel and rebuild the affected memberships in panel order."""
    proposed = deepcopy(site)
    memberships = {name: g["name"] for g in site["groups"] for name in g["plane_names"]}
    panels = proposed["planes"]
    if index is not None:
        memberships.pop(panels.pop(index)["name"])
    if plane is not None and group is not None:
        panels.insert(len(panels) if index is None else index, plane)
        memberships[plane["name"]] = group["name"]
        if all(g["name"] != group["name"] for g in proposed["groups"]):
            proposed["groups"].append(dict(group))
    for candidate in proposed["groups"]:
        candidate["plane_names"] = [p["name"] for p in panels if memberships[p["name"]] == candidate["name"]]
    proposed["groups"] = [g for g in proposed["groups"] if g["plane_names"]]
    return proposed


def _user_schema(
    *,
    name: str,
    latitude: float,
    longitude: float,
    fetch_interval: int,
    recompute_interval: int,
    site: Any,
    ac_actual_entity: str | None = None,
    ac_actual_invert: bool = False,
    albedo: float | None = None,
    beam_gain: float | None = None,
    include_name: bool = True,
) -> vol.Schema:
    """Schema for the user / reconfigure step: STRUCTURAL setup only.

    ``include_name`` is False for the reconfigure step, where the name (and its
    unique-id) is immutable after setup. The runtime tunables (learner kill
    switches, quantile bands, ensemble bands) are NOT first-setup fields and
    live in the options flow — see ``_options_schema``.

    ``ac_actual_entity`` / ``ac_actual_invert`` are the site-level TOTAL-AC meter
    picker (AC-side Phase 4): both OPTIONAL, shown just above the site object.
    Like albedo and beam gain, they are merged into the submitted site draft.
    The use of ``suggested_value`` keeps Voluptuous from re-inserting an old
    value when an optional selector is omitted.
    """
    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME, default=name)] = selector.TextSelector(
            selector.TextSelectorConfig()
        )
    fields.update(
        {
            # step="any": HA's NumberSelector schema rejects numeric steps
            # below 1e-3 (vol.Range(min=1e-3)); coordinates need ~1e-6
            # precision, so free-form input is the only valid choice here.
            vol.Required(CONF_LATITUDE, default=latitude): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=-90, max=90, step="any", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_LONGITUDE, default=longitude
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=-180, max=180, step="any", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_FETCH_INTERVAL, default=fetch_interval
            ): _interval_selector(_MIN_FETCH_SECONDS, _MAX_FETCH_SECONDS),
            vol.Required(
                CONF_RECOMPUTE_INTERVAL, default=recompute_interval
            ): _interval_selector(_MIN_RECOMPUTE_SECONDS, _MAX_RECOMPUTE_SECONDS),
            # Optional site-level AC meter (Phase 4) — above the site object.
            vol.Optional(
                CONF_AC_ACTUAL_ENTITY,
                description={"suggested_value": ac_actual_entity or None},
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ),
            vol.Optional(
                CONF_AC_ACTUAL_INVERT,
                description={"suggested_value": ac_actual_invert},
            ): _bool_selector(),
            # Optional site ground albedo (v0.20) — same suggested_value pattern
            # as the AC meter so a cleared field stays cleared (=> shipped
            # default applies). Matters most on steep balcony tilts, where the
            # ground-reflected diffuse is a large share of the floor.
            vol.Optional(
                CONF_SITE_ALBEDO,
                description={"suggested_value": albedo},
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=SITE_ALBEDO_MIN, max=SITE_ALBEDO_MAX, step="any",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            # Optional bifacial beam gain (forensik T6) — same suggested_value
            # pattern so a cleared field stays cleared (=> identity 1.0). Lifts
            # the honestly under-modeled direct beam on clear mornings.
            vol.Optional(
                CONF_SITE_BEAM_GAIN,
                description={"suggested_value": beam_gain},
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=SITE_BEAM_GAIN_MIN, max=SITE_BEAM_GAIN_MAX, step="any",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(CONF_SITE, default=site): _site_selector(),
        }
    )
    return vol.Schema(fields)


def _options_schema(
    *,
    fast_learner_enabled: bool = DEFAULT_FAST_LEARNER_ENABLED,
    slow_learner_enabled: bool = DEFAULT_SLOW_LEARNER_ENABLED,
    day_ahead_bias_enabled: bool = DEFAULT_DAY_AHEAD_BIAS_ENABLED,
    limit_day_ahead_updates: bool = False,
    quantiles_enabled: bool = DEFAULT_QUANTILES_ENABLED,
    ensemble_enabled: bool = DEFAULT_ENSEMBLE_ENABLED,
) -> vol.Schema:
    """Schema for the options step: RUNTIME TUNABLES only.

    Structural setup lives in the reconfigure flow (see the module docstring).
    What remains here are the three per-layer learner kill switches (SPEC §9),
    the v0.4 quantile kill switch (SPEC §11.2) and the v0.16 ensemble-band kill
    switch (SPEC §11.3, default OFF).
    Every switch is a plain boolean toggle (no NumberSelector, so the HA-2026
    ``step >= 1e-3`` selector rule cannot bite here). The learner/quantile
    switches default ON. Ensemble and the nightly step limit are opt-in.
    """
    return vol.Schema(
        {
            vol.Required(
                CONF_FAST_LEARNER_ENABLED, default=fast_learner_enabled
            ): _bool_selector(),
            vol.Required(
                CONF_SLOW_LEARNER_ENABLED, default=slow_learner_enabled
            ): _bool_selector(),
            vol.Required(
                CONF_DAY_AHEAD_BIAS_ENABLED, default=day_ahead_bias_enabled
            ): _bool_selector(),
            # HA's BooleanSelector would coerce even the string "false" to True.
            vol.Required(
                CONF_LIMIT_DAY_AHEAD_UPDATES, default=limit_day_ahead_updates
            ): vol.All(bool, _bool_selector()),
            vol.Required(
                CONF_QUANTILES_ENABLED, default=quantiles_enabled
            ): _bool_selector(),
            vol.Required(
                CONF_ENSEMBLE_ENABLED, default=ensemble_enabled
            ): _bool_selector(),
        }
    )


def _site_editor_object(raw: Any) -> Any:
    if isinstance(raw, dict):
        return {key: value for key, value in raw.items() if key not in _SITE_FORM_FIELDS}
    return raw


def _structural_data(hass, user_input: dict[str, Any]) -> dict[str, Any]:
    """Validate and serialize the same draft, with the separate selectors applied."""
    raw = _site_editor_object(user_input.get(CONF_SITE))
    if isinstance(raw, dict):
        raw.update({key: user_input[key] for key in (CONF_LATITUDE, CONF_LONGITUDE, *_SITE_FORM_FIELDS)
                    if key in user_input})
    site = validate_site(raw)
    _validate_measurement_sources(hass, site)
    return {
        CONF_LATITUDE: site.latitude,
        CONF_LONGITUDE: site.longitude,
        CONF_FETCH_INTERVAL: int(user_input[CONF_FETCH_INTERVAL]),
        CONF_RECOMPUTE_INTERVAL: int(user_input[CONF_RECOMPUTE_INTERVAL]),
        CONF_SITE: site.to_dict(),
    }


def _validate_measurement_sources(hass, site: SiteConfig) -> None:
    """Check configured power roles while keeping unavailable sources usable."""
    sources = [(p.actual_entity, f"site.planes[{i}].actual_entity") for i, p in enumerate(site.planes)]
    sources.append((site.ac_actual_entity, "site.ac_actual_entity"))
    sources.extend((g.ac_actual_entity, f"site.groups[{i}].ac_actual_entity") for i, g in enumerate(site.groups))
    for entity_id, path in sources:
        _validate_measurement_source(hass, entity_id, path)


def _validate_measurement_source(hass, entity_id, path) -> None:
    states = getattr(hass, "states", None)
    if states is None or entity_id is None:
        return
    state = states.get(entity_id)
    attrs = getattr(state, "attributes", None)
    if isinstance(attrs, Mapping):
        problem = power_source_problem(dict(attrs))
        if problem is not None:
            raise SiteValidationError(problem, path)


class BalconySolarForecastConfigFlow(ConfigFlow, domain=DOMAIN):
    """Initial setup and later reconfiguration of the structural site data."""

    VERSION = 1
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> BalconySolarForecastOptionsFlow:
        return BalconySolarForecastOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None and not getattr(self, "_advanced_mode", False):
            return self.async_show_menu(step_id="user", menu_options=["guided", "advanced"],
                                        description_placeholders={"validation_path": ""})
        errors: dict[str, str] = {}
        validation_path = ""

        if user_input is not None:
            raw_name = user_input.get(CONF_NAME)
            name = raw_name.strip() if isinstance(raw_name, str) else ""
            if not name:
                errors[CONF_NAME] = "name_required"
            else:
                # One entry per name (SPEC §2: one instance per name).
                try:
                    existing = await self.async_set_unique_id(name.casefold())
                except AbortFlow as err:
                    if err.reason != "already_in_progress":
                        raise
                    errors[CONF_NAME] = "name_in_progress"
                else:
                    if existing is not None:
                        errors[CONF_NAME] = "already_configured"

            if not errors:
                try:
                    data = _structural_data(self.hass, user_input)
                except SiteValidationError as err:
                    errors[CONF_SITE] = err.code
                    validation_path = err.path
                else:
                    return self.async_create_entry(title=name, data={CONF_NAME: name, **data})

        # First render (or re-render after an error): default location from
        # hass.config, default site from const, keep just-entered values.
        defaults = _current_values(user_input, existing=getattr(self, "_setup_draft", None),
                                   hass_config=self.hass.config)
        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(
                name=defaults["name"],
                latitude=defaults["latitude"],
                longitude=defaults["longitude"],
                fetch_interval=defaults["fetch_interval"],
                recompute_interval=defaults["recompute_interval"],
                site=defaults["site"],
                ac_actual_entity=defaults["ac_actual_entity"],
                ac_actual_invert=defaults["ac_actual_invert"],
                albedo=defaults["albedo"],
                beam_gain=defaults["beam_gain"],
            ),
            errors=errors,
            description_placeholders={"validation_path": validation_path},
        )

    async def async_step_advanced(self, user_input=None) -> ConfigFlowResult:
        self._advanced_mode = True
        return await self.async_step_user(user_input)

    async def async_step_guided(self, user_input=None) -> ConfigFlowResult:
        """Location first; panels are accumulated privately until final review."""
        errors = {}
        defaults = _current_values(user_input, hass_config=self.hass.config)
        if user_input is not None:
            name = str(user_input.get(CONF_NAME, "")).strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            elif self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, name.casefold()):
                errors[CONF_NAME] = "already_configured"
            entity_id = defaults[CONF_AC_ACTUAL_ENTITY]
            try:
                _validate_measurement_source(self.hass, entity_id, "site.ac_actual_entity")
            except SiteValidationError as err:
                errors[CONF_AC_ACTUAL_ENTITY] = err.code
            if not errors:
                self._setup_draft = {**user_input, CONF_FETCH_INTERVAL: defaults["fetch_interval"],
                                     CONF_RECOMPUTE_INTERVAL: defaults["recompute_interval"]}
                self._setup_draft[CONF_SITE] = {
                    "latitude": float(user_input[CONF_LATITUDE]), "longitude": float(user_input[CONF_LONGITUDE]),
                    "planes": [], "groups": [],
                    **{key: user_input[key] for key in (CONF_AC_ACTUAL_ENTITY, CONF_AC_ACTUAL_INVERT)
                       if key in user_input},
                }
                self._guided_panel_index = None
                self._guided_group_index = None
                self._guided_new_group = None
                self._guided_panel_defaults = {}
                return await self.async_step_guided_panel()
        return self.async_show_form(step_id="guided", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_NAME, default=defaults[CONF_NAME]): str,
            vol.Required(CONF_LATITUDE, default=defaults[CONF_LATITUDE]): _guided_number(-90, 90),
            vol.Required(CONF_LONGITUDE, default=defaults[CONF_LONGITUDE]): _guided_number(-180, 180),
            vol.Optional(CONF_AC_ACTUAL_ENTITY, description={"suggested_value": defaults[CONF_AC_ACTUAL_ENTITY]}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_AC_ACTUAL_INVERT, description={"suggested_value": defaults[CONF_AC_ACTUAL_INVERT]}):
                _bool_selector(),
        }))

    async def async_step_guided_panel(self, user_input=None) -> ConfigFlowResult:
        draft = getattr(self, "_setup_draft", None)
        if draft is None:
            return await self.async_step_guided()
        site = draft[CONF_SITE]
        groups = site["groups"]
        index = getattr(self, "_guided_panel_index", None)
        defaults = {**getattr(self, "_guided_panel_defaults", {}),
                    "name": _next_guided_name("Panel", site["planes"])}
        if index is not None:
            plane = site["planes"][index]
            defaults.update(plane)
            defaults["group"] = next(str(i) for i, g in enumerate(groups, 1)
                                     if plane["name"] in g["plane_names"])
        errors = {}
        validation_path = ""
        if user_input is not None:
            defaults.update(user_input)
            defaults["actual_entity"] = user_input.get("actual_entity")
            plane = {key: user_input[key] for key in ("name", "azimuth_deg", "tilt_deg", "wp")}
            plane["name"] = plane["name"].strip()
            plane["horizon"] = []
            if user_input.get("actual_entity"):
                plane["actual_entity"] = user_input["actual_entity"]
            choice = user_input.get("group", "0" if not groups else "1")
            by_choice = {str(i): group for i, group in enumerate(groups, 1)}
            new_group = {"name": _next_guided_name("Inverter", groups), "ac_limit_w": 800}
            group = new_group if choice == "0" else by_choice.get(choice)
            if group is None:
                errors["group"] = "guided_selection_required"
            else:
                proposed = _guided_replace_panel(site, index, plane, group)
                try:
                    validated = validate_site(proposed)
                    _validate_measurement_sources(self.hass, validated)
                except SiteValidationError as err:
                    errors["name" if err.code == "bad_display_name" else "base"] = err.code
                    validation_path = err.path
                else:
                    add_panel = index is None and bool(user_input.get("add_panel"))
                    if choice == "0":
                        self._guided_new_group = (plane, add_panel)
                        self._guided_group_index = None
                        return await self.async_step_guided_group()
                    return await self._finish_guided_panel(validated, plane, group["name"], add_panel)
        return self.async_show_form(step_id="guided_panel", errors=errors,
                                    data_schema=_guided_panel_schema(defaults, groups, editing=index is not None),
                                    description_placeholders={"validation_path": validation_path})

    async def _finish_guided_panel(self, site, plane, group_name, add_panel) -> ConfigFlowResult:
        saved = site.to_dict()
        self._setup_draft[CONF_SITE] = saved
        self._guided_panel_index = None
        self._guided_new_group = None
        self._guided_panel_defaults = {k: plane[k] for k in ("azimuth_deg", "tilt_deg", "wp")}
        self._guided_panel_defaults["group"] = next(
            str(i) for i, group in enumerate(saved["groups"], 1) if group["name"] == group_name
        )
        if add_panel and len(site.planes) < SITE_MAX_PLANES:
            return await self.async_step_guided_panel()
        return await self.async_step_guided_review()

    async def async_step_guided_group(self, user_input=None) -> ConfigFlowResult:
        draft = getattr(self, "_setup_draft", None)
        if draft is None:
            return await self.async_step_guided()
        site = draft[CONF_SITE]
        pending = getattr(self, "_guided_new_group", None)
        index = getattr(self, "_guided_group_index", None)
        if pending is None and index is None:
            return await self.async_step_guided_review()
        original = None if index is None else site["groups"][index]
        defaults = original or {"name": _next_guided_name("Inverter", site["groups"])}
        errors = {}
        validation_path = ""
        if user_input is not None:
            defaults = {**defaults, **user_input}
            group = {k: user_input[k] for k in ("name", "ac_limit_w", "inverter_efficiency")}
            group[CONF_AC_ACTUAL_ENTITY] = user_input.get(CONF_AC_ACTUAL_ENTITY)
            group["name"] = group["name"].strip()
            if not group["name"]:
                errors["name"] = "name_required"
            elif any(g is not original and g["name"] == group["name"] for g in site["groups"]):
                errors["name"] = "guided_group_conflict"
            else:
                if pending is None:
                    proposed = deepcopy(site)
                    proposed["groups"][index].update(group)
                else:
                    plane, add_panel = pending
                    proposed = _guided_replace_panel(site, self._guided_panel_index, plane, group)
                try:
                    validated = validate_site(proposed)
                    _validate_measurement_sources(self.hass, validated)
                except SiteValidationError as err:
                    errors["base"] = err.code
                    validation_path = err.path
                else:
                    if pending is not None:
                        return await self._finish_guided_panel(validated, plane, group["name"], add_panel)
                    draft[CONF_SITE] = validated.to_dict()
                    self._guided_group_index = None
                    return await self.async_step_guided_review()
        return self.async_show_form(step_id="guided_group", errors=errors,
                                    data_schema=_guided_group_schema(defaults),
                                    description_placeholders={"validation_path": validation_path})

    async def async_step_guided_review(self, user_input=None) -> ConfigFlowResult:
        draft = getattr(self, "_setup_draft", None)
        if draft is None:
            return await self.async_step_guided()
        site = draft[CONF_SITE]
        panels = site["planes"]
        groups = site["groups"]
        if not panels:
            return await self.async_step_guided_panel()
        actions = ["create", "edit_panel", "remove_panel", "edit_group", "advanced"]
        if len(panels) < SITE_MAX_PLANES:
            actions.insert(1, "add_panel")
        errors = {}
        if user_input is not None:
            action = user_input.get("action")
            if action == "create":
                return await self.async_step_user(draft)
            if action == "advanced":
                return await self.async_step_advanced()
            if action == "add_panel" and action in actions:
                return await self.async_step_guided_panel()
            if action in ("edit_panel", "remove_panel", "edit_group"):
                self._guided_action = action
                return await self.async_step_guided_choose()
            errors["action"] = "guided_selection_required"
        summary = "\n".join(
            f"- {p['name']}: {p['wp']:g} Wp · {p['azimuth_deg']:g}° / {p['tilt_deg']:g}°"
            + (f" · {p['actual_entity']}" if p.get("actual_entity") else "")
            for p in panels
        )
        group_summary = "\n".join(
            f"- {g['name']}: {', '.join(g['plane_names'])} · {g['ac_limit_w']:g} W"
            f" · {g.get('inverter_efficiency', DEFAULT_INVERTER_EFFICIENCY):.1%}"
            + (f" · {g[CONF_AC_ACTUAL_ENTITY]}" if g.get(CONF_AC_ACTUAL_ENTITY) else "")
            for g in groups
        )
        return self.async_show_form(step_id="guided_review", errors=errors, data_schema=vol.Schema({
            vol.Required("action", default="create"): _guided_select(actions, translation_key="guided_action"),
        }), description_placeholders={"panels": summary, "groups": group_summary,
                                      "ac_source": site.get(CONF_AC_ACTUAL_ENTITY) or "—"})

    async def async_step_guided_choose(self, user_input=None) -> ConfigFlowResult:
        if not (draft := getattr(self, "_setup_draft", None)):
            return await self.async_step_guided()
        action = getattr(self, "_guided_action", None)
        site = draft[CONF_SITE]
        editing_group = action == "edit_group"
        items = site["groups"] if editing_group else site["planes"]
        choices = [item["name"] for item in items]
        errors = {}
        if user_input is not None:
            name = user_input.get("name")
            if name in choices:
                index = choices.index(name)
                if editing_group:
                    self._guided_group_index = index
                    return await self.async_step_guided_group()
                if action == "edit_panel":
                    self._guided_panel_index = index
                    return await self.async_step_guided_panel()
                if action == "remove_panel":
                    draft[CONF_SITE] = _guided_replace_panel(site, index, None, None)
                    self._guided_panel_defaults.pop("group", None)
                    return await self.async_step_guided_review()
            errors["name"] = "guided_selection_required"
        return self.async_show_form(step_id="guided_choose", errors=errors, data_schema=vol.Schema({
            vol.Required("name"): _guided_select(choices),
        }))

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the structural setup of an existing entry into ``entry.data``.

        HA quality-scale pattern: structural data (location, cadences, the full
        site object) belongs in ``entry.data``, not ``entry.options`` — editing
        it into options permanently shadows ``entry.data`` through the
        ``{**data, **options}`` merge. Uses the SAME site validation and the SAME
        draft as the user step (shared ``_structural_data``). The name and
        learner switches are outside the structural form.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        validation_path = ""

        if user_input is not None:
            try:
                data = _structural_data(self.hass, user_input)
            except SiteValidationError as err:
                errors[CONF_SITE] = err.code
                validation_path = err.path
            else:
                proposed = {**entry.data, **data}
                previous = {**entry.data, **entry.options}
                from .core.config_changes import site_changes

                old_site = dict(previous[CONF_SITE])
                for key in (CONF_LATITUDE, CONF_LONGITUDE):
                    if key in previous:
                        old_site[key] = previous[key]
                before = SiteConfig.from_dict(old_site)
                after = SiteConfig.from_dict(proposed[CONF_SITE])
                # Keep the byte-identical spelling used by the existing AC
                # evidence digest when the meter and polarity are unchanged.
                # Operational lookups always canonicalize this entity ID.
                if (before.ac_actual_entity and meter_id(before.ac_actual_entity) == after.ac_actual_entity
                        and before.ac_actual_invert == after.ac_actual_invert):
                    proposed[CONF_SITE][CONF_AC_ACTUAL_ENTITY] = before.ac_actual_entity
                    after = SiteConfig.from_dict(proposed[CONF_SITE])
                changes = site_changes(before, after)
                self._pending_reconfigure = (proposed, dict(entry.data), dict(entry.options), changes)
                return await self.async_step_confirm_changes()

        merged = {**entry.data, **entry.options}
        defaults = _current_values(user_input, existing=merged)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_user_schema(
                name=defaults["name"],
                latitude=defaults["latitude"],
                longitude=defaults["longitude"],
                fetch_interval=defaults["fetch_interval"],
                recompute_interval=defaults["recompute_interval"],
                site=defaults["site"],
                ac_actual_entity=defaults["ac_actual_entity"],
                ac_actual_invert=defaults["ac_actual_invert"],
                albedo=defaults["albedo"],
                beam_gain=defaults["beam_gain"],
                include_name=False,
            ),
            errors=errors,
            description_placeholders={"validation_path": validation_path},
        )

    async def async_step_confirm_changes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Review concrete site/learning consequences before the atomic update."""
        pending = getattr(self, "_pending_reconfigure", None)
        if pending is None:
            return await self.async_step_reconfigure()
        proposed, old_data, old_options, changes = pending
        entry = self._get_reconfigure_entry()
        if entry.data != old_data or entry.options != old_options:
            self._pending_reconfigure = None
            return await self.async_step_reconfigure()
        if user_input is not None:
            stripped_options = {key: value for key, value in entry.options.items()
                                if key not in _STRUCTURAL_OPTION_KEYS}
            # The update listener owns reload. Scheduling another reload here
            # duplicates setup and is deprecated in HA's reconfigure helper.
            self.hass.config_entries.async_update_entry(entry, data=proposed, options=stripped_options)
            self._pending_reconfigure = None
            return self.async_abort(reason="reconfigure_successful")
        language = getattr(getattr(self.hass, "config", None), "language", "en")
        german = language.startswith("de")
        if changes["model_changed"]:
            effect = ("Die Tageskorrektur lernt beschleunigt neu. Quantil-Evidenz und Drift-Verlustfolgen beginnen neu."
                      if german else "The day correction reopens learning. Quantile evidence and drift loss streaks restart.")
        else:
            effect = "Der Lernzustand bleibt erhalten." if german else "Learning state is retained."
        # Use the same empty-plane fallback as SiteConfig.from_dict: legacy
        # structural options can contain an incomplete site awaiting repair.
        before = {p["name"]: p for p in {**old_data, **old_options}[CONF_SITE].get("planes", [])}
        after = {p["name"]: p for p in proposed[CONF_SITE]["planes"]}
        module_descriptions = []
        for module, changed_fields in changes["modules"].items():
            if changed_fields == ["display_name"]:
                old_label = before[module].get("display_name") or module
                new_label = after[module].get("display_name") or module
                module_descriptions.append(f"{old_label} → {new_label}")
            else:
                module_descriptions.append(module)
        modules = ", ".join(module_descriptions) or ("keine" if german else "none")
        field_names = set(changes["site_fields"]) | {key for keys in changes["modules"].values() for key in keys}
        # Entry cadences affect scheduling only, outside the physical site diff.
        previous = {**old_data, **old_options}
        for key, default, label in (
            (CONF_FETCH_INTERVAL, FETCH_INTERVAL_SECONDS, "Wetterabruf" if german else "Weather fetch"),
            (CONF_RECOMPUTE_INTERVAL, RECOMPUTE_INTERVAL_SECONDS, "Neuberechnung" if german else "Recompute"),
        ):
            old = previous.get(key, default)
            if old != proposed[key]:
                field_names.add(f"{label} {old} s → {proposed[key]} s")
        fields = ", ".join(sorted(field_names)) or ("keine" if german else "none")
        return self.async_show_form(
            step_id="confirm_changes", data_schema=vol.Schema({}),
            description_placeholders={"modules": modules, "fields": fields, "learning_effect": effect},
        )


class BalconySolarForecastOptionsFlow(OptionsFlow):
    """Edit the RUNTIME TUNABLES of a live install (SPEC §9/§11/§15).

    Structural setup (location, cadences, the site object) is edited through the
    reconfigure flow into ``entry.data``, NOT here — see the module docstring.
    Modern HA 2026 pattern: ``self.config_entry`` is provided by the framework
    as a read-only property — we do NOT assign it in ``__init__`` (the setter
    was removed).
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            # Spread the EXISTING options FIRST: an old entry that edited its
            # site via the legacy options flow still carries structural keys in
            # options, and dropping them here would silently revert the live
            # site to the stale ``entry.data`` version. They are cleaned up by
            # the next reconfigure, not by an options save. Only the runtime
            # tunables below are (re)written on top.
            #
            # The learner kill switches (SPEC §9) round-trip as plain booleans;
            # a missing key falls back to the shipped ON default so an older
            # entry that predates a switch keeps that layer active.
            data = {
                **self.config_entry.options,
                CONF_FAST_LEARNER_ENABLED: bool(
                    user_input.get(
                        CONF_FAST_LEARNER_ENABLED, DEFAULT_FAST_LEARNER_ENABLED
                    )
                ),
                CONF_SLOW_LEARNER_ENABLED: bool(
                    user_input.get(
                        CONF_SLOW_LEARNER_ENABLED, DEFAULT_SLOW_LEARNER_ENABLED
                    )
                ),
                CONF_DAY_AHEAD_BIAS_ENABLED: bool(
                    user_input.get(
                        CONF_DAY_AHEAD_BIAS_ENABLED,
                        DEFAULT_DAY_AHEAD_BIAS_ENABLED,
                    )
                ),
                CONF_LIMIT_DAY_AHEAD_UPDATES: user_input.get(
                    CONF_LIMIT_DAY_AHEAD_UPDATES,
                    self.config_entry.options.get(CONF_LIMIT_DAY_AHEAD_UPDATES),
                ) is True,
                # v0.4 quantile kill switch (SPEC §11.2, default ON).
                CONF_QUANTILES_ENABLED: bool(
                    user_input.get(
                        CONF_QUANTILES_ENABLED, DEFAULT_QUANTILES_ENABLED
                    )
                ),
                # v0.16 ensemble-band kill switch (SPEC §11.3, default OFF/opt-in).
                CONF_ENSEMBLE_ENABLED: bool(
                    user_input.get(
                        CONF_ENSEMBLE_ENABLED, DEFAULT_ENSEMBLE_ENABLED
                    )
                ),
            }
            # Legacy cleanup: entries configured before the external-comparison
            # machinery was removed may still carry a "comparison_sensors" list
            # in options (spread in above). The key has no reader anymore, so
            # drop it on this save instead of letting the dead list ride along
            # in the entry forever.
            data.pop("comparison_sensors", None)
            return self.async_create_entry(title="", data=data)

        merged = {**self.config_entry.data, **self.config_entry.options}
        defaults = _current_values(user_input, existing=merged)
        # Only runtime tunables here; the name and structural fields belong to
        # the reconfigure flow.
        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(
                fast_learner_enabled=defaults["fast_learner_enabled"],
                slow_learner_enabled=defaults["slow_learner_enabled"],
                day_ahead_bias_enabled=defaults["day_ahead_bias_enabled"],
                limit_day_ahead_updates=defaults["limit_day_ahead_updates"],
                quantiles_enabled=defaults["quantiles_enabled"],
                ensemble_enabled=defaults["ensemble_enabled"],
            ),
        )


def _current_values(
    user_input: dict[str, Any] | None,
    *,
    existing: dict[str, Any] | None = None,
    hass_config: Any = None,
) -> dict[str, Any]:
    """Resolve the schema pre-fill values.

    Precedence: just-submitted ``user_input`` (so an error re-render keeps
    the operator's edits) > ``existing`` entry data/options > hass.config /
    neutral defaults. The new-site template is freshly allocated on each call. Returns both the
    structural values (user/reconfigure steps) and the runtime tunables (options
    step); each caller reads only the subset its schema renders.
    """
    src = user_input if user_input is not None else existing or {}

    if existing is not None:
        default_lat = existing.get(CONF_LATITUDE, 0.0)
        default_lon = existing.get(CONF_LONGITUDE, 0.0)
    elif hass_config is not None:
        default_lat = hass_config.latitude
        default_lon = hass_config.longitude
    else:  # pragma: no cover - defensive
        default_lat = 0.0
        default_lon = 0.0

    default_site = (
        existing.get(CONF_SITE)
        if existing is not None and existing.get(CONF_SITE)
        else {
            "latitude": default_lat, "longitude": default_lon,
            "planes": [{"name": "Panel 1", "azimuth_deg": 180.0,
                        "tilt_deg": 30.0, "wp": 400.0}],
            "groups": [{"name": "Inverter 1", "plane_names": ["Panel 1"], "ac_limit_w": 800.0}],
        }
    )

    # On a submitted form, missing optional selectors represent deliberate
    # clears. Only the initial view takes suggestions from the persisted site.
    saved_site = default_site if user_input is None and isinstance(default_site, dict) else {}

    def _bool_default(key: str, fallback: bool) -> bool:
        # Precedence mirrors the other fields: just-submitted edit > existing
        # option > shipped default. ``existing`` already merges data+options.
        if key in src:
            return bool(src[key])
        if existing is not None and key in existing:
            return bool(existing[key])
        return fallback

    return {
        "name": src.get(CONF_NAME, existing.get(CONF_NAME, "") if existing else ""),
        "latitude": src.get(CONF_LATITUDE, default_lat),
        "longitude": src.get(CONF_LONGITUDE, default_lon),
        "fetch_interval": src.get(
            CONF_FETCH_INTERVAL,
            existing.get(CONF_FETCH_INTERVAL, FETCH_INTERVAL_SECONDS)
            if existing
            else FETCH_INTERVAL_SECONDS,
        ),
        "recompute_interval": src.get(
            CONF_RECOMPUTE_INTERVAL,
            existing.get(CONF_RECOMPUTE_INTERVAL, RECOMPUTE_INTERVAL_SECONDS)
            if existing
            else RECOMPUTE_INTERVAL_SECONDS,
        ),
        "site": _site_editor_object(src.get(CONF_SITE, default_site)),
        "ac_actual_entity": src.get(CONF_AC_ACTUAL_ENTITY, saved_site.get(CONF_AC_ACTUAL_ENTITY)),
        "ac_actual_invert": src.get(CONF_AC_ACTUAL_INVERT, saved_site.get(CONF_AC_ACTUAL_INVERT, False)),
        "albedo": src.get(CONF_SITE_ALBEDO, saved_site.get(CONF_SITE_ALBEDO)),
        "beam_gain": src.get(CONF_SITE_BEAM_GAIN, saved_site.get(CONF_SITE_BEAM_GAIN)),
        "fast_learner_enabled": _bool_default(
            CONF_FAST_LEARNER_ENABLED, DEFAULT_FAST_LEARNER_ENABLED
        ),
        "slow_learner_enabled": _bool_default(
            CONF_SLOW_LEARNER_ENABLED, DEFAULT_SLOW_LEARNER_ENABLED
        ),
        "day_ahead_bias_enabled": _bool_default(
            CONF_DAY_AHEAD_BIAS_ENABLED, DEFAULT_DAY_AHEAD_BIAS_ENABLED
        ),
        "limit_day_ahead_updates": src.get(
            CONF_LIMIT_DAY_AHEAD_UPDATES, existing.get(CONF_LIMIT_DAY_AHEAD_UPDATES) if existing else False,
        ) is True,
        "quantiles_enabled": _bool_default(
            CONF_QUANTILES_ENABLED, DEFAULT_QUANTILES_ENABLED
        ),
        "ensemble_enabled": _bool_default(
            CONF_ENSEMBLE_ENABLED, DEFAULT_ENSEMBLE_ENABLED
        ),
    }
