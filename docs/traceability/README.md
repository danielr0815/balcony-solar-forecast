# Vom Vertrag zum Test und zurück

Das [Register](../requirements/README.md) ordnet die Regeln nach Fachgebiet und Anwendungsfall. Die [SPEC](../SPEC.md) zeigt alle Kapitel mit aufklappbaren Regeln und Abnahmekriterien. Die [Architekturentscheidungen](../adr/README.md) erklären die Gründe. Ein [wiederverwendbarer Projektauftrag](../REQUIREMENTS-PROMPT.md) beschreibt das Verfahren für andere Projekte.

## Suchen und prüfen

```sh
uv run --no-sync python scripts/check_traceability.py --export .codex-artifacts/trace
uv run --no-sync pytest tests/test_traceability.py tests/test_trace_ids.py tests/test_spec_integrity.py -p no:homeassistant
```

Im Zielordner öffnet `index.html` die Offline-Suche. Suche etwa nach
`REQ-LRN-0028` oder `SamplingBasis.recorder_samples`. Die Fundstelle zeigt die
Anforderung, ihr Kriterium, den Anwendungsfall, zugehörige Entscheidungen
und Testnamen. Für pytest bei Klassen den Punkt zwischen Klasse und Methode
durch `::` ersetzen. `graph.json` enthält die vollständigen Datensätze,
`relations.csv` die einzelnen Kanten und `matrix.csv` die bisherige
Abschnittssicht. Abschnittsnummern beim Tabellenimport als Text lesen.

Für die umgekehrte Richtung direkt in [symbols.csv](symbols.csv) nach
Pfad und Symbol oder in [bindings.csv](bindings.csv) nach Test-ID oder
Testname suchen. Eine REQ-ID führt von dort zu ihrem Fachkatalog sowie
zu allen betroffenen ADRs. Diese Tabellen sind die Rückverweise aus Code
und Tests. In Produktdateien sind keine generierten Kommentarblöcke nötig.

## Eine Änderung einpflegen

1. Im [Fachkatalog](../requirements/) die passende Regel präzisieren oder eine
   neue Regel nach dem bestehenden Muster anlegen. Titel, Muss-Satz, Abnahme
   und Bezug stehen jeweils auf einer Zeile. Der HTML-Anker entspricht der
   kleingeschriebenen Kennung. Beispielhaft verknüpft `REQ-LRN-0028` die
   Wiederanlaufgrenze mit §9.4 und `UC-0009`. Die Detailbeschreibung steht
   im [Lernkapitel](../requirements/details/09.md). Änderungen an beiden
   Darstellungen gemeinsam prüfen. Neue Abläufe im [Anwendungsfallkatalog](../requirements/USE-CASES.md) beschreiben.
2. Pro Fachgebiet die nächste freie vierstellige REQ-Nummer vergeben.
   UC und ADR zählen jeweils global vierstellig, TEST fünfstellig.
   Jede neue Kennung in [ids.txt](../requirements/ids.txt) ergänzen.
   Bei Verschiebung und Umbenennung bleibt die ID erhalten. Beim Entfall
   hinter der bisherigen ID ein Leerzeichen und den Grund oder Nachfolger
   ergänzen. Einträge niemals entfernen oder neu vergeben. Im Review den
   Registerdiff prüfen, da ein lokaler Check die Vorgeschichte nicht kennt.
3. [sections.json](sections.json) führt pro Abschnitt eine eigene stabile
   REQ-ID, einen Anwendungsfall, Kurzvertrag, Einstiegspunkte, ADR-Nummern
   und bekannte Grenzen je Abschnitt. Für ein neues Symbol dort den Pfad
   mit `::Klasse.Methode` oder `::Funktion` ergänzen. In [symbols.csv](symbols.csv)
   die zutreffenden REQ-IDs mit Leerzeichen trennen. Dokumente, Daten und
   Konfigurationen können als ganze Dateien verknüpft werden.
4. Eine Entscheidung erhält eine eigene Datei mit Titel, Status und genau einer
   Zeile `**Anforderungen** REQ-…`. Die verknüpften Abschnitte müssen mit
   dem Abschnittsindex übereinstimmen. Nummerierte Verweise in Entscheidung
   und datiertem Implementierungsstand werden zusätzlich geprüft.
5. In [bindings.csv](bindings.csv) pro öffentlicher Testdefinition eine
   Zeile mit stabiler ID, vollständigem Testnamen, Anforderungen, optionalen
   verwandten TEST-IDs und optionalen Abschnittsankern pflegen. Mehrfachwerte
   sind leerzeichengetrennt. Bei Kommas den CSV-Wert in Anführungszeichen
   setzen. `TEST-00002` verweist beispielsweise auf den Regressionstest
   `TEST-00239`. Ein Anker belegt einen gezielt geprüften Teilaspekt
   des Abschnitts. Eine andere Zuordnung kann allein fachlichen Bezug
   ausdrücken. Mindestens eine Einzelregel muss zur konkreten Erwartung
   passen. Ein Abschnittsvertrag darf nur ergänzenden Kontext liefern.
   Fehlt die passende Einzelregel, zuerst die geltende Zusage und ein
   beobachtbares Kriterium im Fachkatalog ergänzen. Mutationen und zugehörige
   Regressionstests müssen mindestens eine Einzelregel gemeinsam haben.
   Die verknüpfte Testdefinition muss dem in `mutation_smoke.py` angegebenen
   pytest-Ziel entsprechen. Parameter eines Falls teilen sich die Test-ID.
6. `uv run --no-sync python scripts/check_traceability.py --write` erzeugt
   die Gesamtfassung, den Registerindex und [tests.csv](tests.csv).
   Im Kopf der SPEC bleibt der Versionsstempel redaktionell gepflegt.
   Danach die schreibfreien Prüfungen oben ausführen. Die portable Suite
   prüft die Aktualität über `test_repository_traceability`.

## Grenzen der Nachweise

Die Zahl der Zuordnungen misst weder bestandene Tests noch die Abdeckung
aller Grenzfälle. Prüfe bei jeder Änderung die Assertions gegen die erwartete
Wirkung. Ein Test kann einen Teilaspekt einer Regel prüfen. Parameterfälle
teilen sich eine Kennung. Für einen Wirksamkeitsnachweis eignen sich unabhängige
Referenzwerte, Grenzfälle und gezielte semantische Mutationen.

Die Prüfung verlangt für jede automatisierbare Einzelregel einen Testbezug.
Drei Abnahmen erfolgen außerhalb der automatisierten Suite. REQ-QUA-0004
betrifft die fachliche Prüfung des PR-Diffs, REQ-QUA-0012 die Messung am
klaren Tag und REQ-UNC-0012 das Verhalten eines externen Verbrauchers.
Der erzeugte Index benennt diese Prüfwege. Anlagenspezifische lokale
Ergänzungen fließen nicht in das öffentliche Register ein.

## Was die Prüfung erkennt

Der Python-AST erfasst in allen Python-Dateien unter `tests/` einschließlich
der HA-Integrationstests synchrone und asynchrone Definitionen mit Präfix
`test` auf Modul- und Klassenebene. Parameterfälle erben den Eintrag ihrer
Definition. Dynamisch erzeugte Tests, importierte Aliasse und die Auswahl
durch pytest-Marker lassen sich daraus nicht ableiten.

Für JavaScript gelten die Schreibweisen des Projekts. Der Prüfer erkennt
Funktionen auf oberster Ebene und Klassenmethoden mit zwei Leerzeichen
Einrückung. Im Node-Harness dienen benannte `test`- und `check`-Aufrufe,
Szenarionummern und die Auswahl über Befehlsargumente als Schlüssel.
Parametervorlagen zählen einmal. Die Browserprüfung nutzt die benannten
Prüffunktionen, der Mutationslauf die Namen der `Mutation`-Fälle.
Lineare Programme ohne benannte Fälle, das DOM-Hilfsmodul und PowerShell-
Smoketests werden pro Datei geführt. Bei neuen Schreibweisen oder
Testformaten den Scanner und ein Gegenbeispiel gemeinsam ergänzen.

Die Prüfung kontrolliert Verweise in beide Richtungen. Sie kann weder
erkennen, ob die Zuordnung inhaltlich weiterhin stimmt, noch ob ein Test
ausgeführt wurde, bestand oder einen bestimmten Fehler aufdeckt. Dafür
braucht es Review, Laufprotokolle und je nach Änderung eine unabhängige
Referenz, einen Fehlernachweis am Vorgänger oder eine semantische Mutation.
Der Index listet ausgewählte Einstiegspunkte. Er ersetzt keine Suche nach
weiteren Aufrufern oder eine Prüfung der Wirksamkeit einzelner Assertions.
