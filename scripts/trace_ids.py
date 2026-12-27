"""Build the readable contract and bidirectional index from explicit, stable IDs."""

import ast
import csv
import io
import json
import re
from collections import defaultdict

MARKER = "<!-- generated: requirements -->"
FIELD = re.compile(r"### (REQ-([A-Z]{2,3})-\d{4}) · (.+)\n\n(.+)\n\n"
                   r"\*\*Abnahme\*\* (.+)\n\n\*\*Bezug\*\* §([\d.]+) · (UC-\d{4})(?=\n|$)")
HEADING = re.compile(r"^#{2,6} §(\d+(?:\.\d+)*) .+$", re.M)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def insert(mapping, key, value):
    require(key not in mapping, f"Doppelte ID {key}")
    mapping[key] = value


def read_catalog(folder, sections):
    cases = {}
    source = (folder / "USE-CASES.md").read_text(encoding="utf-8")
    for key, title, body in re.findall(r"^## (UC-\d{4}) · (.+)\n(.+)", source, re.M):
        insert(cases, key, {"title": title, "flow": body})
    require(len(cases) == len(re.findall(r"^## ", source, re.M)), "Anwendungsfall ungültig")
    rules = {}
    categories = {}
    for file in sorted(folder.glob("*.md")):
        if file.name in {"README.md", "USE-CASES.md"}:
            continue
        text = file.read_text(encoding="utf-8")
        category = file.stem
        require(text.startswith(f"# {category} · "), f"Kategorie fehlt in {file}")
        categories[category] = text.splitlines()[0].split(" · ", 1)[1]
        records = FIELD.findall(text)
        require(records and len(records) == text.count("\n### "), f"Regelformat in {file}")
        for key, prefix, title, rule, acceptance, section, case in records:
            require(prefix == category and section in sections and case in cases,
                    f"Bezug ungültig bei {key}")
            require(f'<a id="{key.lower()}"></a>\n### {key} · ' in text, f"Sprungziel fehlt für {key}")
            insert(rules, key, dict(title=title, rule=rule, acceptance=acceptance,
                                    section=section, case=case, category=category))
    require({v["section"] for v in rules.values()} == sections.keys(), "Abschnitt ohne Regel")
    require({v["case"] for v in rules.values()} == cases.keys(), "Verwaister Anwendungsfall")
    return cases, rules, categories


def references(field, allowed, label):
    values = field.split()
    require(values and len(values) == len(set(values)) and set(values) <= allowed.keys(),
            f"Ungültige Verknüpfung {label}: {field}")
    return values


def mutation_targets(root):
    """Read the actual pytest selectors without executing project scripts."""
    path = root / "scripts/mutation_smoke.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CASES" for t in node.targets):
            require(isinstance(node.value, (ast.Tuple, ast.List)), "Ungültige Mutationsliste")
            for case in node.value.elts:
                require(isinstance(case, ast.Call) and isinstance(case.func, ast.Name)
                        and case.func.id == "Mutation" and len(case.args) == 5, "Ungültiger Mutationsfall")
                name, selector = (ast.literal_eval(case.args[i]) for i in (0, 4))
                file, _, test = selector.partition("[")[0].partition("::")
                yield f"scripts/mutation_smoke.py::{name}", file + "::" + test.replace("::", ".")
            return
    raise ValueError("Mutationsliste CASES fehlt")


def read_links(root, sections, adrs, rules):
    folder = root / "docs" / "traceability"
    decisions = {}
    for number, (path, status) in adrs.items():
        fields = re.findall(r"^\*\*Anforderungen\*\* (.+)$", (root / path).read_text(encoding="utf-8"), re.M)
        require(len(fields) == 1 and re.fullmatch(r"\d{4}", number), f"ADR-Bezug fehlt {number}")
        keys = references(fields[0], rules, number)
        require({rules[k]["section"] for k in keys} == {n for n, s in sections.items() if number in s["adrs"]},
                f"ADR-Abschnitte widersprüchlich {number}")
        decisions["ADR-" + number] = dict(path=path, status=status, requirements=keys)
    tests = {}
    specific = {k for k, rule in rules.items() if not rule.get("scope")}
    with (folder / "bindings.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, []) == ["id", "test", "requirements", "related", "anchors"], "Spalten in bindings.csv")
        for key, name, field, related, anchors in reader:
            require(re.fullmatch(r"TEST-\d{5}", key), f"Test-ID ungültig {key}")
            keys = references(field, rules, key)
            require(specific.intersection(keys), f"Einzelregel fehlt für {key}")
            insert(tests, key, dict(name=name, requirements=keys, related=related.split(), anchors=anchors.split()))
    selectors = None
    for key, entry in tests.items():
        if entry["name"].startswith("scripts/mutation_smoke.py::"):
            require(len(entry["related"]) == 1, f"Mutationsziel fehlt {key}")
        if entry["related"]:
            references(" ".join(entry["related"]), tests, key)
            require(key not in entry["related"], f"Selbstbezug {key}")
            if entry["name"].startswith("scripts/mutation_smoke.py::"):
                target = tests[entry["related"][0]]
                require(specific.intersection(entry["requirements"], target["requirements"]),
                        f"Mutation und Regression ohne gemeinsame Anforderung {key}")
                if selectors is None:
                    selectors = dict(mutation_targets(root))
                require(selectors.get(entry["name"]) == target["name"], f"Falsches Mutationsziel {key}")
    return decisions, tests


def check_evidence(rules):
    """Only explicit human or external acceptance may lack a test definition."""
    manual = {
        "REQ-QUA-0004": "Review des Änderungsumfangs im PR",
        "REQ-QUA-0012": "Inbetriebnahme vor Ort am klaren Tag",
        "REQ-UNC-0012": "Prüfung beim externen Verbraucher",
    }
    for key, rule in rules.items():
        if rule.get("scope"):
            continue
        if key in manual:
            rule["manual"] = manual[key]
        else:
            require(rule["tests"], f"Testbezug fehlt für {key}")


def check_ledger(folder, ids):
    registered = set()
    for line in (folder / "ids.txt").read_text(encoding="utf-8").splitlines():
        key, _, reason = line.partition(" ")
        require(key not in registered and (key in ids) == (not reason.strip()), f"ID-Register {key}")
        registered.add(key)
    require(ids <= registered, f"Nicht registriert {sorted(ids - registered)[:3]}")


def sync(path, content, write):
    if write:
        path.write_text(content, encoding="utf-8")
    else:
        require(path.read_text(encoding="utf-8") == content, f"Veraltet {path.name}, bitte --write ausführen")


def build(root, sections, adrs):
    folder = root / "docs" / "requirements"
    cases, rules, categories = read_catalog(folder, sections)
    # A legacy section reference identifies only its overall contract.
    # Never infer the first specific acceptance criterion from that reference.
    for number, item in sections.items():
        key = item["id"]
        category = key.split("-")[1] if "-" in key else ""
        require(re.fullmatch(r"REQ-[A-Z]{2,3}-\d{4}", key) and category in categories
                and item["case"] in cases, f"Abschnitts-ID §{number}")
        insert(rules, key, dict(title=f"Abschnittsvertrag §{number}", rule=item["requirement"],
                                section=number, case=item["case"], category=category, scope=True,
                                acceptance="Es gelten die Einzelkriterien des Abschnitts."))
    decisions, tests = read_links(root, sections, adrs, rules)
    check_ledger(folder, cases.keys() | rules.keys() | decisions.keys() | tests.keys())
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["test", "sections", "anchors"])
    for test in tests.values():
        refs = dict.fromkeys(rules[k]["section"] for k in test["requirements"])
        writer.writerow([test["name"], " ".join(refs), " ".join(test["anchors"])])
    by_section = defaultdict(list)
    by_case = defaultdict(list)
    for key, entry in rules.items():
        by_section[entry["section"]].append(key)
        by_case[entry["case"]].append(key)
        entry.update(tests=[], decisions=[], symbols=[])
        if entry.get("scope"):
            entry["symbols"] = sections[entry["section"]]["symbols"].copy()
        else:
            entry["parent"] = sections[entry["section"]]["id"]
    for group, records in (("tests", tests), ("decisions", decisions)):
        for key, record in records.items():
            for req in record["requirements"]:
                rules[req][group].append(key)
    check_evidence(rules)
    with (folder.parent / "traceability" / "symbols.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, []) == ["symbol", "requirements"], "Spalten in symbols.csv")
        present = set()
        for symbol, field in reader:
            require(symbol not in present, f"Doppeltes Symbol {symbol}")
            present.add(symbol)
            for key in references(field, rules, symbol):
                require(not rules[key].get("scope"), f"Einzelregel für {symbol} erforderlich")
                require(symbol in sections[rules[key]["section"]]["symbols"], f"Symbolbezug {key}")
                rules[key]["symbols"].append(symbol)
    for number, keys in by_section.items():
        require({s for k in keys if not rules[k].get("scope") for s in rules[k]["symbols"]} == set(sections[number]["symbols"]),
                f"Symbolzuordnung §{number}")
        for key in keys:
            require(rules[key]["symbols"], f"Codebezug fehlt {key}")

    def link(key, prefix=""):
        if rules[key].get("scope"):
            target = "SPEC.md" if prefix else "../SPEC.md"
            return f"[{key}]({target}#{key.lower()})"
        return f"[{key}]({prefix}{rules[key]['category']}.md#{key.lower()})"

    index = ["# Anforderungsregister", "", "[Gesamtfassung](../SPEC.md) · [Anwendungsfälle](USE-CASES.md) · "
             "[Entscheidungen](../adr/README.md) · [Prüfmatrix und Pflege](../traceability/README.md)", "",
             "Die Nummer bleibt bei Umbenennungen erhalten. Das Präfix bezeichnet das Fachgebiet bei Vergabe.",
             "Abschnittsverträge bündeln den Kontext. Nur Einzelregeln benennen konkrete Abnahmekriterien.",
             "", "## Fachgebiete", "", "| Kürzel | Thema | Regeln |", "| --- | --- | ---: |"]
    for category, title in categories.items():
        count = sum(r["category"] == category and not r.get("scope") for r in rules.values())
        index.append(f"| [{category}]({category}.md) | {title} | {count} |")
    index += ["", "## Nach Anwendungsfall", ""]
    for key, record in cases.items():
        index += [f"### {key} · {record['title']}", "", " ".join(map(link, by_case[key])), ""]
    index += ["## Nach Anforderung", "", "Zuordnungen zeigen den fachlichen Bezug. "
              "Die Testzahl ist kein Nachweis bestandener Abnahmekriterien. "
              "Die Prüfmatrix enthält die konkreten Symbole und Testnamen.", "",
              "| ID | Anforderung | § | Code | Tests | Entscheidungen |", "| --- | --- | --- | --- | ---: | --- |"]
    for key, record in rules.items():
        adr_links = " ".join(f"[{a}](../../{decisions[a]['path']})" for a in record["decisions"])
        title = (record["title"] + (" · " + record["rule"] if record.get("scope") else "")).replace("|", r"\|")
        index.append(f"| {link(key)} | {title} | {record['section']} | {len(record['symbols'])} "
                     f"| {record.get('manual') or len(record['tests'])} | {adr_links} |")
    spec = folder.parent / "SPEC.md"
    header, sep, _ = spec.read_text(encoding="utf-8").partition(MARKER)
    require(sep, "Markierung in SPEC fehlt")
    chapters = sorted((folder / "details").glob("*.md"))
    body = "\n\n".join(p.read_text(encoding="utf-8").rstrip() for p in chapters)
    body = (body.replace("](../../HISTORIE.md)", "](HISTORIE.md)").replace("](../../adr/)", "](adr/)")
            .replace("](../../../scripts/", "](../scripts/").replace("](../../traceability/", "](traceability/"))
    require(HEADING.findall(body) == list(sections), "Abschnittsfolge der Teilfassungen")
    nav = " · ".join(f"[{cat}](requirements/{cat}.md)" for cat in categories)

    def annotate(match):
        scope = sections[match[1]]["id"]
        keys = [k for k in by_section[match[1]] if k != scope]
        links = " ".join(link(k, "requirements/") for k in keys)
        criteria = "\n\n".join(
            f"**{k} · {rules[k]['title']}**\n\n{rules[k]['rule']}\n\n"
            f"**Abnahme** {rules[k]['acceptance']} ({rules[k]['case']})"
            for k in keys
        )
        return (f'{match[0]}\n\n<a id="{scope.lower()}"></a>\n**{scope}** · {rules[scope]["rule"]}\n\n'
                f"{links}\n\n<details><summary>Regeln und Abnahmekriterien</summary>"
                f"\n\n{criteria}\n\n</details>")

    full = (header + MARKER + "\n\n[Anforderungsregister](requirements/README.md) · "
            "[Anwendungsfälle](requirements/USE-CASES.md) · [Pflege](traceability/README.md)\n\n"
            + nav + "\n\n" + HEADING.sub(annotate, body) + "\n")
    views = {folder.parent / "traceability" / "tests.csv": output.getvalue(),
             folder / "README.md": "\n".join(index) + "\n", spec: full}
    return dict(requirements=rules, cases=cases, decisions=decisions, tests=tests), views


def export_graph(directory, graph):
    data = json.dumps(graph, ensure_ascii=False, indent=2)
    (directory / "graph.json").write_text(data + "\n", encoding="utf-8")
    with (directory / "relations.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["from", "relation", "to"])
        for key, rule in graph["requirements"].items():
            writer.writerow([key, "case", rule["case"]])
            if "parent" in rule:
                writer.writerow([key, "parent", rule["parent"]])
            for group in ("symbols", "decisions", "tests"):
                writer.writerows((key, group, item) for item in rule.get(group, []))
        for key, test in graph["tests"].items():
            writer.writerows((key, "related", item) for item in test["related"])
    page = """<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Balcony Solar · Vertragsregister</title>
<style>body{font:1rem/1.5 system-ui;max-width:70rem;margin:auto;padding:1rem;color-scheme:light dark;
background:Canvas;color:CanvasText}input{font:inherit;width:100%;padding:.5rem;box-sizing:border-box}
pre{white-space:pre-wrap;overflow-wrap:anywhere;border-top:1px solid;padding-block:1rem}</style>
<h1>Vertragsregister</h1><label for="q">ID, Titel, Symbol oder Test suchen</label>
<input id="q" type="search"><p role="status"></p><main></main>
<script>
const data = """ + data.replace("<", r"\u003c") + """;
const entries=Object.entries(data.requirements).map(([id,r])=>[id,r.title,r.rule,"Abnahme · "+r.acceptance, ...(r.manual ? [r.manual] : []),
"§"+r.section+" · "+(r.parent || "Abschnittsvertrag")+" · "+r.case+" · "+data.cases[r.case].title, ...r.decisions,
...r.symbols,
...r.tests.map(t=>[t,data.tests[t].name,...data.tests[t].related].join(" "))].join("\\n"));
const q=document.querySelector("input");
function show(){
 const rows=entries.filter(s=>s.toLowerCase().includes(q.value.toLowerCase()));
 document.querySelector("p").textContent=rows.length+" Anforderungen · Zuordnung ist kein Testnachweis";
 document.querySelector("main").replaceChildren(...rows.map(s=>{
 const e=document.createElement("pre");e.textContent=s;return e;}));
}
q.addEventListener("input",show);show();
</script></html>"""
    (directory / "index.html").write_text(page, encoding="utf-8")
