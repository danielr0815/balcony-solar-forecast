"""Resolve a working-tree diff to stable contract identities without importing HA."""
from __future__ import annotations

import ast
import csv
import difflib
import io
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "custom_components/balcony_solar_forecast/"
CONTRACTS = ("tests/test_spec_integrity.py", "tests/test_traceability.py", "tests/test_trace_ids.py")
GEOMETRY = "tests/test_geometry_campaign.py"
# Keep the emergency smoke independent of the register it must survive losing.
SMOKE = (
    "tests/core/test_solpos.py::test_winter_solstice_noon_elevation",
    "tests/core/test_golden.py::test_pvlib_components_cannot_compensate_each_other",
    "tests/core/test_electrical.py::test_clamp_two_430w_modules_cannot_exceed_800",
    "tests/core/test_engine_learning.py::TestIdentityInvariant::test_no_hooks_corrected_equals_raw_bit_exact",
    "tests/core/test_engine_clamp.py::TestFactorAtOrBelowOne::test_down_factor_is_bit_exact_clamped_times_factor",
    "tests/core/test_scoreboard.py::test_score_day_unscorable_when_measured_or_engine_garbage",
)
# These are cross-feature edges, not copies of the symbol/test register. Groups
# are deliberately small: indirect links never recursively activate other groups.
FEATURES = {
    "intraday": "REQ-LRN-0027 REQ-LRN-0028 REQ-LRN-0029 REQ-LRN-0031 REQ-LRN-0032 REQ-LRN-0119",
    "dark-ac": "REQ-EVA-0056 REQ-FCT-0006",
    "solar": "REQ-PHY-0002 REQ-PHY-0003 REQ-PHY-0007 REQ-PHY-0020",
    "shade": "REQ-GEO-0003 REQ-GEO-0005 REQ-GEO-0009 REQ-GEO-0010 REQ-LRN-0009 REQ-LRN-0017",
    "inverter": "REQ-ELE-0005 REQ-ELE-0006 REQ-ELE-0024",
    "comparison": "REQ-EVA-0019 REQ-EVA-0021 REQ-EVA-0022 REQ-EVA-0023",
    "cards": "REQ-UI-0021 REQ-UX-0009 REQ-UI-0030",
    "forecast": "REQ-QUA-0042",
}
# Recorder and presentation edges are not derivable from a direct symbol link.
LIFECYCLE = {
    "intraday": ("test_power_statistics", "test_recorder_learning"),
    "dark-ac": ("test_power_statistics", "test_measurement_history"),
    "comparison": ("test_recorder_learning",),
    "cards": ("test_measurement_history",),
}
SOLAR_VECTORS = (
    "tests/core/test_golden.py::test_solar_position_matches_pvlib[2025-03-20T05:00:00+00:00]",
    "tests/core/test_golden.py::test_haydavies_poa_matches_pvlib[2025-12-21T08:00:00+00:00_az205_t80_low_sun]",
)
# Large independent references stay in full and impact runs, even if a small
# witness exists. An explicit edit to a slow test is always reported.
EXPENSIVE = {
    "tests/test_learning_inputs_equivalence.py", "tests/core/test_review_svf_performance.py",
    "tests/core/test_horizon_diffuse_tau.py", "tests/test_physical_learning_replay.py",
    "tests/test_replay_issue_metrics.py", "tests/core/test_golden.py",
}
FRONTEND = "tests/test_frontend_harness.py"
CARD_TEST = FRONTEND + "::test_cards_scope_and_controls[selection]"
HARNESSES = {
    "card_dom": "test_card_dom_dispatch_and_focus",
    "cards_scope_and_controls": "test_cards_scope_and_controls",
    "cards_local_day": "test_cards_local_day_and_profile",
    "cards_regression_harness": "test_cards_runtime_dom_regressions",
    "cards_rollover": "test_cards_rollover_and_health_roles",
    "cards_production_coverage": "test_cards_production_window_and_calculation_time",
    "cards_daily_revisions": "test_cards_daily_revisions",
    "nov19_dashboard_harness": "test_nov19_dashboard_harness",
    "nov19_history_authorization": "test_history_authorization_harness",
    "power_card_harness": "test_power_card_runtime_harness",
    "review_quality_harness": "test_review_card_quality_contracts",
    "review_history_midnight": "tests/test_review_ha_persistence.py::test_power_history_selection_across_site_midnight",
    "nov19_week_archive_probe": "tests/test_nov19_archive_publication.py::test_weekly_card_uses_archive_coverage_not_hour_sum",
}


def harness_node(test):
    path, _, scenario = test.partition("::")
    name = Path(path).stem
    wrapper = HARNESSES[name]
    if "::" in wrapper:
        return wrapper
    if name == "cards_scope_and_controls" and scenario:
        wrapper += f"[{scenario}]"
    return FRONTEND + "::" + wrapper


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout


def changes(root: Path, base: str | None) -> tuple[str, set[str]]:
    revision = "HEAD"
    if base:
        ref = _git(root, "rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()
        revision = _git(root, "merge-base", "HEAD", ref).decode().strip()
    flags = ("--name-only", "-z", "--no-renames")
    tracked = _git(root, "diff", "--cached", *flags, revision, "--") + _git(root, "diff", *flags, "--")
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return revision, set((tracked + new).decode().split("\0")) - {""}


def _definitions(source: str) -> dict[int, str]:
    """Inner helpers belong to the enclosing function, decorators to their target."""
    names = {}

    def walk(body, prefix=""):
        for node in body:
            if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            name = prefix + node.name
            names.update(dict.fromkeys(range(start, node.end_lineno + 1), name))
            if isinstance(node, ast.ClassDef):
                walk(node.body, name + ".")
    walk(ast.parse(source).body)
    return names


def changed_names(before: str, after: str) -> set[str]:
    """Inspect both halves of each diff hunk, including removed definitions."""
    old, new = before.splitlines(), after.splitlines()
    left, right = _definitions(before), _definitions(after)
    names = set()
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != "equal":
            for lines, index, start, end in ((old, left, a, b), (new, right, c, d)):
                names.update(index.get(i + 1, "") for i in range(start, end) if lines[i].strip())
    return names or {""}


def source_pair(root: Path, revision: str, path: str) -> tuple[str, ...]:
    """Include the staged version if it differs from both other versions."""
    file = root / path
    if not file.resolve().is_relative_to(root.resolve()) or file.is_symlink():
        raise ValueError(f"Unzulässiger Pfad {path}")
    before = ""
    if _git(root, "ls-tree", "-z", revision, "--", ":(literal)" + path):
        before = _git(root, "show", f"{revision}:{path}").decode()
    staged = ""
    if _git(root, "ls-files", "--stage", "-z", "--", ":(literal)" + path):
        staged = _git(root, "show", f":{path}").decode()
    after = file.read_text(encoding="utf-8") if file.is_file() else ""
    if staged not in (before, after):
        return before, staged, after
    return before, after


def changed_sources(plan, root, revision, path):
    versions = source_pair(root, revision, path)
    if len(versions) > 2:
        plan.limited.append(f"Abweichender Index für {path}. Nur der Arbeitsbaum wird ausgeführt.")
    names = set()
    for before, after in pairwise(versions):
        names.update(changed_names(before, after))
    return names, versions[-1]


def _rows(file, header):
    with file.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, []) != header.split():
            raise ValueError(f"Spalten in {file.name}")
        yield from reader


def node_id(test: str) -> str:
    file, sep, name = test.partition("::")
    return file + sep + name.replace(".", "::")


class Index:
    """Small read-only projection of the two authoritative CSVs for the hot path."""

    def __init__(self, root: Path):
        folder = root / "docs/traceability"
        self.symbols = {}
        self.files = defaultdict(set)
        self.rules = defaultdict(set)
        self.nodes = {}
        self.mutations = set()
        self.ids = {}
        for symbol, refs in _rows(folder / "symbols.csv", "symbol requirements"):
            if not refs or symbol in self.symbols:
                raise ValueError(f"Symbolbindung {symbol}")
            keys = set(refs.split())
            self.symbols[symbol] = keys
            self.files[symbol.partition("::")[0]].update(keys)
        targets = []
        for key, test, refs, related, _ in _rows(folder / "bindings.csv", "id test requirements related anchors"):
            if not refs or not re.fullmatch(r"TEST-\d{5}", key) or key in self.nodes or test in self.ids:
                raise ValueError(f"Testbindung {key}")
            self.ids[test] = key
            self.nodes[key] = test
            for req in refs.split():
                self.rules[req].add(test)
            if test.startswith("scripts/mutation_smoke.py::"):
                targets.append(related)
        self.mutations.update(self.nodes[target] for target in targets)
        if not self.symbols or not self.nodes:
            raise ValueError("Leeres Register")


@dataclass
class Plan:
    paths: set[str] = field(default_factory=set)
    rules: set[str] = field(default_factory=set)
    reasons: list[str] = field(default_factory=list)
    limited: list[str] = field(default_factory=list)
    portable: set[str] = field(default_factory=set)
    lifecycle: set[str] = field(default_factory=set)
    deferred: set[str] = field(default_factory=set)
    manual: bool = False

    def symbol(self, index: Index, path: str, name: str):
        ref = path + "::" + name
        keys = index.symbols.get(ref)
        if not keys and "." in name:
            keys = index.symbols.get(path + "::" + name.split(".")[0])
        if not keys:
            keys = index.symbols.get(path)
        if keys:
            self.rules.update(keys)
            self.reasons.append(f"{ref} → {' '.join(sorted(keys))}")
        else:
            self.limited.append(ref if name else path)

    def fallback(self, reason):
        self.limited.append(reason)
        self.portable.update(SMOKE)


def _path(plan, index, root, revision, path, impact):
    if path == GEOMETRY or path.startswith("scripts/validation/geometry_"):
        plan.reasons.append("Lokale Geometrie separat mit make test-geometry prüfen")
        if impact and (root / GEOMETRY).is_file():
            plan.portable.add(GEOMETRY)
    elif path.startswith("docs/analysis/") and not impact:
        plan.reasons.append("Analyseunterlagen im Vertragslauf prüfen")
    elif path.startswith(("docs/", "scripts/check_trace", "scripts/trace_ids")) or path.endswith(".md"):
        plan.portable.update(CONTRACTS)
        if path.startswith("docs/adr/ADR-"):
            for source in source_pair(root, revision, path):
                for match in re.findall(r"^\*\*Anforderungen\*\* (.+)$", source, re.M):
                    plan.rules.update(match.split())
    elif path.startswith((COMPONENT + "frontend/", "tests/harness/")):
        if path.startswith("tests/harness/"):
            _test(plan, index, path, impact, edited=True)
        else:
            plan.rules.update(FEATURES["cards"].split())
            if "power" in path or "shade" not in path:
                plan.portable.add(CARD_TEST.replace("[selection]", "[power]"))
            if "shade" in path:
                plan.portable.add(CARD_TEST.replace("[selection]", "[comparison]"))
        if impact:
            plan.lifecycle.add("tests/integration/test_measurement_history.py")
    elif path.startswith("tests/") and path.endswith(".py"):
        names, new = changed_sources(plan, root, revision, path)
        if not new or not Path(path).name.startswith("test_"):
            plan.limited.append(path)
        elif impact or "" in names or any(not n.split(".")[-1].startswith("test_") for n in names):
            _test(plan, index, path, impact, edited=True)
        else:
            present = set(_definitions(new).values())
            for name in names:
                if name in present:
                    _test(plan, index, path + "::" + name, impact, edited=True)
                else:
                    plan.limited.append(f"Entfernter Test {path}::{name}")
    elif path.endswith(".py") and path.startswith((COMPONENT, "scripts/")):
        names, _ = changed_sources(plan, root, revision, path)
        for name in sorted(names):
            plan.symbol(index, path, name)
        if path in (COMPONENT + "core/types.py", COMPONENT + "const.py"):
            plan.limited.append(path)
        if impact:
            plan.rules.update(index.files.get(path, ()))
    elif path in index.files:
        plan.rules.update(index.files[path])
    else:
        plan.limited.append(path)


def _test(plan, index, test, impact, *, edited=False):
    path = test.partition("::")[0]
    if not path.startswith("tests/") or not path.endswith(".py"):
        if path.startswith("tests/harness/"):
            try:
                wrapper = harness_node(test)
            except KeyError:
                plan.limited.append(f"Unbekannter Karten-Harness {path}")
            else:
                plan.portable.add(FRONTEND if impact and wrapper.startswith(FRONTEND) else wrapper)
                return
        plan.deferred.add(test)
        return
    if path.startswith("tests/integration/"):
        (plan.lifecycle if impact else plan.deferred).add(node_id(test))
    elif not impact and test not in index.mutations and (
        path in EXPENSIVE or (not edited and path == "tests/test_frontend_harness.py")
    ):
        plan.deferred.add(test)
    else:
        plan.portable.add(node_id(test))


def select(root=ROOT, *, base=None, req=None, feature=None, impact=False) -> Plan:
    plan = Plan(manual=bool(req or feature))
    try:
        index = Index(root)
        revision, plan.paths = changes(root, base)
        if plan.manual:
            if feature:
                plan.rules.update(FEATURES[feature].split())
            if req:
                plan.rules.update(req.split())
            plan.reasons.append("Manuelle Auswahl. Diff nicht automatisch einbezogen")
        else:
            active = {p for p in plan.paths if not p.startswith(("docs/analysis/", "scripts/validation/geometry_"))
                      and p != GEOMETRY}
            if "docs/traceability/symbols.csv" in active:
                # A moved symbol may already have disappeared from the new register.
                for source in source_pair(root, revision, "docs/traceability/symbols.csv")[:-1]:
                    for row in csv.DictReader(io.StringIO(source), strict=True):
                        symbol = row["symbol"]
                        keys = row["requirements"].split()
                        index.symbols.setdefault(symbol, set()).update(keys)
                        index.files[symbol.partition("::")[0]].update(keys)
            if len(active) > 12 and not impact:
                plan.fallback("Mehr als zwölf geänderte Dateien")
                return plan
            for path in sorted(plan.paths):
                try:
                    _path(plan, index, root, revision, path, impact)
                except (ValueError, SyntaxError, OSError, subprocess.CalledProcessError):
                    plan.limited.append(path)

        if plan.rules & set(FEATURES["cards"].split()):
            if impact:
                plan.lifecycle.add("tests/integration/test_measurement_history.py")
            plan.portable.add("tests/test_frontend_harness.py" if impact else CARD_TEST)
        for key in sorted(plan.rules):
            candidates = index.rules.get(key, set())
            if not candidates:
                plan.limited.append(f"Kein Test für {key}")
            # Cheap independent witnesses suffice for editing; HA wiring
            # stays visible in L2. Always retain mutation-killing assertions.
            pure = any(t.startswith("tests/core/") and t.partition("::")[0] not in EXPENSIVE
                       for t in candidates)
            for test in sorted(candidates):
                # Explicit feature shortcuts have small independent witnesses.
                # A source diff or REQ selection still selects every linked
                # mutation target, including the complete coordinator regression.
                if (not impact and not req and feature in ("intraday", "comparison")
                        and not test.startswith("tests/core/")):
                    plan.deferred.add(test)
                elif test.startswith("tests/harness/") and req and key in req.split():
                    _test(plan, index, test, impact)
                elif (not impact and test not in index.mutations
                        and (pure or key in FEATURES["cards"].split())
                        and not test.startswith("tests/core/")):
                    plan.deferred.add(test)
                else:
                    _test(plan, index, test, impact)
        if impact:
            for area, modules in LIFECYCLE.items():
                if plan.rules.intersection(FEATURES[area].split()):
                    plan.lifecycle.update(f"tests/integration/{module}.py" for module in modules)
            if plan.portable or plan.lifecycle:
                plan.portable.update(CONTRACTS)
        elif plan.rules & set(FEATURES["solar"].split()):
            plan.portable.update((SMOKE[0], SMOKE[1], *SOLAR_VECTORS))
        if not impact and plan.limited and not plan.manual:
            plan.deferred.update(plan.portable)
            plan.portable.clear()
        if plan.limited or not (plan.portable or plan.lifecycle):
            plan.fallback("Umfang unklar oder keine ausführbare Auswahl")
    except (OSError, ValueError, KeyError, csv.Error, subprocess.CalledProcessError) as err:
        plan.fallback(f"Register oder Git-Basis nicht lesbar ({type(err).__name__})")
    for group in (plan.portable, plan.lifecycle):
        group.difference_update([node for node in group if ("::" in node and node.partition("::")[0] in group)
                                 or ("[" in node and node.partition("[")[0] in group)])
    return plan
