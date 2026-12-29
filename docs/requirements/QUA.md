# QUA · Qualität

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-qua-0001"></a>
### REQ-QUA-0001 · Geltender Vertrag

Die SPEC muss das geltende Verhalten mit dauerhaft zitierbaren Abschnitten beschreiben.

**Abnahme** Ändert ein PR einen dokumentierten Grenzwert, stimmt die Aussage im weiterhin unter seiner bisherigen Nummer erreichbaren Abschnitt mit dem neuen Implementierungswert überein.

**Bezug** §1 · UC-0018

<a id="req-qua-0002"></a>
### REQ-QUA-0002 · Aktuelles Verhalten

Die Ist-Spezifikation muss ausschließlich Aussagen zum geltenden Vertragsstand enthalten.

**Abnahme** Aus dem Vertrag entfallenes Verhalten steht nur noch in der Historie und die historische Übergangstabelle erhält seinen alten Verweis.

**Bezug** §1.1 · UC-0018

<a id="req-qua-0003"></a>
### REQ-QUA-0003 · Vollständiger Wegweiser

Der Wegweiser muss jeden nummerierten Hauptabschnitt als maßgeblichen Abschnitt aufführen.

**Abnahme** Ein neuer Hauptabschnitt ohne Zeile im Wegweiser lässt dessen Vollständigkeitsprüfung fehlschlagen.

**Bezug** §1.2 · UC-0018

<a id="req-qua-0004"></a>
### REQ-QUA-0004 · Änderung im selben PR

Jede Änderung des geltenden Verhaltens muss vor der Implementierung anhand der betroffenen Anforderungen und Abnahmekriterien beschrieben werden und den zuständigen SPEC-Abschnitt im selben PR aktualisieren. Eine neue oder geänderte fachlich relevante Architekturentscheidung braucht im selben PR eine verknüpfte ADR. Der PR begründet fehlenden Änderungsbedarf.

**Abnahme** Der Diff einer Grenzwertänderung aktualisiert den zuständigen SPEC-Abschnitt. Das Review findet bei einer neuen Mess- oder Lernentscheidung die verknüpfte ADR mit Alternativen und Folgen sowie die zugehörigen REQ- und TEST-IDs.

**Bezug** §1.3 · UC-0018

<a id="req-qua-0005"></a>
### REQ-QUA-0005 · Stabile Abschnittsnummern

Die SPEC muss bestehende Abschnittsnummern dauerhaft mit ihrem Thema belegt halten.

**Abnahme** Nach Ergänzung eines Unterabschnitts behalten alle bisherigen Abschnitte ihre Nummer und neue Nummern werden am Ende des zuständigen Themas vergeben.

**Bezug** §1.3 · UC-0018

<a id="req-qua-0006"></a>
### REQ-QUA-0006 · Auflösbare SPEC-Zitate

Die maschinelle SPEC-Prüfung muss jedes erkannte Abschnittszitat gegen eine bestehende Überschrift prüfen.

**Abnahme** Ein erkanntes Zitat einer fehlenden Abschnittsnummer erzeugt einen Prüffehler.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0007"></a>
### REQ-QUA-0007 · Dokumentierte Aktionen

Jede Aktion aus services.yaml muss in der SPEC benannt sein.

**Abnahme** Eine neu deklarierte dort fehlende Aktion lässt die Inventarprüfung fehlschlagen.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0008"></a>
### REQ-QUA-0008 · Dokumentierte Felder

Jedes öffentliche Site-Feld muss in der SPEC benannt sein.

**Abnahme** Fehlt ein öffentliches Site-Feld in der SPEC, scheitert die Feldprüfung.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0009"></a>
### REQ-QUA-0009 · Dokumentierte Reparaturmeldungen

Jede ISSUE-ID muss in der SPEC benannt sein.

**Abnahme** Fehlt eine ISSUE-ID in der SPEC, scheitert die Inventarprüfung.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0010"></a>
### REQ-QUA-0010 · Auflösbare Dokumentpfade

Jeder geprüfte docs-Pfad muss auf eine von Git erfasste Datei zeigen.

**Abnahme** Ein Verweis auf eine ungetrackte Datei lässt die Dokumentpfadprüfung fehlschlagen.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0011"></a>
### REQ-QUA-0011 · Aktionsinventar im Setup

Der Setup-Docstring muss Zahl und Namen der registrierten Aktionen nennen.

**Abnahme** Entfernt man einen Aktionsnamen aus dem Docstring, scheitert sein Abgleich mit services.yaml.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0012"></a>
### REQ-QUA-0012 · Prüfung am klaren Tag

Die Inbetriebnahme muss nach Erstkonfiguration und jeder Geometrieänderung eine manuelle Prüfung von Spitzenreihenfolge, Abschattung, Kanalleistung und Nachtverhalten umfassen.

**Abnahme** An einem klaren Tag folgen die Spitzen der jeweiligen Ostausrichtung, Südausrichtung und Westausrichtung, Hindernis-Cutoffs sind sichtbar, für zwei bis drei Sonnenstände beträgt die Kanalabweichung höchstens 20 % und nachts liegt die Ausgabe bei null.

**Bezug** §20.3 · UC-0019

<a id="req-qua-0013"></a>
### REQ-QUA-0013 · Vorab festgelegte Modellbewertung

Die Modellbewertung muss Ziel, Messbasis, Messzeitpunkte und Ausgabephasen vorab festlegen und spätere Testtage von der Modellauswahl trennen.

**Abnahme** Das Auswertungsprotokoll nennt diese Zuordnungen vor Sichtung der späteren Testtage und zählt fehlende geplante Zielintervalle als Verfügbarkeitsverlust.

**Bezug** §21 · UC-0018

<a id="req-qua-0014"></a>
### REQ-QUA-0014 · Gepinnte Referenzvektoren

Die Golden-Tests müssen eingecheckte pvlib-Referenzvektoren einschließlich Tiefstand und Konventionsgrenzen als Merge-Gate prüfen.

**Abnahme** Ein fehlendes Vektorartefakt führt zum Prüffehler und die Abweichungen für die vorhandenen Tieflagen bleiben innerhalb der Testtoleranzen.

**Bezug** §21 · UC-0018

<a id="req-qua-0015"></a>
### REQ-QUA-0015 · Standortgebundene Sonnenstandsanker

Die Sonnenstandsprüfung muss die verbindlichen Sonnenwendenanker für den Referenzstandort Landshut belegen.

**Abnahme** Die Mittagselevation liegt am Referenzstandort zur Sommersonnenwende bei 64,9° und zur Wintersonnenwende bei 18,0°, jeweils innerhalb von 0,4°.

**Bezug** §21 · UC-0018

<a id="req-qua-0016"></a>
### REQ-QUA-0016 · Importwächter für den Kern

Der Kern einschließlich const.py muss ohne HA- und Drittabhängigkeiten auskommen, abgesehen vom lazy aiohttp-Import im Backfill.

**Abnahme** Der AST-Wächter meldet einen eingefügten HA- oder unzulässigen Drittabhängigkeitsimport und akzeptiert die dokumentierte lazy-Ausnahme.

**Bezug** §21 · UC-0018

<a id="req-qua-0017"></a>
### REQ-QUA-0017 · CI-Coverage-Gate

Das portable CI-Testprofil muss mindestens 95 % Anweisungsabdeckung erzwingen und die Zweigabdeckung aus demselben Lauf getrennt ausweisen.

**Abnahme** Weniger als 95 % ausgeführte Anweisungen führen auch bei vollständiger Zweigabdeckung zum Fehler. Genau 95 % Anweisungsabdeckung bestehen auch bei geringer Zweigabdeckung.

**Bezug** §21 · UC-0018

<a id="req-qua-0018"></a>
### REQ-QUA-0018 · Semantische Mutationsproben

Die ausgewählten Mutationsproben müssen ohne Eingriff bestehen und nach der jeweiligen Mutation an der fachlichen Erwartung scheitern.

**Abnahme** Jeder in mutation_smoke.py registrierte Fall besteht im Original und liefert nach der Änderung genau einen fachlichen Fehlbeleg im ausgewählten Test. Ein Absturz, ein übersprungener Test oder ein Importfehler genügt nicht.

**Bezug** §21 · UC-0018

<a id="req-qua-0019"></a>
### REQ-QUA-0019 · Getrennter HA-Lebenszyklus

Die echte HA-Suite muss unter Linux neben der portablen Suite mit eigener Fixture-Grenze ohne PHACC laufen.

**Abnahme** Der Linux-Lauf belegt echte Recorder-Statistiken im Nachtjob, Rechteprüfungen und State-Erhalt nach erneuter Sicherung und Neustart.

**Bezug** §21 · UC-0018

<a id="req-qua-0020"></a>
### REQ-QUA-0020 · Typdiagnose-Baseline

Der Typwächter muss neue und weggefallene Baseline-Diagnosen melden.

**Abnahme** Eine neue Diagnose und eine entfernte gespeicherte Diagnose führen einzeln zu einem nicht erfolgreichen Ergebnis.

**Bezug** §21 · UC-0018

<a id="req-qua-0021"></a>
### REQ-QUA-0021 · SPEC- und Traceability-Verträge

Die Integritätswächter müssen doppelt gerichtete SPEC-, ADR- und Prüfnachweis-Referenzen sowie Versions-, Aktions- und Issue-Inventare validieren.

**Abnahme** Ein unauflösbares SPEC-Zitat, ein fehlender ADR-Rückverweis oder ein nicht dokumentierter Service löst in der jeweils zuständigen Prüfung einen Fehler aus.

**Bezug** §21 · UC-0018

<a id="req-qua-0022"></a>
### REQ-QUA-0022 · Reproduzierbare Entwicklerinstallation

Die Setup-Skripte müssen das gesperrte Entwicklungsprofil synchronisieren und den Ergebnisstatus an den Aufrufer weitergeben.

**Abnahme** Der PowerShell-Pfad verwendet vorhandenes uv zuerst und ein Fehlschlag des synchronisierenden Prozesses erscheint als entsprechender Aufrufstatus.

**Bezug** §21 · UC-0018

<a id="req-qua-0023"></a>
### REQ-QUA-0023 · Isolierte Browserinstanzen

Der Playwright-Launcher muss Browserprofil und Ausgabeverzeichnis pro gültigem Instanznamen trennen.

**Abnahme** Zwei erlaubte Instanznamen ergeben verschiedene Profile und Ausgaben, während ein Name mit Schrägstrich verworfen wird.

**Bezug** §21 · UC-0018

<a id="req-qua-0024"></a>
### REQ-QUA-0024 · Prüfstatus der Anlagenauswertung

Das Auswertungswerkzeug muss erfolgreiche, fehlgeschlagene und wegen fehlender Daten unvollständige Prüfungen mit getrennten Rückgabestatus liefern.

**Abnahme** Eine Kontrollreihe mit Nachtband, verschobener Ortsmitternacht und zwei Sprüngen liefert die zum Fall passenden C5- und C6-Befunde mit höchstens einem C6-Treffer je Tag.

**Bezug** §21 · UC-0018

<a id="req-qua-0025"></a>
### REQ-QUA-0025 · Stabile Vertragskennungen

Jede öffentliche Testdefinition muss mindestens eine konkrete Einzelregel prüfen. Jede automatisierbare Regel braucht eine Testzuordnung.

**Abnahme** Eine reine Abschnittszuordnung, eine automatisierbare Regel ohne Test oder ein Mutationspaar ohne gemeinsame Einzelregel oder mit falschem Testziel lässt die Prüfung scheitern.

**Bezug** §21 · UC-0018

<a id="req-qua-0033"></a>
### REQ-QUA-0033 · Vollständiger Engine-Äquivalenzwächter

Der Engine-Äquivalenztest muss neue Kurvenfelder ebenfalls in den Vergleich ganzer Prognoseergebnisse einschließen.

**Abnahme** Eine isolierte Änderung eines neuen Kurvenfelds muss den Gesamtvergleich scheitern lassen.

**Bezug** §21 · UC-0018

<a id="req-qua-0034"></a>
### REQ-QUA-0034 · Lokalisierte Reparaturgründe

Die Reparaturmeldungen müssen in jeder unterstützten Sprache übersetzte Titel, Beschreibungen und deklarationsgetreue Platzhalter enthalten.

**Abnahme** Jeder deklarierte Reparaturgrund hat in de und en Titel und Beschreibung mit genau den Platzhaltern, die der Code bereitstellt.

**Bezug** §1.4 · UC-0018

<a id="req-qua-0035"></a>
### REQ-QUA-0035 · Store-Marker in Testdoubles

Das Store-Testdouble für Nacht-Idempotenz muss die Marker-Zugriffe des ForecastStore abbilden.

**Abnahme** Die im Wiederanlauf- und Rollback-Test verwendeten Marker-Methoden stehen im realen und im Test-Store zur Verfügung.

**Bezug** §21 · UC-0018

<a id="req-qua-0036"></a>
### REQ-QUA-0036 · DOM für Kartentests

Der isolierte Kartenprüfstand muss Tastaturereignisse und Fokus an den tatsächlich erzeugten Bedienelementen nachbilden.

**Abnahme** Nach einem Fokuswechsel ist im selben Schattenbaum genau das zuletzt fokussierte Element aktiv. Der Tastaturhandler empfängt das auslösende Element und die gedrückte Taste.

**Bezug** §21 · UC-0018

<a id="req-qua-0037"></a>
### REQ-QUA-0037 · Änderungsabhängige Regression

Die lokale Entwicklung muss geänderte Symbole, Einzelregeln und Testdefinitionen in kurze, erklärbare Regressionen auflösen.

**Abnahme** Index, Arbeitsbaum und neue Dateien, alte Namen nach Löschungen, eine abweichende Basis, Methoden und Parametrisierungen liefern die zugehörigen Prüfungen. Bei manueller Auswahl bleiben weitere Änderungen sichtbar.

**Bezug** §21 · UC-0018

<a id="req-qua-0038"></a>
### REQ-QUA-0038 · Begrenzte Prüfaussage

Eine unklare Auswahl muss eine kurze Grundprüfung auslösen und den erforderlichen weiterführenden Lauf nennen.

**Abnahme** Leere Diffs, unbekannte Bereiche, defekte Zuordnungen oder fehlende Voraussetzungen ergeben keine positive Feature-Abnahme. Eine Vorschau führt keine Tests aus.

**Bezug** §21 · UC-0018

<a id="req-qua-0039"></a>
### REQ-QUA-0039 · Isolierte Tests

Testmodule müssen unabhängig aufrufbar sein und eigene Ressourcen freigeben. Gemeinsame Hilfen gehören in separate Module.

**Abnahme** Ein Wächter meldet direkte Testmodulimporte. Die Kartenprüfung lässt nach dem Abbau keine Auswahlzeitgeber zurück. Einzelausführung und geänderte Reihenfolge bleiben möglich.

**Bezug** §21 · UC-0018

<a id="req-qua-0040"></a>
### REQ-QUA-0040 · Auswahlwirksamkeit und Mutationsisolation

Der lokale Prüfplan muss für registrierte Mutationsstellen die zugehörige Regression erkennen. Jede Mutation erhält einen isolierten Quellstand.

**Abnahme** Alle registrierten Mutationsziele sind im betroffenen Prüfumfang enthalten. Einzelne Fälle und Gruppen sind wählbar. Unbekannte oder leere Auswahlen liefern einen Fehler.

**Bezug** §21 · UC-0018

<a id="req-qua-0041"></a>
### REQ-QUA-0041 · Laufzeitnachweise

Umfassende Prüfungen müssen technische Laufzeitdaten mit Profil, Testkennung und Status liefern.

**Abnahme** Collection und Testphasen, Parameterfälle, ausgelassene Tests und langsame Fälle sind unterscheidbar. Ein fehlgeschlagener Lauf gilt nie als bestandene Zeitmessung. Zeitüberschreitungen erzeugen Hinweise.

**Bezug** §21 · UC-0018

<a id="req-qua-0042"></a>
### REQ-QUA-0042 · Kurze Prognoseregression

Die lokale Prüfung muss typische Wetter-, Mess- und Betriebsgrenzen mit synthetischen Eingaben unabhängig von der Live-Anlage prüfen.

**Abnahme** Sommer, Winter, Nebel, wechselndes Licht, Verschattung, Wechselrichterruhe, Kanalausfall, Fremdleistung, Wiederanlauf und Zeitumstellung haben überprüfbare Erwartungen. Die vollständigen Referenz- und Freigabeprüfungen bleiben erhalten.

**Bezug** §21 · UC-0018

<a id="req-qua-0043"></a>
### REQ-QUA-0043 · Vollständige parallele Testausführung

Die portable Gesamtsuite muss sich begrenzt parallel und als serielle Referenz ausführen lassen. Ein Coverage-Lauf muss die von allen Prozessen erfassten Anweisungen und Zweige vor der Prüfung des Grenzwerts vereinigen.

**Abnahme** Jeder gesammelte Parameterfall wird genau einmal abgeschlossen. Abweichende Testlisten, fehlende Ergebnisse, Prozessausfälle und fehlende Coverage-Beiträge verhindern die Abnahme. Im Vergleich mit dem seriellen Referenzlauf stimmen die Fälle, Ergebnisse und pro Datei die ausgeführten und fehlenden Anweisungen und Zweige überein.

**Bezug** §21 · UC-0018

<a id="req-qua-0044"></a>
### REQ-QUA-0044 · Aktualität der Vertragsprüfungen

Die Integritätsprüfungen müssen den aktuellen Dateiinhalt und die aktuelle Git-Dateiliste auswerten. Gemeinsame Vorarbeit darf nur für dieselben Eingaben gelten.

**Abnahme** Eine gleich lange Änderung bei unveränderter Dateizeit wird auch im selben Prozess erkannt. Wiederholte Verweise, verschachtelte Importe und neu hinzugekommene oder entfernte Vertragsdateien bleiben prüfbar.

**Bezug** §21 · UC-0018

<a id="req-qua-0045"></a>
### REQ-QUA-0045 · Devcontainer mit wiederverwendbaren Build-Layern

Nur das kurze PR-Profil darf passende Build-Layer laden. Vollständige Läufe müssen ohne diesen Import starten. Die Erstellung der Umgebung und die fachlichen Prüfungen bleiben in beiden Profilen verbindlich.

**Abnahme** Nur ein erfolgreich geprüfter Main-Container darf Layer speichern. Basisimage, Containerdefinition, CLI und Runner müssen zum Schlüssel passen. Ein fehlender Cache oder ein unklarer Diff führt zum frischen Aufbau beziehungsweise zum vollen Prüfumfang.

**Bezug** §21 · UC-0018

<a id="req-qua-0046"></a>
### REQ-QUA-0046 · Paketinstallation im Container

Der uv-Cache muss standardmäßig im eingebundenen Arbeitsverzeichnis liegen. Der Container muss die Verknüpfbarkeit prüfen und bei fehlender Unterstützung auf Kopieren ausweichen.

**Abnahme** Beide Wege führen den gesperrten Abgleich der Entwicklungsumgebung aus, räumen die Probe auf und reichen Installationsfehler weiter. Cachezustand, Linkprobe und Installationszeit sind im Log erkennbar.

**Bezug** §21 · UC-0018

<a id="req-qua-0047"></a>
### REQ-QUA-0047 · Laufzeitbasierte Mutationsprüfung

Validate muss vier isolierte Mutationsprüfungen parallel zulassen und bekannte längere Fälle bevorzugen. Zeitdaten dürfen ausschließlich die Reihenfolge beeinflussen.

**Abnahme** Ohne brauchbare Zeitdaten laufen alle gewählten Fälle. Basis, fachlicher Fehlernachweis und eindeutige Zuordnung der Ergebnisse bleiben unabhängig von Start- und Abschlussreihenfolge erhalten.

**Bezug** §21 · UC-0018

<a id="req-qua-0048"></a>
### REQ-QUA-0048 · Reproduzierbare Chromium-Prüfung

Validate muss die zur Playwright-Version passende Headless-Shell verwenden und die Bestätigungsfrist der Modulauswahl mit einer kontrollierten Uhr prüfen.

**Abnahme** Nach 4.999 ms wartet die Karte auf Bestätigung. Nach 5.000 ms meldet sie die fehlende Bestätigung und zeigt die vorherige Auswahl. Alle Breiten, Farbschemata, Zoomstufen und Eingabemethoden bleiben geprüft.

**Bezug** §21 · UC-0018

<a id="req-qua-0049"></a>
### REQ-QUA-0049 · Getrennte Typprüfungen und schlanke Testsammlung

Validate darf für die reguläre Typprüfung kompatible mypy-Daten verwenden. Die unabhängige Typbaseline muss frisch entstehen. Portable Testmodule sollen Recorder-Importe bis zur Ausführung zurückstellen.

**Abnahme** Betriebssystem, Architektur, Python-Vorgabe, Konfiguration und Lockfile grenzen den Cache ein. Die Baseline liest keine inkrementellen Ergebnisse. Das Verschieben der Recorder-Importe erhält die vollständige Testauswahl.

**Bezug** §21 · UC-0018

<a id="req-qua-0050"></a>
### REQ-QUA-0050 · Vergleichbare Validate-Laufzeiten

Nach Validate muss ein separater, beratender Bericht die Dauer des Workflows, die einzelnen Jobzeiten und deren Summe mit fünf passenden früheren Läufen vergleichen.

**Abnahme** Nur erfolgreiche Erstversuche mit gleichem Auslöser, Containerprofil und Jobumfang zählen. Fehlende Messwerte und zu wenige Referenzen bleiben sichtbar. Der Bericht verarbeitet ausschließlich technische Metadaten, führt keinen PR-Code aus und beeinflusst die Freigabe nicht.

**Bezug** §21 · UC-0018
