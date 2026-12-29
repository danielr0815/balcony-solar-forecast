# ADR-0031: Prüfprofile für Entwicklung, PR und Freigabe

**Anforderungen** REQ-QUA-0017 REQ-QUA-0019 REQ-QUA-0021 REQ-QUA-0025 REQ-QUA-0037 REQ-QUA-0038 REQ-QUA-0039 REQ-QUA-0040 REQ-QUA-0041 REQ-QUA-0042 REQ-QUA-0043 REQ-QUA-0044 REQ-QUA-0045 REQ-QUA-0046 REQ-QUA-0047 REQ-QUA-0048 REQ-QUA-0049 REQ-QUA-0050

Status: Akzeptiert.

## Kontext

Bei einem PR liefen Push- und PR-Validierung parallel. Zusätzlich wiederholten
der Zweigabdeckungsbericht und der Devcontainer die portable Suite. Der
Devcontainer war in den gemessenen GitHub-Läufen der längste Prüfjob.

## Entscheidung

SPEC §21 legt fest, welche Prüfprofile bei lokaler Entwicklung, PR und
Main-Push gelten. PRs prüfen den Merge mit der Basis. Neue Läufe ersetzen
ältere Läufe desselben PRs. Main-Pushes behalten ihre vollständige Prüfung,
einschließlich der Prüfung im Devcontainer. Der Release-Vorabcheck verlangt
weiter einen grünen Main-Push-Lauf für den konkreten Commit.

Bei PRs ohne Änderungen an der Entwicklerumgebung genügt im Container eine
gezielte Prüfung des Setups und der wichtigsten Einstiegspunkte. Die
regulären Linux-, Windows-, HA- und Browserprüfungen laufen weiterhin.
Anweisungs- und Zweigabdeckung stammen aus denselben Messdaten. Der
Anweisungsgrenzwert gilt unabhängig von der Zweigabdeckung. Mutationstests
laufen separat und können weiterhin den Validate-Lauf fehlschlagen lassen.

### Lokale Auswahl und Abnahme

Bei kleinen Änderungen überwiegen häufig Teststart, HA-Importe und die
globale Prüfung des Registers. L1 liest deshalb die beiden bestehenden
CSV-Tabellen, ordnet Diff-Bereiche über den Python-AST zu und bevorzugt
kurze fachliche Nachweise. Explizite Teständerungen und Regressionen aus
dem Mutationskatalog bleiben berücksichtigt. Eine Stichprobe mit bekannten
Mutationen prüft, ob die zugehörigen Regressionen tatsächlich ausgewählt
werden. Testcode darf keine anderen Testmodule importieren.

Eine statische Zuordnung erfasst dynamische Aufrufer nur teilweise. L1 darf
deshalb keine Freigabe erteilen. L2 ergänzt zurückgestellte Referenzen,
Vertragswächter und betroffene HA-Prüfungen im getrennten Prozess. L3
prüft den ganzen lokalen Stand und wertet die Anweisungen aus demselben
Lauf wie die Zweige aus. Verfügbare private Geometrietests bleiben lokal
und laufen in L3 in einem separaten Prozess. Der Freigabevertrag bleibt
bei L4. Laufzeitziele sind Hinweise, ein Testfehler bleibt ein Fehler.

### Parallele portable Suite

Die portable Suite bestimmt die Dauer von L3. Die Startkosten mehrerer
Python- und HA-Importe lohnen sich bei kurzen Einzelprüfungen kaum.
Daher verteilt pytest-xdist ausschließlich die portable Gesamtsuite.
Die Prozesse übernehmen bei Bedarf noch ausstehende Fälle voneinander.
Die Zahl der Prozesse ist begrenzt und für einen seriellen Vergleich auf
eins einstellbar. HA-Lifecycle und die optionale lokale Geometrie
behalten ihre eigenen Prozesse und Nachweise. Auch `make test` und der
portable Benchmark führen vorhandene lokale Geometrietests separat aus.

pytest-cov führt die Messdaten aller lokalen Prozesse im selben Lauf
zusammen. Eine Anweisung oder ein Zweig zählt genau einmal, auch wenn
mehrere Prozesse dieselbe Stelle ausführen. Der Controller vergleicht die
Testlisten und kontrolliert vollständige Einzelberichte, Prozessabschlüsse
und Coverage-Rückmeldungen. Nach der Zusammenführung müssen die gemessenen
Kontexte genau die Prozesse dieses Laufs belegen. Damit fällt auch ein nach
der Rückmeldung verlorener Beitrag auf. Ohne diese Belege ist das Ergebnis ungültig.
Der serielle Referenzlauf prüft bei Änderungen am Runner die Gleichheit
der Testknoten und der konkreten Zeilen- und Zweigmengen pro Datei.

Die Vertragswächter reduzieren wiederholte Such- und Dateiarbeit innerhalb
einer Prüfung. Jeder Aufruf liest die aktuellen Quellen erneut. Ausschließlich
`make test-contract` darf lokal aus dem Python-Syntaxbaum gewonnene Namen
als JSON wiederverwenden. Der Schlüssel berücksichtigt Inhalt, Suchmodus,
Python-Version und Prüfcode. Eine Änderung, ein fehlender oder beschädigter
Eintrag erfordert eine neue Analyse. Der Runner speichert keine bestandenen
Prüfungen im Index. Direkte Registerprüfung, Feature-Abnahme, PR und CI
bauen die Namenslisten vollständig neu auf.

### Beschleunigung und Zeitvergleich in Validate

Ein einziger CLI-Aufruf baut und startet den Container. BuildKit kann
für das kurze Profil Layer eines geprüften Main-Builds importieren.
Dadurch entfällt ein separat veröffentlichtes Image. Bei unklarem
Prüfumfang bleibt der volle Aufbau maßgeblich. Der uv-Cache liegt neben
der virtuellen Umgebung im gleichen Mount, weil Hardlinks zwischen
Container-Dateisystem und eingebundenem Workspace scheitern können.

Bis zu vier Mutationen laufen gleichzeitig in getrennten Verzeichnissen. Eine frühere
Laufzeitreihe ordnet lange Fälle zuerst ein und begrenzt so die Wartezeit
auf den letzten Fall. Der Chromium-Test verwendet eine separate Browseruhr
für die Bestätigungsfrist. Die übrigen Interaktionen behalten ihre Timer.
Mypy darf die reguläre Analyse wiederverwenden. Der Abgleich mit den
akzeptierten Altdiagnosen prüft die überlappenden Kernmodule erneut
ohne Fehlerunterdrückung sowie zusätzliche HA-Grenzen. Der Recorder
wird in portablen Tests erst für die betroffenen Fälle geladen.

Ein nachgeschalteter Workflow liest die Metadaten abgeschlossener
Validate-Versuche mit Leserechten und verwendet den Code des Standardbranches.
Er lädt keine PR-Artefakte. Vergleichbare Erstversuche werden nach Ereignis,
Profil und ausgeführten beziehungsweise übersprungenen Jobs getrennt.
Das begrenzt Verzerrungen durch Wiederholungen und unterschiedliche
Prüfumfänge. Runnerauslastung und Cachetreffer können dennoch abweichen.

## Alternativen und Folgen

Die volle Suite in jedem Container-PR hätte eine dritte Ausführung unter
vergleichbaren Bedingungen beibehalten. Ein generelles Auslassen der
Containerprüfung würde Fehler im Container erst später sichtbar machen.
Die gezielte Prüfung deckt den Installationspfad ab. Fehler, die ausschließlich
bei weiteren Tests im Container auftreten, können bis zur vollen Prüfung
auf main unentdeckt bleiben. Auch bei einem Cachetreffer fallen Transfer und Einrichtung an.

## Implementierung und Nachweise

- [Validate-Workflow](../../.github/workflows/validate.yml) mit PR-Auslösern,
  Container-Prüfumfang und parallelen Mutationstests.
- [Coverage-Gate](../../scripts/check_statement_coverage.py) und
  [Grenzwerttest](../../tests/test_review_tooling_guards.py) mit
  `test_portable_ci_actually_invokes_the_coverage_gate`.
- [Makefile](../../Makefile) und [lokale Auswahl](../../scripts/test_selection.py)
  mit `select`, [Test der Auswahl](../../tests/test_impact.py) mit
  `test_every_mutation_selects_its_own_regression`.
- [PR-Prüfung](../../scripts/check_pr.py) mit `run_profile` und
  [Zeitmessung](../../scripts/test_timing.py) mit `Timing`.
- [Parallelbetrieb](../../scripts/test_timing.py) mit `ParallelTiming` und
  [Gegenproben für fehlende Ergebnisse](../../tests/test_timing.py).
- [Registerprüfung](../../scripts/check_traceability.py) mit `check` und
  [SPEC-Prüfungen](../../tests/test_spec_integrity.py) für aktuelle Quellen.
- [Prognoseszenarien](../../tests/core/test_forecast_scenarios.py) und
  [Mutationskatalog](../../scripts/mutation_smoke.py).
- [Container- und Workflowtests](../../tests/test_ci_profiles.py) sowie
  [Zeitbericht](../../scripts/ci_history.py) mit `build_report` und
  [Vergleichstests](../../tests/test_ci_history.py).
