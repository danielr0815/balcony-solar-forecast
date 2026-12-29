# AGENTS.md — Einstieg für Coding-Agenten

Home-Assistant-**Custom-Integration** (HACS, Domain `balcony_solar_forecast`),
kein PyPI-Paket: HA lädt den Code aus `custom_components/`. Reiner Python-Code,
keine Runtime-Dependencies (`requirements: []` im Manifest), stdlib-only im Kern.

**Verbindlich lesen:** [CLAUDE.md](CLAUDE.md) (10 harte Regeln) und vor größeren
Änderungen [docs/project-knowledge/](docs/project-knowledge/) (00 = Index/Einstieg,
07 = Entwicklung/Tests/Release). Der Vertrag fürs Verhalten ist
[docs/SPEC.md](docs/SPEC.md) (deutsch) — jede Verhaltensänderung zieht sie im
selben PR nach.

**Spec Driven Development (§1.3).** Bei Verhaltensänderungen vor der Umsetzung
die betroffenen REQ-IDs und prüfbaren Abnahmekriterien festhalten. Neue oder
geänderte Entscheidungen zu Architektur, Schnittstellen, Prognosemodellen
oder Mess- und Lerndaten im selben PR als ADR dokumentieren. SPEC, Code, ADR
und Tests über das Vertragsregister verbinden. Im PR die REQ- und ADR-IDs
nennen oder erläutern, weshalb keine Anpassung erforderlich ist.

## Lokaler Live-Zugriff

Für angefragte Home-Assistant-Live-Analysen den **Playwright-MCP-Server**
(`mcp__playwright__browser_*`) und dessen lokale Browserinstanz verwenden.
Zuerst vorhandene Tabs prüfen; eine leere CUA-Browserliste sagt nichts über
Playwright aus. Der Benutzer meldet sich bei Bedarf manuell im Browser an.
Keine Passwörter, Tokens oder Browser-Sitzungsdaten in Notizen speichern.
Lokale Verbindungsdetails stehen, sofern vorhanden, in
`.ha-dev/live-access.md` (Git-ignoriert). Nur die für die beauftragte Analyse
benötigten Daten lesen; Live-Konfigurationsänderungen sind ein eigener Auftrag.

Einrichtung und Fehlerbehebung: [docs/PLAYWRIGHT-MCP.md](docs/PLAYWRIGHT-MCP.md).
Im Devcontainer ist der Server über `.codex/config.toml` projektlokal registriert;
`scripts/playwright-mcp.sh` startet einen sichtbaren Browser auf dem VM-Desktop.
Bei fehlenden Tools zuerst `codex mcp list` und den dokumentierten Neustart prüfen.
Eine konfigurierte Verbindung ist noch kein erfolgreicher Browser-/HA-Login-Test.

Live-Softwareupdates erfolgen aus einem regulären Release: Branch/PR, grüne
Prüfungen, Merge, synchroner Versionsstand und Tag/Release, danach Installation
über HACS und Live-Verifikation. Keine direkten Patches installierter
Python-Dateien als Ersatz für diesen Ablauf. Anlagen-Konfigurationsänderungen
sind davon getrennt und benötigen keinen Software-Release.

## Projektstruktur

- `custom_components/balcony_solar_forecast/core/` — reiner Rechenkern ohne
  HA-Imports (Physik, Lerner, Scoreboard, Quantile). Läuft überall (auch Windows).
- `custom_components/balcony_solar_forecast/` (Rest) — HA-Schicht: Coordinator,
  Config Flow, Entities, Services, zwei gebündelte Lovelace-Karten.
- `tests/` — HA-Layer-Tests (gegen Fakes); `tests/core/` — reine Kern-Tests;
  `tests/harness/` — Node-Runtime-Harness für die Power-Card (skippt ohne node).
- `tests/test_spec_integrity.py` — der maschinelle SPEC-Vertrag (siehe unten).

## Setup (einmalig)

```bash
uv sync --locked --group dev        # erzeugt .venv aus uv.lock (einzige Wahrheit,
                           # auch in CI); installiert Python 3.14 bei Bedarf
```

Alternativen: `make install` (dünne Hülle um uv), Devcontainer
(`.devcontainer/` — postCreateCommand macht dasselbe, inkl. Node-Feature für
den JS-Harness), oder `scripts/setup-env.sh` / `scripts/setup-env.ps1`
(installieren uv, falls fehlend). Python-Version steht in `.python-version`.

## Tests

```bash
uv run --no-sync pytest tests -p no:homeassistant        # portable Suite
uv run --no-sync pytest tests/core -p no:homeassistant   # nur der HA-freie Kern
```

**`-p no:homeassistant` ist Pflicht**, überall (Makefile, CI, Devcontainer):
das PHACC-Plugin (pytest-homeassistant-custom-component) zieht autouse-Fixtures
mit `asyncio.get_event_loop()` (wirft ab Python 3.12 für sync-Tests) und
POSIX-only `fcntl` — kein Test benutzt es, es würde die Suite nur brechen.
`pytest-asyncio` ist eine direkte Dev-Abhängigkeit und führt die asynchronen Tests aus.
Kein zweites `-q` auf der Kommandozeile: `pyproject.toml` setzt bereits
`addopts = "-q"`, ein weiteres verschluckt die Ergebniszeile.

Während der Umsetzung L0 `make test-focus TESTS=tests/test_…py` oder L1
`make test-change` verwenden. Bei Bedarf `REQ=…`, `FEATURE=…`, `BASE=…` oder
`EXPLAIN=1` setzen. Eingeschränkte Ergebnisse ausweisen und den Folgelauf
beachten. Nach Abschluss des Features `make test-impact`, vor dem PR einmal
`make test-pr` auf dem stabilen Gesamtstand ausführen. Gleiche Nachweise nur
bei identischen Eingaben und identischer Umgebung wiederverwenden.
Gemeinsame Fakes und Fixtures nach `tests/helpers/` auslagern. L1 ersetzt
keine Abnahme. Umfassende Prüfungen gehören zum stabilen Stand.

`make test` und die portable Suite in `make test-pr` nutzen standardmäßig
bis zu vier pytest-xdist-Prozesse. Bei Änderungen am Runner die serielle
Referenz mit `BSF_TEST_WORKERS=1` gegen die parallele Ausführung prüfen.
Testfälle, Ergebnisse und Mengen der Zeilen und Zweige müssen übereinstimmen.

Der `tests`-Job der CI erzwingt **95 % Anweisungsabdeckung** und
installiert Node 22 per `actions/setup-node`, damit der JS-Harness
(`tests/harness/`) garantiert läuft statt still zu skippen.

Die echte HA-Lifecycle-Suite läuft separat unter Linux ohne die Unit-Shims:

```bash
uv run --no-sync pytest --confcutdir=tests/integration tests/integration -p no:homeassistant
```

## Lint, Typen (vor jedem Push)

```bash
uv run --no-sync ruff check .     # bzw. `uv run --no-sync ruff check --fix .` zum Anwenden
uv run --no-sync mypy             # Baseline: prüft core/, siehe [tool.mypy]
```

- **`ruff format` ist VERBOTEN** — der Code ist absichtlich handformatiert
  (alignierte Argumente, bewusste Zeilenumbrüche, `E501` aus). Kein
  Formatter in pre-commit, CI oder Editor (format-on-save ist in
  `.vscode/settings.json` explizit aus). Nur die Zeilen anfassen, die die
  eigene Änderung braucht.
- Dev-Versionen sind **Mindestversionen** (`>=`) in pyproject
  `[dependency-groups]`; die exakten stehen im `uv.lock` — Updates via
  Dependabot oder `uv lock --upgrade` (im PR prüfen). Auch `homeassistant`
  steht direkt in der Dev-Gruppe. Für das Mindestprofil installiert der
  CI-Job `tests-ha-min` nach dem Lock-Sync die in `hacs.json` angegebene
  HA-Mindestversion.
- Reguläres mypy bewacht die sauberen Kernmodule. Zusätzlich prüft
  `uv run --no-sync python scripts/check_mypy_baseline.py` den gesamten Kern
  und kritische HA-Grenzen ohne Modulunterdrückung gegen explizite Altfehler.
  Neue Fehler sowie erledigte, nicht entfernte Baseline-Einträge scheitern.
  `scripts/check_core_imports.py` erzwingt die HA-/stdlib-Grenze.
- Optional: `pre-commit install` — der Hook (`.pre-commit-config.yaml`,
  nur `ruff-check --fix`) spiegelt die im Lockfile fixierte ruff-Version.

## Versionierung (CI-Gates, nicht brechen!)

Version steht an **drei Stellen**, die immer gleich sein müssen:

- `custom_components/balcony_solar_forecast/manifest.json` → `version`
- `pyproject.toml` → `[project] version`
- `custom_components/balcony_solar_forecast/const.py` → `INTEGRATION_VERSION`

Die CI bricht bei Drift. Der Release-Preflight prüft den exakten Main-Commit
und seinen grünen Validate-Lauf, bevor Tag und Release entstehen.
Version nur im Release-PR anfassen (HACS liefert den Zipball des Tags aus).

**CI-Härtung:** alle Workflow-Actions sind per **Commit-SHA gepinnt** (der
Versionskommentar steht dahinter, Dependabot zieht die SHAs hoch), Top-Level
gilt `permissions: contents: read`. `hacs.json` pinnt die HA-Mindestversion
**2026.3.0**, gegen die der Job `tests-ha-min` die volle Suite fährt — den
Floor nur bewusst anheben, nie ohne Gegenprobe senken.

**SPEC-Vertrag:** `tests/test_spec_integrity.py` (läuft in der normalen Suite,
bricht den Build) erzwingt: `SPEC §…`-Zitate im Code müssen auflösen, jede
Aktion aus `services.yaml` und jedes `site`-Config-Feld aus `const.py` muss in
der SPEC stehen, der §1.2-Wegweiser muss vollständig sein, und der
Kopfstempel „Gilt für Version" muss zu `INTEGRATION_VERSION` passen. Dazu der
advisory `spec-reminder`-CI-Job bei PRs.

## Konventionen

- Kommentare dokumentieren das **Warum** (Vorfall/Review, der eine Logik
  motiviert hat) — bitte so weiterführen. Belege mit Datei +
  Funktions-/Konstantenname, **nie mit Zeilennummern**.
- Kleine, fokussierte Änderungen; jede Änderung mit Test, der sie beweist
  (Bugfix: semantischer Parent-RED; Refactoring: Äquivalenz; Testnachrüstung:
  Wirksamkeitsnachweis für vorhandenen Vertrag — CLAUDE.md Regel 6).
- Voller Workflow: [CONTRIBUTING.md](CONTRIBUTING.md).

## Release-Abschluss

Nach jedem verifizierten Release den lokalen Stand synchronisieren und
als letzten Schritt die [lokale Bereinigung](docs/project-knowledge/07-entwicklung-tests-release.md#release-cleanup)
durchführen. Auch abgeschlossene Test-Worktrees mit lokalen Änderungen
prüfen. Nachweislich entbehrliche Testkopien ohne Sicherung entfernen.
Private Daten und benötigte Nachweise erhalten, vorhandene geprüfte Kopien
nutzen und nur fehlende schützenswerte Inhalte sichern. Bei Zweifel den
Worktree behalten.
Freigegebenen Platz und zurückgestellte Kandidaten im Release-Protokoll nennen.
