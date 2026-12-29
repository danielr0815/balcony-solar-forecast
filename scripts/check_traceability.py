"""Validate the static SPEC index without importing the integration or executing tests."""

import argparse
import ast
import csv
import io
import json
import os
import re
import sys
from collections import Counter
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__:
    from . import trace_ids
else:
    import trace_ids

ROOT = Path(__file__).resolve().parents[1]
HEADER = ["test", "sections", "anchors"]
EXTERNAL = {"11.4", "20.3"}


def unique(items, label):
    counts = Counter(items)
    if duplicates := sorted(k for k, n in counts.items() if n > 1):
        raise ValueError(f"{label} doppelt: {duplicates}")
    return set(counts)


def section_index(pairs):
    unique((key for key, _ in pairs), "JSON-Schlüssel")
    return dict(pairs)


def python_names(body, prefix="", *, tests=False):
    for node in body:
        if isinstance(node, ast.ClassDef):
            if not tests:
                yield prefix + node.name
            yield from python_names(node.body, prefix + node.name + ".", tests=tests)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not tests or node.name.startswith("test"):
                yield prefix + node.name
        elif not tests and isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    yield prefix + target.id


def _encoded_entries(entries):
    return json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()


class _PythonNameIndex:
    """Local, content-keyed AST names. The contract check always runs."""

    def __init__(self, root, path):
        self.root = root
        self.path = path.absolute()
        self.version = [sys.implementation.name, sys.version, sha256(Path(__file__).read_bytes()).hexdigest()]
        self.previous = {}
        self.current = {}
        # A checksum detects accidental damage. Public checks always derive
        # their names directly from ASTs.
        with suppress(OSError, ValueError, KeyError, RuntimeError):
            if self._safe_path() and self.path.is_file():
                data = json.loads(self.path.read_bytes())
                if not isinstance(data, dict) or data["version"] != self.version:
                    return
                entries = data["entries"]
                if (isinstance(entries, dict)
                        and all(isinstance(names, list) and all(isinstance(name, str) for name in names)
                                for names in entries.values())
                        and data["checksum"] == sha256(_encoded_entries(entries)).hexdigest()):
                    self.previous = entries

    def _safe_path(self):
        return self.path.is_relative_to(self.root) and self.path == self.path.resolve()

    def names(self, path, *, tests):
        source = path.read_bytes()
        mode = "tests" if tests else "symbols"
        key = f"{mode}:{sha256(source).hexdigest()}"
        names = self.current.get(key, self.previous.get(key))
        if names is None:
            text = source.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
            names = list(python_names(ast.parse(text).body, tests=tests))
        self.current[key] = names
        return names

    def save(self):
        if self.previous == self.current:
            return
        temporary = None
        try:
            if not self._safe_path():
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Place the temporary file on the same filesystem for atomic replacement.
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                data = dict(version=self.version, entries=self.current,
                            checksum=sha256(_encoded_entries(self.current)).hexdigest())
                stream.write(_encoded_entries(data))
            if self._safe_path():
                temporary.replace(self.path)
                temporary = None
        except (OSError, RuntimeError):
            # A read-only or concurrently changed cache directory cannot fail a contract check.
            pass
        finally:
            if temporary is not None:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)


def _python_file_names(path, *, tests=False, index=None):
    if index is not None:
        return index.names(path, tests=tests)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return python_names(tree.body, tests=tests)


def symbols(path, *, index=None):
    if path.suffix == ".py":
        return set(_python_file_names(path, index=index))
    source = path.read_text(encoding="utf-8")
    if path.suffix != ".js":
        raise ValueError(f"Unbekanntes Symbolformat: {path}")
    # Project JS style: top-level declarations, two-space methods, closing brace in column one.
    names = set(re.findall(r"^(?:export )?(?:async )?function (\w+)\s*\(", source, re.M))
    for cls, body in re.findall(r"^(?:export )?class (\w+)[^{]*\{\n(.*?)^\}", source, re.M | re.S):
        names.add(cls)
        names.update(cls + "." + method for method in
                     re.findall(r"^  (?:async )?(\w+)\s*\(", body, re.M))
    return names


def js_cases(path):
    source = path.read_text(encoding="utf-8")
    # Keep parameter templates as one definition, just like pytest.parametrize.
    for match in re.finditer(r"""^\s*(?:(?:for \([^\n]*?\)|\]\))\s+)?(?:await )?(?:test|check)\(\s*(["'`])(.+?)\1""",
                             source, re.M):
        yield match[2].strip()
    yield from re.findall(r"^// (Scenario \d+) —", source, re.M)
    if path.name == "cards_scope_and_controls.mjs":
        dispatch = source.split("await {")[-1].split("}[process.argv")[0]
        yield from re.findall(r"(?:^|,)\s*(\w+)", dispatch)
    if path.name == "browser_cards.mjs":
        yield from re.findall(r"^async function (check\w+|interactions)\(", source, re.M)


def inventory(root, *, index=None):
    for path in sorted((root / "tests").rglob("*.py")):
        key = path.relative_to(root).as_posix()
        for name in _python_file_names(path, tests=True, index=index):
            yield f"{key}::{name}"
    for path in [*sorted((root / "tests/harness").glob("*.mjs")),
                 root / "scripts/validation/browser_cards.mjs"]:
        key = path.relative_to(root).as_posix()
        cases = list(js_cases(path))
        if not cases:
            yield key
        for case in cases:
            yield f"{key}::{case}"
    for path in sorted((root / "scripts/tests").glob("*.ps1")):
        yield path.relative_to(root).as_posix()
    for name, _ in trace_ids.mutation_targets(root):
        yield name


def decisions(root, sections):
    result = {}
    for path in sorted((root / "docs/adr").glob("ADR-*.md")):
        if path.name == "ADR-0022-rechnungen-diffus-floor.md":
            continue
        source = path.read_text(encoding="utf-8")
        number = path.name.split("-")[1]
        status = re.search(r"^(?:Status:|\| \*\*Status\*\* \|)\s*([^\n|]+)", source, re.M)
        if number in result or not source.startswith(f"# ADR-{number}:") or not status or not status[1].strip():
            raise ValueError(f"ADR-Nummer, Titel oder Status ungültig: {path}")
        # Dated proposals can cite superseded rules. Only the current decision
        # and explicit implementation summary establish mandatory backlinks.
        for block in source.split("\n## ")[1:]:
            title, _, body = block.partition("\n")
            if title == "Entscheidung" or title.startswith("Implementierungsstand am "):
                for ref in re.findall(r"§(\d+(?:\.\d+)*)", body):
                    if ref not in sections or number not in sections[ref]["adrs"]:
                        raise ValueError(f"ADR-{number}: Rückverweis fehlt bei §{ref}")
        result[number] = (path.relative_to(root).as_posix(), status[1].strip())
    return result


def read_tests(path, sections, content=None):
    with (path.open(encoding="utf-8", newline="") if content is None else io.StringIO(content)) as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, []) != HEADER:
            raise ValueError(f"CSV-Kopf ungültig: {path}")
        for key, refs, anchors in rows:
            assigned = unique(refs.split(), key)
            direct = unique(anchors.split(), key)
            if not assigned or assigned - sections.keys() or direct - assigned or assigned & EXTERNAL:
                raise ValueError(f"Zuordnung ungültig: {key} {refs} / {anchors}")
            yield key, assigned, direct


def check(root, *, write=False, graph=None, index_path=None):
    directory = root / "docs" / "traceability"
    spec = (root / "docs/SPEC.md").read_text(encoding="utf-8")
    headings = unique(re.findall(r"^#{2,6} §(\d+(?:\.\d+)*)\s", spec, re.M), "Abschnitt")
    sections = json.loads((directory / "sections.json").read_text(encoding="utf-8"),
                          object_pairs_hook=section_index)
    if not write and (diff := headings ^ sections.keys()):
        raise ValueError(f"SPEC-Abschnitte fehlen oder verwaist: {sorted(diff)}")

    adrs = decisions(root, sections)
    referenced = set()
    cache = {}
    checked_paths = set()
    resolved_root = root.resolve()
    index = None
    if index_path is not None and not write and not os.environ.get("CI"):
        with suppress(OSError):
            index = _PythonNameIndex(resolved_root, index_path)
    for number, entry in sections.items():
        if not entry["requirement"].strip() or not entry["symbols"]:
            raise ValueError(f"Anforderung oder Symbol fehlt: §{number}")
        if number in EXTERNAL and not entry.get("gap", "").strip():
            raise ValueError(f"Abnahmegrenze fehlt: §{number}")
        referenced.update(unique(entry["adrs"], number))
        for ref in unique(entry["symbols"], number):
            file, sep, name = ref.partition("::")
            path = root / file
            if file not in checked_paths:
                if Path(file).is_absolute() or not path.resolve().is_relative_to(resolved_root) or not path.is_file():
                    raise ValueError(f"Datei fehlt: §{number} {ref}")
                checked_paths.add(file)
            if sep:
                if path not in cache:
                    cache[path] = symbols(path, index=index)
                if name not in cache[path]:
                    raise ValueError(f"Symbol fehlt: §{number} {ref}")
    if diff := referenced ^ adrs.keys():
        raise ValueError(f"ADR fehlt oder verwaist: {sorted(diff)}")

    views = {}
    if root == ROOT or (root / "docs" / "requirements").exists():
        result, views = trace_ids.build(root, sections, adrs)
        if graph is not None:
            graph.update(result)
    path = directory / "tests.csv"
    rows = list(read_tests(path, sections, views.get(path)))
    anchored = {number for _, _, direct in rows for number in direct}
    if missing := sections.keys() - anchored - EXTERNAL:
        raise ValueError(f"Testanker fehlen: {sorted(missing)}")
    public = rows.copy()
    local = root / ".codex-artifacts/traceability-local.csv"
    if not os.environ.get("CI") and local.is_file():
        rows.extend(read_tests(local, sections))
    mapped = unique((key for key, _, _ in rows), "Testzuordnung")
    definitions = inventory(root) if index is None else inventory(root, index=index)
    actual = unique(definitions, "Testdefinition")
    if mapped != actual:
        raise ValueError(f"Ohne Zuordnung: {sorted(actual - mapped)}\nVerwaist: {sorted(mapped - actual)}")
    for path, content in views.items():
        trace_ids.sync(path, content, write)
    if index is not None:
        index.save()
    return sections, public, adrs


def export(directory, sections, rows, adrs):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "matrix.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["section", "kind", "reference", "detail"])
        for number, entry in sections.items():
            writer.writerow([number, "requirement", entry["requirement"], entry.get("gap", "")])
            for ref in entry["symbols"]:
                writer.writerow([number, "source", ref, ""])
            for adr in entry["adrs"]:
                writer.writerow([number, "ADR", *adrs[adr]])
            for key, refs, anchors in rows:
                if number in refs:
                    writer.writerow([number, "anchor" if number in anchors else "test", key, ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Zielordner für matrix.csv")
    parser.add_argument("--write", action="store_true", help="SPEC und Register neu erzeugen")
    args = parser.parse_args()
    graph = {}
    try:
        sections, rows, adrs = check(ROOT, write=args.write, graph=graph)
        if args.export:
            export(args.export, sections, rows, adrs)
            trace_ids.export_graph(args.export, graph)
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"{len(sections)} Abschnitte, {len(rows)} Testeinträge, {len(adrs)} ADRs")
