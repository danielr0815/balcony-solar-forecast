# Arbeitsanweisung für KI-gestützte Sessions

Kurzfassung der Regeln, die in diesem Repo wirklich tragen. Ausführlich:
**[docs/SPEC.md](docs/SPEC.md)** (der Vertrag, deutsch),
**[CONTRIBUTING.md](CONTRIBUTING.md)** (Setup, Stil, Release) und
**[docs/project-knowledge/](docs/project-knowledge/)** (Architektur, Physik,
Lernschichten, HA-Oberfläche, Runbook, Forensik, Entwicklung).

`balcony_solar_forecast` ist eine HA-Custom-Integration (HACS), die aus den
**Rohstrahlungskomponenten** von Open-Meteo lokal eine 15-Minuten-PV-Prognose je
Modulebene rechnet und sich an den gemessenen Ist-Werten selbst korrigiert.
Reine Standardbibliothek: `manifest.json` führt `requirements: []`, kein
numpy/pandas/pvlib.

## Harte Regeln

1. **Wahrheitsquelle ist der Code.** Aussagen über Verhalten, Konstanten,
   Feldnamen, Services oder Sensoren am aktuellen Stand nachprüfen. Belege mit
   Datei + Funktions-/Konstantenname, **nie mit Zeilennummern** (die veralten
   sofort). Lieber „nicht modelliert / offen" schreiben als plausibel klingen.
2. **`core/` ist HA-frei.** `custom_components/balcony_solar_forecast/core/`
   importiert nichts aus `homeassistant`, und `const.py` bleibt ebenfalls
   HA-frei (core importiert daraus). Einzige dokumentierte Ausnahme:
   `core/openmeteo_backfill.py` fasst Netzwerk an — mit **lazy** `aiohttp`-Import
   und injizierter Session, weiterhin ohne HA-Import. Neue Mathematik gehört in
   `core/`, neuer HA-Glue eine Ebene darüber.
3. **`docs/SPEC.md` ist der Vertrag — und eine reine Ist-Spec.** Sie
   beschreibt ausschließlich das Verhalten der aktuellen Version; Historie und
   Herleitung liegen in `docs/HISTORIE.md`. Jede Verhaltensänderung zieht die
   SPEC im **selben PR** nach, thematisch einsortiert (§1.3 „Änderungsregeln“).
   Vor Umsetzung REQ-IDs und Abnahmekriterien festhalten. Neue oder geänderte
   Entscheidungen zu Architektur, Schnittstellen, Prognosemodellen, Mess- oder
   Lerndaten im selben PR in einer ADR begründen. ADR, Code und Tests über die
   REQ-IDs verknüpfen.
   **Abschnittsnummern sind append-only** — der Code zitiert sie hundertfach als
   `SPEC §x.y`. Der Kopfstempel „Gilt für Version" wird beim Release mitgezogen.
   `tests/test_spec_integrity.py` erzwingt das maschinell: Zitate müssen
   auflösen, jede Aktion aus `services.yaml` und jedes `site`-Config-Feld aus
   `const.py` muss in der SPEC vorkommen, jeder Top-Level-Abschnitt im
   Wegweiser (§1.2) stehen, und der Versionsstempel muss zu
   `INTEGRATION_VERSION` passen.
4. **Version an drei Stellen, synchron, VOR dem Tag:**
   `custom_components/balcony_solar_forecast/manifest.json` (`version`),
   `pyproject.toml` (`[project] version`),
   `custom_components/balcony_solar_forecast/const.py` (`INTEGRATION_VERSION`).
   CI prüft die drei gegeneinander, der Release-Guard zusätzlich gegen den
   angeforderten Versionswert, SPEC-Stempel, Changelog und grünen Main-Commit.
   Erst danach erzeugt der Release-Workflow Tag und Release. HACS liefert den Zipball des Tags aus — ein Bump nach dem Tag wirkt
   nicht. Version nur im Release-PR anfassen.
5. **Tests und Lint**

   In der Entwicklung `make test-focus TESTS=…` oder `make test-change` nutzen.
   Nach dem Feature folgt `make test-impact`. Vor dem PR einmal `make test-pr`
   am stabilen Stand ausführen. Bei eingeschränkter Auswahl den angezeigten
   Folgelauf beachten. Die Prüfstufen stehen in SPEC §21 und ADR-0031.

   ```
   uv run pytest tests --ignore=tests/integration -p no:homeassistant     # überall (Windows/POSIX), via make: `make test`
   uv run ruff check .                         # via make: `make lint`
   ```
   Setup: `uv sync --locked --group dev` (bzw. `make install`; uv installiert Python
   3.14 selbst, exakte Tool-Versionen stehen im `uv.lock`).
   `-p no:homeassistant` ist Pflicht: das PHACC-Plugin zieht POSIX-only `fcntl`
   und autouse-Fixtures, die unter Python ≥ 3.12 werfen. Die separate echte
   HA-Lifecycle-Suite läuft ebenfalls ohne PHACC: `uv run pytest
   --confcutdir=tests/integration tests/integration -p no:homeassistant`.
   `pyproject.toml` setzt bereits `addopts = "-q"`; **kein zweites `-q`** auf der
   Kommandozeile, sonst verschluckt pytest die Ergebniszeile. `ruff format` ist
   verboten (der Code ist absichtlich handformatiert, `E501` ist aus).
6. **Tests brauchen einen benannten Zweck und eine unabhängige Erwartung.**
   Bugfix-Tests müssen den alten Fehler semantisch nachweisen: auf einem
   Parent-Worktree nur die neuen Tests ausführen und den RED-Beleg festhalten;
   ein Importfehler oder eine neue Signatur genügt nicht. Feature-Tests prüfen
   den neuen Vertrag samt ungültigen Eingaben und relevanten Grenzen.
   Charakterisierungs- und zusätzliche Regressionstests dürfen bereits vorher
   bestehen: Ihr Mehrwert ist ein bisher ungesicherter Vertrag, eine unabhängige
   Referenz oder eine nachweisbar erkannte semantische Mutation. Bei
   verhaltensneutralen Refactorings Gleichheit mit der alten Implementierung
   über repräsentative und geseedete Eingaben zeigen. Keine Tests nur für eine
   Coverage-Zahl und keine Erwartung durch denselben Produktionsalgorithmus
   berechnen. Gemeinsame Fakes gehören nach `tests/helpers/`.
7. **Optionale Config-Felder nur-wenn-gesetzt serialisieren.** Ein neues
   optionales Feld erscheint in `to_dict()` nur, wenn es gesetzt ist — eine
   Alt-Config muss nach dem Upgrade **byte-identisch** dasselbe Dict ergeben,
   sonst kippt der Config-Fingerprint und setzt ohne fachlichen Grund
   Lernzustand zurück. Spiegelbildlich im Fingerprint
   (`coordinator._config_fingerprint`): nur-wenn-gesetzt anhängen, Werte runden,
   Sentinels kollisionsfrei wählen. **Ein Feld, das die RAW-Kurve verändert,
   MUSS in den Fingerprint** (Feldliste + Fingerprint-Spalte: SPEC §7.6).
   Store-Migrationen sind additiv: der äußere Store-Envelope bleibt für immer
   Version 1, migriert wird die innere `schema_version`, alte Schlüssel gehen
   byte-treu durch. Eine Migration, die Lernzustand verwirft, ist ein
   kritischer Fehler.
8. **RAW ist die Lern-Wahrheit.** Jede Lernschicht trainiert gegen genau die
   Kurve, auf die sie angewandt wird: Shademap gegen die ungegatete, unclamped
   Physik-Referenz (`beam_poa_ungated`), Day-Ahead-Bias gegen slow_only
   (Shademap ohne Bias), Intraday-Skalar gegen slow_only × θ, Quantile gegen die
   issued-corrected Kurve. Wer die Schichtung bricht, baut eine
   Doppelkorrektur — die häufigste Fehlerklasse dieses Projekts, sichtbar als
   Übertreibung am Morgen. Ein besserer statischer Prior schlägt immer einen
   kompensierenden Lerner: alle Lerner sind geclamped und sättigen am Rand.
9. **DC/AC-Basis immer explizit nennen.** Gemessen ist nur die DC-Leistung je
   Port; **DC** ist die Lern- und Scoreboard-Wahrheit, **AC** der Standard der
   betreiberseitigen Haupt-Sensoren. Dazwischen liegen rund 8 % — jeder
   Vergleich ohne genannte Basis produziert ein Einheiten-Artefakt.
10. **Azimut: 0 = Nord, im Uhrzeigersinn** (90 = Ost, 180 = Süd, 270 = West) —
    durchgängig für Sonnenazimut, Ebenen und Horizontzeilen. Im Kern gibt es
    keine Umrechnung; Fremdquellen mit 0 = Süd (Open-Meteo-GTI, PVGIS) müssen
    von Hand gedreht werden.

## Vor dem PR

`ruff check` sauber, volle Suite grün, CHANGELOG-Eintrag unter `[Unreleased]`,
SPEC und ADR geprüft, REQ- und ADR-IDs im PR angegeben oder den fehlenden
Änderungsbedarf begründet — Checkliste in
[.github/pull_request_template.md](.github/pull_request_template.md).

## Live-Zustände sind nicht aus dem Repo belegbar

Gelernte θ-Werte, Shademap-Bins, Quantil-Füllstände, das Scoreboard, die
tatsächlich konfigurierte Geometrie, aktive Kill-Switches, Degradationsstatus:
verbindlich ist der **Diagnostics-Download des Config-Entries**, ergänzend die
Aktionen `dump_shademap`, `get_issued_forecast`, `get_forecast` und die
Attribute des Day-Ahead-Bias-Sensors. Quelle und Datum immer mitnennen; jede
Zahl aus einer älteren Analyse ist eine Momentaufnahme, kein heutiger Zustand.

## Release-Abschluss

Nach jedem verifizierten Release den lokalen Stand synchronisieren und
als letzten Schritt die [lokale Bereinigung](docs/project-knowledge/07-entwicklung-tests-release.md#release-cleanup)
durchführen. Auch abgeschlossene Test-Worktrees mit lokalen Änderungen
prüfen. Nachweislich entbehrliche Testkopien ohne Sicherung entfernen.
Private Daten und benötigte Nachweise erhalten, vorhandene geprüfte Kopien
nutzen und nur fehlende schützenswerte Inhalte sichern. Bei Zweifel den
Worktree behalten.
Freigegebenen Platz und zurückgestellte Kandidaten im Release-Protokoll nennen.
