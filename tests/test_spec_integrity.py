"""Machine-guarded integrity of the SPEC contract (SPEC §1, §21).

``docs/SPEC.md`` is the project's contract, and the code cites it by section
number in hundreds of places. Those citations are load-bearing: they are how a
reader gets from a line of physics to the paragraph that justifies it. Keeping
them true has so far relied on discipline alone — this module turns that
discipline into a test.

Since the 2026-07-25 rewrite the SPEC is a **current-state** specification: it
describes only the behaviour of the version named in its header stamp.
Provenance lives in ``docs/HISTORIE.md``. Two of the guards below exist to keep
it that way — (h) pins the stamp to the shipped version, (i) keeps historical
prose out.

Contract guards, all pure (no Home Assistant, no fixtures — plain file reads):

  (a) **Citation integrity.** Every ``SPEC §x[.y]`` cited anywhere under
      ``custom_components/``, ``tests/``, ``scripts/``, ``dashboards/`` or
      ``docs/`` must resolve to a real heading in ``docs/SPEC.md``. This is the
      guard that makes SPEC §1.3's "section numbers are append-only" rule
      enforceable rather than merely stated. ``docs/orders/`` is excluded: a
      finished order is a historical record and keeps the numbering it was
      written against (``docs/HISTORIE.md`` §H13 translates it).
  (b) **Service coverage.** Every service defined in ``services.yaml`` is
      mentioned in the SPEC — a new action cannot ship undocumented.
      The admin list in SPEC §19 must match the service registrations.
  (c) **Config-surface coverage.** Every public field of the ``site`` config
      object (the ``CONF_*`` block in ``const.py``) is mentioned in the SPEC —
      a new operator-visible field cannot ship undocumented.
  (d) **Signpost completeness.** Every top-level section of the SPEC is routed
      to by the §1.2 signpost table, so a new section cannot grow past the map
      that is supposed to lead readers to it. The old variant also accepted a
      "historisch, nicht normativ" listing; that escape hatch is gone with the
      historical sections themselves.
  (e) **Document-reference integrity.** Every repo-relative ``docs/…`` path
      named in a tracked markdown file, in ``custom_components/`` or in
      ``tests/`` must resolve to a **tracked** file. Guard (a) protects section
      numbers; this one protects the file paths around them — including the
      case that motivated it, a finished ADR that lived only on the author's
      disk while three tracked files (one of them shipped to users via HACS)
      already pointed at it.
  (f) **Repair-issue coverage.** Every ``ISSUE_*`` id in ``const.py`` is named
      in the SPEC, carries an ``issues`` translation in *both* shipped
      languages, and opens exactly the ``{slot}`` names that
      ``ISSUE_TRANSLATION_PLACEHOLDERS`` declares. A repair card is the loudest
      thing this integration can say to an operator; one that ships with an
      untranslated key renders as a raw slug, one whose slot nobody fills
      renders that slot verbatim ("{count} of {configured} configured
      measurement channels ..."), and one the SPEC never mentions is a
      behaviour nobody agreed to.
  (g) **Action-count integrity.** The ``async_setup`` docstring must name every
      service in ``services.yaml`` and state their number. Written after that
      docstring claimed "All six services" for four releases while the manifest
      had grown to ten — a reader's first, wrongest impression of the surface.
  (h) **Version-stamp currency.** The SPEC header's "Gilt für Version: <x>"
      must equal ``const.INTEGRATION_VERSION``. A stamp nobody maintains is
      worse than none — it reads as authoritative while it rots, exactly the
      failure class of the stale "All six services" docstring.
  (i) **No historical prose.** ``docs/SPEC.md`` must not carry the markers of
      the old founding document: an explicit "historisch, nicht normativ" flag
      anywhere in the body, or a *heading* for a provenance chapter
      ("Phasenplan", "Entscheidungspunkte", "Betreiber-Antworten", …). Markers
      and headings, never plain keywords — the SPEC may legitimately describe
      compatibility with older stored state (SPEC §1.3 rule 4), and its header
      may say where the Phasenplan went.

Deliberately *lower bounds*: a mere word match proves the name appears, not
that the prose is good. The point is that the mechanical gap — a field or an
action that the SPEC has never heard of, a citation that points nowhere —
fails a test instead of aging quietly.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import py_compile
import random
import re
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_SPEC_PATH = _REPO / "docs" / "SPEC.md"
_INTEGRATION = _REPO / "custom_components" / "balcony_solar_forecast"
_SERVICES_YAML = _INTEGRATION / "services.yaml"
_CONST_PY = _INTEGRATION / "const.py"
_INIT_PY = _INTEGRATION / "__init__.py"
_TRANSLATIONS = _INTEGRATION / "translations"
# Both shipped languages. A repair issue must be readable in each.
_LANGUAGES = ("en", "de")
_SCAN_ROOTS = (
    _REPO / "custom_components",
    _REPO / "tests",
    _REPO / "scripts",
    _REPO / "dashboards",
    _REPO / "docs",
)
# Text-bearing sources that carry citations: python, the service manifest, the
# bundled Lovelace cards, icons/manifest json, prose.
_SCAN_SUFFIXES = {".py", ".yaml", ".yml", ".js", ".json", ".md"}
# Excluded from the citation scan (relative POSIX prefixes). Finished orders and
# the historical record keep the numbering they were written against; the SPEC
# itself uses bare "§x" cross-references, not "SPEC §x" citations.
_CITATION_EXCLUDES = (
    "docs/orders/",
    "docs/HISTORIE.md",
    "docs/SPEC.md",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# SPEC parsing.
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{2,6})\s+(.+?)\s*$", re.M)
# "§1 Vertrag", "4. Physikkern", "§14.1 Prognose-Sensoren" -> 1 / 4 / 14.1
_NUMBERED_RE = re.compile(r"^(?:§\s*)?(\d+(?:\.\d+)*)[.):]?(?:\s|$)")
# "Anhang A: Konventionen" -> "Anhang A"
_APPENDIX_RE = re.compile(r"^(Anhang\s+[A-Z])\b")


def _headings() -> list[tuple[int, str, str]]:
    """Return ``(level, ident, title)`` for every identifiable SPEC heading.

    ``ident`` is the section number ("14.1") or the appendix key ("Anhang A");
    unnumbered prose headings (e.g. "### Was dieses Dokument ist") are skipped.
    """
    out: list[tuple[int, str, str]] = []
    for m in _HEADING_RE.finditer(_read(_SPEC_PATH)):
        level, title = len(m.group(1)), m.group(2)
        num = _NUMBERED_RE.match(title)
        if num is not None:
            out.append((level, num.group(1), title))
            continue
        app = _APPENDIX_RE.match(title)
        if app is not None:
            out.append((level, app.group(1), title))
    return out


# ---------------------------------------------------------------------------
# (a) Citation integrity.
# ---------------------------------------------------------------------------

# One citation *run*: the "SPEC §" prefix plus any number of further sections
# chained with a separator, so "SPEC §9/§10", "SPEC §6, §9, §10" and
# "SPEC §5 und §6" each yield all of their sections. A trailing sentence period
# is not consumed (the number pattern needs a digit after the dot).
_CITE_RUN_RE = re.compile(
    r"SPEC\s*§\s*\d+(?:\.\d+)*"
    r"(?:\s*(?:[/,+&]|und)\s*§\s*\d+(?:\.\d+)*)*"
)
_SECTION_NO_RE = re.compile(r"\d+(?:\.\d+)*")


def _located_matches(pattern, text):
    """Track line numbers without recounting the preceding lines at each match."""
    offset, line = 0, 1
    for match in pattern.finditer(text):
        start = match.start()
        line += text.count("\n", offset, start)
        yield line, match.group()
        offset = start


def _scan_citations() -> list[tuple[str, int, str]]:
    """Every SPEC citation in the tree as ``(relative path, line, section)``."""
    found: list[tuple[str, int, str]] = []
    for root in _SCAN_ROOTS:
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in _SCAN_SUFFIXES:
                continue
            if "__pycache__" in path.parts:
                continue
            rel = path.relative_to(_REPO).as_posix()
            if rel.startswith(_CITATION_EXCLUDES):
                continue
            text = _read(path)
            for line, run in _located_matches(_CITE_RUN_RE, text):
                for sec in _SECTION_NO_RE.findall(run):
                    found.append((rel, line, sec))
    return found


def test_every_spec_citation_resolves_to_a_heading():
    """A cited section number must exist as a heading in docs/SPEC.md.

    This is the enforcement arm of the append-only rule (SPEC §1.3): renumbering
    or deleting a section breaks here, naming the exact citation sites to fix.

    It cannot catch a citation that still *resolves* but now points at a
    different topic — the risk the one-off renumbering carried. That is why the
    rewrite moved every citation in a single pass and why numbers are
    append-only from now on.
    """
    citations = _scan_citations()
    # Sanity: the scanner must actually see the citation corpus (a silent
    # regex/glob regression would make this test vacuously green).
    assert len(citations) > 300, f"citation scanner found only {len(citations)}"

    known = {ident for _lvl, ident, _title in _headings()}
    dangling = sorted(
        {(sec, rel, line) for rel, line, sec in citations if sec not in known}
    )
    assert not dangling, (
        "SPEC citations point at sections that do not exist in docs/SPEC.md:\n"
        + "\n".join(f"  §{sec}  <- {rel}:{line}" for sec, rel, line in dangling)
        + "\n\nFix by adding the missing section to docs/SPEC.md (numbers are"
        " append-only, never reused) or by correcting the citation."
    )


# ---------------------------------------------------------------------------
# (b) Service coverage.
# ---------------------------------------------------------------------------

_SERVICE_KEY_RE = re.compile(r"^([a-z][a-z0-9_]*):\s*$", re.M)


def test_every_service_is_documented_in_the_spec():
    """Each service in services.yaml must be named somewhere in the SPEC."""
    services = _SERVICE_KEY_RE.findall(_read(_SERVICES_YAML))
    assert len(services) >= 10, f"service scanner found only {services}"

    spec = _read(_SPEC_PATH)
    missing = [s for s in services if not re.search(rf"\b{s}\b", spec)]
    assert not missing, (
        "services defined in services.yaml but never named in docs/SPEC.md: "
        + ", ".join(missing)
        + "\n\nDocument the action in its defining section and list it in the"
        " §19 action inventory."
    )


# ---------------------------------------------------------------------------
# (c) Config-surface coverage.
# ---------------------------------------------------------------------------

_SITE_BLOCK_MARKER = "# --- Config-flow keys (inside the site object) ---"
_CONF_ASSIGN_RE = re.compile(r'^(CONF_[A-Z0-9_]+)\s*=\s*"([^"]+)"')

# Deliberate exceptions to (c), each with its reason. Keep this list short: an
# entry means "the SPEC is NOT required to name this key", which is a hole in
# the guard, not a shortcut.
_FIELD_ALLOWLIST = {
    # Shared by planes and inverter groups. As a bare word "name" matches
    # almost any prose, so requiring it proves nothing; the field itself is
    # documented in the §7.3 / §7.5 schema tables.
    "name",
}


def _site_config_fields() -> dict[str, str]:
    """``{CONF_* constant: string value}`` for the site-object config block."""
    lines = _read(_CONST_PY).splitlines()
    start = lines.index(_SITE_BLOCK_MARKER) + 1
    fields: dict[str, str] = {}
    for line in lines[start:]:
        if line.startswith("# --- "):  # next const.py section
            break
        m = _CONF_ASSIGN_RE.match(line)
        if m is not None:
            fields[m.group(1)] = m.group(2)
    return fields


def test_every_public_site_config_field_is_documented_in_the_spec():
    """Each operator-editable site/plane/horizon/group key appears in the SPEC.

    The site object is the integration's public configuration surface: it is
    persisted in the config entry, edited by hand in the object selector and
    feeds the config fingerprint. A key the SPEC has never named is a key
    nobody can be held to.
    """
    fields = _site_config_fields()
    assert len(fields) >= 20, f"const.py site-block scanner found {fields}"

    spec = _read(_SPEC_PATH)
    missing = sorted(
        f"{value} ({const})"
        for const, value in fields.items()
        if value not in _FIELD_ALLOWLIST and not re.search(rf"\b{value}\b", spec)
    )
    assert not missing, (
        "site-config fields defined in const.py but never named in"
        " docs/SPEC.md:\n  " + "\n  ".join(missing)
        + "\n\nAdd the field to the §7 schema tables (name, meaning, range /"
        " default) and to the section that describes its behaviour."
    )


# ---------------------------------------------------------------------------
# (d) Signpost completeness.
# ---------------------------------------------------------------------------

_SIGNPOST_START = "### §1.2 Wegweiser"
_SIGNPOST_END = "### §1.3 Änderungsregeln"

# The signpost cannot route to itself; §1 CONTAINS the signpost.
_SIGNPOST_ALLOWLIST = {"1"}


def test_every_top_level_section_is_covered_by_the_signpost():
    """Every ``##`` section is reachable from the SPEC §1.2 signpost table.

    A section the table does not route to is a section that grew past the map.
    Unlike the pre-rewrite variant there is no "historisch, nicht normativ"
    escape hatch: every section of a current-state spec is current doctrine and
    has to be findable as such.
    """
    spec = _read(_SPEC_PATH)
    for marker in (_SIGNPOST_START, _SIGNPOST_END):
        assert marker in spec, (
            f"SPEC signpost marker {marker!r} not found in docs/SPEC.md — this"
            " guard reads the topic table between the §1.2 and §1.3 headings."
        )
    start = spec.index(_SIGNPOST_START)
    block = spec[start : spec.index(_SIGNPOST_END, start)]

    referenced = {n.split(".")[0] for n in re.findall(r"§\s*(\d+(?:\.\d+)*)", block)}
    referenced |= set(re.findall(r"Anhang\s+[A-Z]", block))

    uncovered = [
        f"{ident} ({title})"
        for level, ident, title in _headings()
        if level == 2 and ident not in referenced and ident not in _SIGNPOST_ALLOWLIST
    ]
    assert not uncovered, (
        "top-level SPEC sections missing from the §1.2 signpost table:\n  "
        + "\n  ".join(uncovered)
        + "\n\nAdd a row to the topic table naming the new section."
    )


# ---------------------------------------------------------------------------
# (e) Document-reference integrity.
# ---------------------------------------------------------------------------

# A repo-relative docs path. The lookbehind keeps foreign paths out: a quoted
# `battery-manager-ha/docs/orders/…` belongs to another repository and must not
# be resolved here. Trailing "*" / "…" mark an intentional family reference
# ("docs/adr/ADR-0022-*"), a trailing "/" a directory.
# Place the lookbehind after the literal so the regex can search for the prefix.
_DOC_REF_RE = re.compile(r"docs/(?<![\w/.\-]docs/)[A-Za-z0-9._/*…-]+")
# Sentence punctuation that can cling to a path in prose ("see docs/SPEC.md.").
_REF_TRAILERS = ".,;:)`'\"„“”"


def _tracked_files() -> set[str]:
    """Repo-relative POSIX paths of all git-tracked files."""
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=_REPO,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as err:  # pragma: no cover
        pytest.skip(f"git not available for tracked-file lookup: {err}")
    return {p for p in proc.stdout.split("\0") if p}


def _scan_doc_refs(tracked: set[str]) -> list[tuple[str, int, str]]:
    """Every ``docs/…`` reference as ``(relative path, line, reference)``.

    Scanned: tracked markdown anywhere plus the code/test sources already
    covered by guard (a). CI workflows are deliberately excluded — they carry
    anchored *grep patterns* over doc paths (with the dot backslash-escaped),
    which are not references and would only produce false positives.
    """
    found: list[tuple[str, int, str]] = []
    for rel in sorted(tracked):
        suffix = Path(rel).suffix.lower()
        is_source = rel.startswith(("custom_components/", "tests/"))
        if not (suffix == ".md" or (is_source and suffix in _SCAN_SUFFIXES)):
            continue
        path = _REPO / rel
        if not path.is_file():  # tracked but deleted in the working tree
            continue
        text = _read(path)
        for line, ref in _located_matches(_DOC_REF_RE, text):
            found.append((rel, line, ref.rstrip(_REF_TRAILERS)))
    return found


def _doc_ref_resolves(ref: str, tracked: set[str]) -> bool:
    if ref.endswith("/"):  # directory: at least one tracked file below it
        prefix = ref
        return any(f.startswith(prefix) for f in tracked)
    if ref.endswith(("*", "…")):  # family reference: prefix match
        prefix = ref.rstrip("*…")
        return any(f.startswith(prefix) for f in tracked)
    return ref in tracked


def test_every_doc_reference_resolves_to_a_tracked_file():
    """A ``docs/…`` path named in the repo must exist *in the repo*.

    Existence on the author's machine is not enough: the reference is read by
    someone with a fresh clone, so the target has to be committed. That is the
    exact failure this guard was written for — const.py, the SPEC and the
    changelog citing an ADR that was still untracked.
    """
    tracked = _tracked_files()
    refs = _scan_doc_refs(tracked)
    # Sanity: a broken regex or glob would make this test vacuously green.
    assert len(refs) > 20, f"doc-reference scanner found only {len(refs)}"

    references = {ref for _, _, ref in refs}
    unresolved = {ref for ref in references if not _doc_ref_resolves(ref, tracked)}
    dangling = sorted(
        {(ref, rel, line) for rel, line, ref in refs if ref in unresolved}
    )
    assert not dangling, (
        "documents referenced in tracked files but not tracked themselves:\n"
        + "\n".join(f"  {ref}  <- {rel}:{line}" for ref, rel, line in dangling)
        + "\n\nFix by committing the referenced document, or by rewriting the"
        " reference so it names no path."
    )


# ---------------------------------------------------------------------------
# (f) Repair-issue coverage.
# ---------------------------------------------------------------------------

_ISSUE_ASSIGN_RE = re.compile(r'^(ISSUE_[A-Z0-9_]+)\s*=\s*"([^"]+)"', re.M)


def _repair_issue_ids() -> dict[str, str]:
    """``{ISSUE_* constant: translation key}`` for every repair issue."""
    return dict(_ISSUE_ASSIGN_RE.findall(_read(_CONST_PY)))


def test_every_repair_issue_is_documented_in_the_spec():
    """A repair card the SPEC has never heard of is behaviour nobody agreed to.

    Repair issues are the integration's loudest channel to the operator — the
    only one that survives a restart and appears unprompted in the UI. Which
    ones exist, and under what condition, belongs in the contract.
    """
    issues = _repair_issue_ids()
    # Sanity only: prove the scanner sees the block. Deliberately NOT the exact
    # count — this guard is about coverage, not about freezing the surface.
    assert len(issues) >= 3, f"const.py issue scanner found {issues}"

    spec = _read(_SPEC_PATH)
    missing = sorted(
        f"{key} ({const})"
        for const, key in issues.items()
        if not re.search(rf"\b{re.escape(key)}\b", spec)
    )
    assert not missing, (
        "repair issues defined in const.py but never named in docs/SPEC.md:\n  "
        + "\n  ".join(missing)
        + "\n\nName the issue id in the section that describes the condition"
        " that raises it."
    )


@pytest.mark.parametrize("lang", _LANGUAGES)
def test_every_repair_issue_is_translated(lang: str):
    """An untranslated repair key renders in the UI as a raw slug.

    Both shipped languages, title AND description: a card that says
    ``learning_stalled_dead_channel`` teaches the operator nothing, which
    defeats the entire point of raising it.
    """
    issues = _repair_issue_ids()
    blob = json.loads(_read(_TRANSLATIONS / f"{lang}.json"))
    translated = blob.get("issues") or {}

    missing = sorted(key for key in issues.values() if key not in translated)
    assert not missing, (
        f"repair issues without a translations/{lang}.json entry:\n  "
        + "\n  ".join(missing)
    )
    incomplete = sorted(
        key
        for key in issues.values()
        if not (translated[key].get("title") and translated[key].get("description"))
    )
    assert not incomplete, (
        f"repair issues with an incomplete translations/{lang}.json entry"
        " (title + description are both required):\n  " + "\n  ".join(incomplete)
    )


# ``{count}``, ``{last_day}`` — the placeholder slots Home Assistant fills from
# ``translation_placeholders``. Deliberately narrow so ordinary prose braces
# could never be mistaken for one.
_PLACEHOLDER_SLOT_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}")


def _const_module():
    """Import ``const.py`` standalone — no package ``__init__``, so no HA.

    ``const.py`` is import-free by design, which is what lets this pure guard
    read the DECLARED constant instead of re-parsing its literal text.
    """
    spec = importlib.util.spec_from_file_location("_bsf_const_guard", _CONST_PY)
    module = importlib.util.module_from_spec(spec)
    # Compile source directly. Bytecode reuse can conceal same-size edits
    # made within the file timestamp's resolution.
    code = compile(_CONST_PY.read_bytes(), str(_CONST_PY), "exec", dont_inherit=True)
    exec(code, module.__dict__)
    return module


@pytest.mark.parametrize("lang", _LANGUAGES)
def test_every_repair_issue_slot_matches_the_declared_placeholders(lang: str):
    """A slot nobody fills renders verbatim in the repair dialog.

    Same failure class as an untranslated key, one level deeper: HA substitutes
    ``translation_placeholders`` into the ``{slot}``\\ s, and a slot the code
    never passes stays in the text as ``{count}``. The actionable half of these
    cards — which plane, which entity id, how many days — is their entire
    reason to exist, so ``const.ISSUE_TRANSLATION_PLACEHOLDERS`` declares the
    contract once and BOTH sides are checked against it (this guard for the
    translations; ``test_learning_visibility`` for the code that fills them).
    """
    declared = _const_module().ISSUE_TRANSLATION_PLACEHOLDERS
    issues = _repair_issue_ids()

    undeclared = sorted(set(issues.values()) - set(declared))
    assert not undeclared, (
        "repair issues missing from const.ISSUE_TRANSLATION_PLACEHOLDERS:\n  "
        + "\n  ".join(undeclared)
        + "\n\nDeclare the placeholder names the code passes (an empty"
        " frozenset() for a card without slots)."
    )

    blob = json.loads(_read(_TRANSLATIONS / f"{lang}.json"))
    translated = blob.get("issues") or {}
    mismatched = []
    for key in sorted(issues.values()):
        entry = translated.get(key) or {}
        text = f"{entry.get('title', '')}\n{entry.get('description', '')}"
        slots = set(_PLACEHOLDER_SLOT_RE.findall(text))
        if slots != set(declared[key]):
            mismatched.append(
                f"{key}: {lang}.json opens {sorted(slots)}, "
                f"const declares {sorted(declared[key])}"
            )
    assert not mismatched, (
        f"repair-issue placeholder mismatch between translations/{lang}.json and"
        " const.ISSUE_TRANSLATION_PLACEHOLDERS:\n  "
        + "\n  ".join(mismatched)
        + "\n\nAn undeclared slot renders verbatim to the operator; a declared"
        " one the text never uses is a placeholder built for nothing."
    )


# ---------------------------------------------------------------------------
# (g) Action-count integrity.
# ---------------------------------------------------------------------------

_ASYNC_SETUP_DOC_RE = re.compile(
    r"async def async_setup\([^)]*\)[^:]*:\s*\"\"\"(.*?)\"\"\"", re.S
)


def test_admin_actions_match_spec():
    """SPEC §19 must include read-only admin actions such as review_dc_day."""
    source = ast.parse(_read(_INTEGRATION / "_services.py"))
    register = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                    and node.name == "async_register_services")
    const = _const_module()
    admin = {
        getattr(const, call.args[2].id)
        for call in ast.walk(register)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        and call.func.id == "async_register_admin_service"
    }
    section = _read(_SPEC_PATH).split("## §19 ", 1)[1].split("## §20 ", 1)[0]
    permissions = section.split("**Berechtigungen.**", 1)[1].split("\n\n", 1)[0]
    assert admin
    assert set(re.findall(r"`([a-z_]+)`", permissions)) == admin


def test_async_setup_docstring_matches_services_yaml():
    """The service list in ``async_setup``'s docstring must be current.

    That docstring is the first description of the action surface any reader
    meets, and it claimed "All six services" — naming six of them — while
    ``services.yaml`` had grown to ten. A stale count is worse than none: it
    reads as authoritative.
    """
    services = _SERVICE_KEY_RE.findall(_read(_SERVICES_YAML))
    match = _ASYNC_SETUP_DOC_RE.search(_read(_INIT_PY))
    assert match is not None, "async_setup has no docstring to check"
    doc = match.group(1)

    unnamed = [s for s in services if not re.search(rf"\b{s}\b", doc)]
    assert not unnamed, (
        "services registered by async_setup but not named in its docstring: "
        + ", ".join(unnamed)
    )
    # Bound to the SENTENCE that states the count, not to "a digit somewhere in
    # the text": ``\b10\b`` was satisfied by any stray 10 (a §10 reference, a
    # version, a count of something else), so the guard passed on a docstring
    # that had gone stale.
    stated = re.search(r"All (\w+) services\b", doc)
    assert stated is not None, (
        "async_setup's docstring must state the count as 'All <n> services ...' "
        "so the count is machine-checkable"
    )
    assert stated.group(1) == str(len(services)), (
        f"async_setup's docstring says 'All {stated.group(1)} services' while "
        f"services.yaml registers {len(services)}; it read 'All six services' "
        "for four releases while services.yaml had grown to ten."
    )


# ---------------------------------------------------------------------------
# (h) Version-stamp currency.
# ---------------------------------------------------------------------------

# The header stamp, e.g. "> **Gilt für Version: 0.23.1** · Zuletzt aktualisiert:
# 2026-07-25". Anchored to a blockquote line in the first few lines of the file
# so a version number appearing anywhere in the prose cannot satisfy it.
_VERSION_STAMP_RE = re.compile(
    r"^>\s*\*\*Gilt für Version:\s*([0-9][^*]*?)\s*\*\*", re.M
)


def test_spec_version_stamp_matches_the_shipped_version():
    """The SPEC header must name the version it was last reviewed against.

    A current-state specification is only as trustworthy as the claim "this
    describes version X". Without a machine check that claim is the same kind of
    quiet liability as the "All six services" docstring: authoritative-looking
    and four releases stale. The stamp lives in the header blockquote, is read
    from there, and is compared with ``const.INTEGRATION_VERSION``.
    """
    head = _read(_SPEC_PATH)[:2000]
    match = _VERSION_STAMP_RE.search(head)
    assert match is not None, (
        "docs/SPEC.md has no version stamp in its header. Add a blockquote line"
        ' "> **Gilt für Version: <x.y.z>** · Zuletzt aktualisiert: <YYYY-MM-DD>"'
        " directly under the title (SPEC §1.1)."
    )
    stamped = match.group(1).strip()
    shipped = _const_module().INTEGRATION_VERSION
    assert stamped == shipped, (
        f"docs/SPEC.md is stamped for version {stamped} while the integration"
        f" ships {shipped}.\n\nPull the SPEC header to {shipped} and check"
        " whether the contract itself changed with it — the stamp is a review"
        " marker, not a find-and-replace (SPEC §1.3 rule 6)."
    )


# ---------------------------------------------------------------------------
# (i) No historical prose.
# ---------------------------------------------------------------------------

# Explicit "this section is history" flags. These only ever appeared as such,
# so their mere presence anywhere in the body is the finding.
_HISTORY_FLAGS: tuple[tuple[str, str], ...] = (
    ("Historisch/", "the '*Historisch/… — beschreibt nicht das aktuelle"
                    " Verhalten*' flag the old sections carried"),
    ("Historisch, nicht normativ", "the old §0 listing of historical sections"),
    ("Gründungsdokument", "the founding-document framing"),
    ("Jury-Urteil", "the design-review verdict"),
)
# Chapter topics that are provenance by definition. Checked against HEADINGS
# only: the header may legitimately say "the Phasenplan now lives in HISTORIE",
# but a *section* by that name is the old document growing back.
_HISTORY_CHAPTERS: tuple[tuple[str, str], ...] = (
    ("Phasenplan", "the delivery-plan chapter"),
    ("Entscheidungspunkte", "the D-P decision log"),
    ("Betreiber-Antworten", "the operator-interview protocol"),
    ("Messdaten-Befunde", "the LTS analysis snapshot"),
    ("Ausgangslage", "the pre-project findings"),
)


def test_spec_carries_no_historical_sections():
    """docs/SPEC.md describes the present tense only (SPEC §1.1, §1.3).

    The operator's rule is that the specification states the requirements of the
    *current* version — not how the project got there. Provenance belongs in
    ``docs/HISTORIE.md``, which is explicitly non-normative and carries the
    old→new section mapping.

    Deliberately marker-based, not keyword-based: a rule about compatibility
    with older stored state ("a snapshot without the shadow curve falls back
    to …") is current behaviour and must stay. What must not come back is a
    *section* of history — hence the structural markers below.
    """
    spec = _read(_SPEC_PATH)
    found = [
        f"{marker!r} ({why})" for marker, why in _HISTORY_FLAGS if marker in spec
    ]
    titles = "\n".join(title for _lvl, _ident, title in _headings())
    found += [
        f"heading containing {marker!r} ({why})"
        for marker, why in _HISTORY_CHAPTERS
        if marker in titles
    ]
    assert not found, (
        "docs/SPEC.md carries historical prose again:\n  "
        + "\n  ".join(found)
        + "\n\nMove it to docs/HISTORIE.md (non-normative) and leave only the"
        " behaviour the shipped version owes its users."
    )


def test_historie_document_exists_and_carries_the_transition_table():
    """The old numbering must stay resolvable for issues, PRs and changelogs.

    The one-off renumbering is the only reason ``docs/HISTORIE.md`` is not
    optional: without §H13 an entry that says "SPEC §5" is unreadable, because
    §5 now means something else entirely.
    """
    path = _REPO / "docs" / "HISTORIE.md"
    assert path.is_file(), "docs/HISTORIE.md is missing (SPEC §1.3 rule 5)"
    text = _read(path)
    assert "§H13" in text and "Übergangstabelle" in text, (
        "docs/HISTORIE.md must keep the §H13 old→new transition table; it is"
        " what keeps pre-rewrite SPEC citations in CHANGELOG.md, docs/orders/"
        " and old PRs resolvable."
    )


def test_published_section_numbers_retain_their_contract_ids():
    """Freeze the published ID/number pairs, while allowing appended topics."""
    baseline = json.loads(_read(_REPO / "tests/fixtures/contracts/spec_sections.json"))
    sections = json.loads(_read(_REPO / "docs" / "traceability" / "sections.json"))
    for number, contract in baseline.items():
        assert sections[number]["id"] == contract, number
    # In particular, historical gaps are not free numbers.
    for number in sections.keys() - baseline.keys():
        parent, _, suffix = number.rpartition(".")
        siblings = [int(n.rpartition(".")[2]) for n in baseline if n.rpartition(".")[0] == parent]
        assert int(suffix) > max(siblings, default=0), number


@pytest.mark.parametrize(("check", "name"), [
    (test_every_public_site_config_field_is_documented_in_the_spec, "tau_leafed"),
    (test_every_repair_issue_is_documented_in_the_spec, "missing_contract_issue"),
    (test_async_setup_docstring_matches_services_yaml, "import_bootstrap"),
])
def test_contract_guards_detect_an_undocumented_inventory_item(monkeypatch, check, name):
    read = _read

    def incomplete(path):
        source = read(path)
        if path == _CONST_PY and name == "missing_contract_issue":
            return source + '\nISSUE_NEW = "missing_contract_issue"\n'
        if (path == _SPEC_PATH and name == "tau_leafed") or (path == _INIT_PY and name == "import_bootstrap"):
            return source.replace(name, "omitted")
        return source

    monkeypatch.setitem(globals(), "_read", incomplete)
    with pytest.raises(AssertionError, match=name):
        check()


def test_contract_guards_detect_unlisted_section_and_stale_version(monkeypatch, tmp_path):
    copy = tmp_path / "contract.md"
    original = _read(_SPEC_PATH)
    monkeypatch.setitem(globals(), "_SPEC_PATH", copy)
    copy.write_text(original + "\n## §999 Unlisted topic\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="999"):
        test_every_top_level_section_is_covered_by_the_signpost()
    copy.write_text(original.replace(_const_module().INTEGRATION_VERSION, "0.0.0", 1), encoding="utf-8")
    with pytest.raises(AssertionError, match="stamped for version 0.0.0"):
        test_spec_version_stamp_matches_the_shipped_version()


def test_document_resolution_requires_a_tracked_descendant():
    tracked = {"guide-old/intro.md"}
    assert not _doc_ref_resolves("guide/", tracked)
    assert not _doc_ref_resolves("guide/intro.md", tracked)
    tracked.add("guide/intro.md")
    assert _doc_ref_resolves("guide/", tracked)
    assert _doc_ref_resolves("guide/intro.md", tracked)


def test_unknown_section_in_compound_citation_is_rejected(monkeypatch, tmp_path):
    source = tmp_path / "example.py"
    source.write_text("# SPEC " + "§1/§999\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "_SCAN_ROOTS", (tmp_path,))
    monkeypatch.setitem(globals(), "_REPO", tmp_path)
    found = _scan_citations()
    assert [number for _, _, number in found] == ["1", "999"]
    # Preserve the production scanner's minimum corpus check.
    monkeypatch.setitem(globals(), "_scan_citations", lambda: found * 151)
    with pytest.raises(AssertionError, match="§999"):
        test_every_spec_citation_resolves_to_a_heading()


def test_source_scans_match_legacy_order_and_line_numbers(monkeypatch, tmp_path):
    """Keep the original matching boundaries and locations for both scans."""
    monkeypatch.setitem(globals(), "_SCAN_ROOTS", (tmp_path,))
    monkeypatch.setitem(globals(), "_REPO", tmp_path)
    docs = "docs" + "/"
    choices = (
        f" {docs}guide.md. ", f"other/{docs}foreign.md ", f"ö{docs}embedded.md ",
        f"{docs}adr/ADR-*", f"{docs}adr/ADR-…", f"{docs}folder/", "\n\n",
        " " + "SPEC\n§1.3 und\n§2 + §3.5 ", " " + "SPEC §2, §1.4 ",
        f"x{docs}*{docs}adr/ok.md", f"{docs}more/{docs}local.md",
    )
    rng = random.Random(21)
    content = "\n".join("".join(rng.choices(choices, k=5)) for _ in range(100))
    tracked = {f"{docs}guide.md", "notes.md", "deleted.md", "tests/example.py"}
    for name in ("notes.md", "scratch.md", "tests/example.py"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    old_docs = re.compile(r"(?<![\w/.\-])docs/[A-Za-z0-9._/*…-]+")
    old_refs = [
        (name, content.count("\n", 0, match.start()) + 1, match[0].rstrip(_REF_TRAILERS))
        for name in ("notes.md", "tests/example.py")
        for match in old_docs.finditer(content)
    ]
    assert _scan_doc_refs(tracked) == old_refs
    old_citations = [
        (name, content.count("\n", 0, match.start()) + 1, section)
        for name in ("notes.md", "scratch.md", "tests/example.py")
        for match in _CITE_RUN_RE.finditer(content)
        for section in _SECTION_NO_RE.findall(match[0])
    ]
    assert _scan_citations() == old_citations

    notes = tmp_path / "notes.md"
    previous = notes.stat()
    notes.write_text(content.replace("guide.md", "other.md"), encoding="utf-8")
    os.utime(notes, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    changed = [
        (name, line, ref.replace("guide.md", "other.md") if name == "notes.md" else ref)
        for name, line, ref in old_refs
    ]
    assert _scan_doc_refs(tracked) == changed
    assert _scan_doc_refs(tracked - {"notes.md"}) == [item for item in changed if item[0] != "notes.md"]


def test_spec_constants_read_source_even_with_matching_bytecode(monkeypatch, tmp_path):
    const = tmp_path / "const.py"
    const.write_text('INTEGRATION_VERSION = "1.2.3"\n', encoding="utf-8")
    monkeypatch.setitem(globals(), "_CONST_PY", const)
    previous = const.stat()
    py_compile.compile(str(const), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    assert _const_module().INTEGRATION_VERSION == "1.2.3"
    const.write_text('INTEGRATION_VERSION = "1.2.4"\n', encoding="utf-8")
    os.utime(const, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    assert _const_module().INTEGRATION_VERSION == "1.2.4"
