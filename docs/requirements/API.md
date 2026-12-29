# API · Schnittstellen

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-api-0001"></a>
### REQ-API-0001 · Vorschlagsantwort

Die Aktion suggest_shade_groups muss Ähnlichkeitsmatrix, Vorschlag und aktuelle Gruppierung zurückgeben.

**Abnahme** Die Antwort enthält bei zwei konfigurierten Modulen die Paarwertung und beide Gruppierungsansichten.

**Bezug** §9.3 · UC-0010

<a id="req-api-0002"></a>
### REQ-API-0002 · Punktwert und empirischer Median

Die öffentliche Ausgabe muss die AC-Punktprognose vom empirischen DC-P50 getrennt behandeln.

**Abnahme** Eine AC-Punktprognose außerhalb des empirischen Intervalls wird unverändert ausgegeben und die Antwort enthält kein separates AC-P50.

**Bezug** §11.2 · UC-0011

<a id="req-api-0003"></a>
### REQ-API-0003 · Öffentliche Prognosebasis

Die Integration muss ihre veröffentlichte Leistungs- und Energieprognose als AC-Ausgabe und davon getrennte DC-Diagnosewerte bereitstellen.

**Abnahme** Die AC-Stundenwerte im Energy-Hook stimmen mit der AC-Kurve überein und separate DC-Sensoren lesen den DC-Schlüssel.

**Bezug** §14 · UC-0007

<a id="req-api-0004"></a>
### REQ-API-0004 · Veröffentlichte Zeitreihen

Die öffentliche Prognoseantwort muss Kurven und Metadaten derselben veröffentlichten Generation mit ausdrücklich getrennter AC- und DC-Basis liefern.

**Abnahme** Im Export mit abweichenden DC- und AC-Kurven sind RAW, Wettermaske und Ausgabedaten dieser einen Generation zugeordnet.

**Bezug** §14.4 · UC-0007

<a id="req-api-0005"></a>
### REQ-API-0005 · Energy-Dashboard-Stunden

Der Energy-Hook muss ausschließlich servierte vollständige AC-Stunden in Wh liefern.

**Abnahme** Eine Nachtstunde mit vier gültigen Nullvierteln liefert 0 Wh, eine angebrochene Stunde fehlt und ohne aktuelle Prognose antwortet der Hook mit None.

**Bezug** §14.5 · UC-0007

<a id="req-api-0006"></a>
### REQ-API-0006 · Einmalige Aktionsregistrierung

Die Integration muss alle elf Aktionen unabhängig von geladenen Einträgen einmal in async_setup registrieren.

**Abnahme** Zwei Setup-Aufrufe registrieren weiterhin genau elf Aktionen und die Handler melden bei fehlender Anlage ihre fachlich definierte Antwort.

**Bezug** §19 · UC-0007

<a id="req-api-0007"></a>
### REQ-API-0007 · Lesende Prüfung eines geschlossenen Tags

Die Admin-Aktion review_dc_day muss genau einen geschlossenen lokalen Tag exklusiv und ohne Speicherung prüfen.

**Abnahme** Ein gültiger Aufruf liefert result und beobachtete Teilintervalle ohne Store-Schreibzugriff, ein Tag in der laufenden Zukunft oder eine unpassende Messbindung ergibt keine Tageswertung.

**Bezug** §15.2 · UC-0013

<a id="req-api-0008"></a>
### REQ-API-0008 · Schreibfreie Profilabfrage

Die Profilabfrage für Modul und Datum muss Live-Auswahl und bestehenden Memo unverändert lassen.

**Abnahme** Eine Abfrage für ein anderes Modul und Datum liefert das angeforderte Profil und die nächste reguläre Profilabfrage verwendet den zuvor gültigen Memo.

**Bezug** §17.2 · UC-0005

<a id="req-api-0009"></a>
### REQ-API-0009 · Unveränderte historische Archivbasis

Die Archivantwort muss die gespeicherte DC-Kurve und exakt gespeicherte AC-Kurve mit der zugehörigen Herkunft ausgeben und einen Zonenwechsel als unverfügbar melden.

**Abnahme** Bei exakter gespeicherter AC-Kurve bleibt der AC-Wert trotz späterer η-Änderung identisch und bei abweichender Ausgabezeitzone fehlen Stunden, Tagessumme und Modulvergleich.

**Bezug** §18.4 · UC-0016

<a id="req-api-0010"></a>
### REQ-API-0010 · Belegte volle Ortstagsenergie

Die Tagesenergie der Archivantwort muss eine vollständige Abdeckung aller Viertelstunden zwischen den Ortsmitternachten oder einen gleichwertigen Altbeleg ganzer UTC-Stunden voraussetzen.

**Abnahme** Bei DST mit 23 oder 25 Stunden zählen explizite Nullen zur vollständigen Reihe und eine einzige fehlende Viertelstunde verhindert die Tagessumme.

**Bezug** §18.4 · UC-0016

<a id="req-api-0011"></a>
### REQ-API-0011 · Optionale Kurzrevisionen

Die Archivantwort darf bis zu 100 geänderte frische Folgeausgaben desselben Ortstags und derselben Konfiguration nur bei angeforderter Historie liefern.

**Abnahme** Zwei identische aufeinanderfolgende Werte erzeugen nur eine Revision und eine gleiche Anfrage ohne include_history enthält kein intraday_history.

**Bezug** §18.4 · UC-0016

<a id="req-api-0012"></a>
### REQ-API-0012 · Eindeutiges Einzelziel

Einzelziel-Aktionen müssen bei mehreren Anlagen eine gültige explizite Entry-ID verlangen und Zielprobleme als ServiceValidationError melden.

**Abnahme** Mit zwei Einrichtungen ohne Entry-ID liefert die Importaktion einen verständlichen Validierungsfehler und ohne Einrichtung schlägt ein Bootstrap mit derselben Fehlerklasse fehl.

**Bezug** §19 · UC-0007

<a id="req-api-0013"></a>
### REQ-API-0013 · Anlagenfilter für Fan-out-Leser

get_forecast und dump_shademap müssen je erreichbare Anlage antworten und eine optionale Entry-ID als Filter verwenden.

**Abnahme** Bei zwei Anlagen liefert die unfiltrierte Antwort beide Schlüssel und ein unbekannter Filter liefert eine leere entries-Map ohne Ausnahme.

**Bezug** §19 · UC-0007

<a id="req-api-0014"></a>
### REQ-API-0014 · Isolierte Fehler in Shademap-Dumps

dump_shademap muss Fehler und fehlende Leseunterstützung je Anlage in der Antwort darstellen, ohne die restliche Antwort zu verwerfen.

**Abnahme** Von zwei Anlagen bleibt die fehlerfrei gelesene Antwort erhalten, während ein werfender Getter beim anderen Eintrag error und leere channels ergibt.

**Bezug** §19 · UC-0007

<a id="req-api-0015"></a>
### REQ-API-0015 · Antwortmodi

Die Aktionsregistrierung muss den in der SPEC zugeordneten Antwortmodus ONLY oder OPTIONAL für jede Aktion verwenden.

**Abnahme** run_bootstrap erfordert eine Antwort und import_bootstrap erlaubt optional eine Antwort, wobei der Test die hinterlegten SupportsResponse-Werte der registrierten Handler ausliest.

**Bezug** §19 · UC-0007

<a id="req-api-0016"></a>
### REQ-API-0016 · Lesende Prüfaktionen

Die ONLY-Aktionen müssen ohne Änderung von Lernzustand, Auswahl und Store arbeiten, ausgenommen der ausdrücklich importierende Bootstrap.

**Abnahme** Eine Archivabfrage, ein get_shade_profile und ein review_dc_day beantworten ihre gewählte Anlage ohne Speicheränderung und der Vorschau-Bootstrap belässt den früheren Lernstand.

**Bezug** §19 · UC-0007

<a id="req-api-0021"></a>
### REQ-API-0021 · Belegte Beobachtung in Kurzrevisionen

Die Kurzrevisionshistorie muss Panelwetter nur mit zeitlich passender Herkunft aus der beobachteten früheren Ausgabe speichern.

**Abnahme** Eine neue belegte Beobachtung kann allein eine Revision auslösen, überholte oder ungültige Beobachtungen fehlen bei erhaltenem Prognosepunkt.

**Bezug** §18.4 · UC-0016

<a id="req-api-0022"></a>
### REQ-API-0022 · Leere Prognoseantwort

Die Prognoseantwort muss einen aufgelösten Eintrag ohne verfügbare Daten mit leeren Reihen und unbekanntem Ausgabezeitpunkt darstellen.

**Abnahme** Ein vorhandener Coordinator ohne Prognose liefert leere Modul-, Slot- und Stundenreihen und issued_at None.

**Bezug** §14.4 · UC-0007

<a id="req-api-0023"></a>
### REQ-API-0023 · Teilweise verfügbare Altarchive

Der Archivservice muss vorhandene stündliche Standortenergie ohne Modulmetadaten ausliefern und daraus keine modulbezogene Tagesenergie erfinden.

**Abnahme** Ein Altarchiv ohne Modulkurven behält die Standortstunden, während der modulbezogene Vergleich keine Tagessumme liefert.

**Bezug** §18.4 · UC-0016

<a id="req-api-0024"></a>
### REQ-API-0024 · Optionale Herkunft der Erfassung

Die explizite Erfassungsantwort muss die zum ausgegebenen Ergebnis gehörenden Messbindungshashes, Modellidentität und bestätigten Nacht-Nullslots enthalten.

**Abnahme** Die Standardantwort enthält keine Erfassungsmetadaten. Auf Wunsch bleiben Messbindung und Modellstatus an das ausgegebene Ergebnis gebunden, und eine Wetterlücke ist kein Nacht-Nullslot.

**Bezug** §14.4 · UC-0007

<a id="req-api-0025"></a>
### REQ-API-0025 · Fehlertolerante Polardaten

Der Polarexport muss lesbare Schattenzellen nach ihrer Winkelposition aufbereiten und unbrauchbare Einträge isolieren.

**Abnahme** Ungültige Zellschlüssel oder nicht konvertierbare Werte verursachen keinen Abbruch. Gültige Einträge bleiben nach Bin-Mitte sortiert.

**Bezug** §19 · UC-0014

<a id="req-api-0026"></a>
### REQ-API-0026 · Archivlücken und Altstände

Der Archivabruf muss fehlende Tage als nicht verfügbar melden und bei Altdaten ohne korrigierte Reihe den gespeicherten Rohwert verwenden.

**Abnahme** Ein Fehltreffer meldet bei vorhandenem Bestand den ältesten verfügbaren Tag. Bei einem Rohwert von null entfällt der Quotient.

**Bezug** §19 · UC-0007

<a id="req-api-0027"></a>
### REQ-API-0027 · Ungültige Leseziele

Eine Einzelabfrage muss eine ungültige Datumsangabe, eine unbekannte Modulwahl oder eine fehlende Funktion der Zielanlage vor der Berechnung ablehnen.

**Abnahme** Bei ungültigem Datum startet kein Profilaufbau. Unbekannte Module ergeben eine Meldung mit zulässigen Namen und nicht unterstützte Abfragen einen Aktionsfehler.

**Bezug** §19 · UC-0007

<a id="req-api-0028"></a>
### REQ-API-0028 · Gekoppelte Bandfelder der Prognoseantwort

Die Prognoseantwort darf Bandkurven und deren Herkunft nur zusammen mit einer vorhandenen Bandausgabe publizieren.

**Abnahme** Bei vorhandenem Band stehen ausgewählte Viertelstundenenergie und Herkunft im Export. Ohne Band fehlen beide Angaben.

**Bezug** §14.4 · UC-0007

<a id="req-api-0029"></a>
### REQ-API-0029 · Berechnungszeit der Sensor-Kurve

Energie-Prognosesensoren müssen für verfügbare Tageskurven den Zeitstempel ihrer Berechnung ausgeben und ihn vom Recorder ausschließen.

**Abnahme** Bei getrennten Berechnungs- und Ausgabezeiten trägt der Sensor die Berechnungszeit. Bei einer Altlast ohne Zeitstempel, ohne Tageskurve oder nach fehlgeschlagenem Update fehlt das Attribut.

**Bezug** §14.4 · UC-0007

<a id="req-api-0030"></a>
### REQ-API-0030 · Archivierte Tageswerte und Differenzen

Die Archivantwort darf nur bei angeforderter Historie die tatsächlich veröffentlichten Tagesprognosen in kWh für AC und DC mit Ausgabezeit, Änderung zum vorigen angezeigten Stand und Herkunftshinweis liefern. Eine fehlende Nachtprognose darf sie weder aus der Kurve noch mit einem heutigen Wirkungsgrad rekonstruieren.

**Abnahme** Der erste verfügbare Wert bleibt ohne Delta. Aus identischen Tageswerten mit wechselnder Leistung entsteht kein weiterer Eintrag. Eine Änderung um 0,001 kWh bleibt sichtbar. Ein altes Archiv ohne Nachtwertepaar beginnt mit der ersten belegten Folgeausgabe. Nach dem Neustart stimmen Zeiten und Werte weiterhin. Ein Zonenwechsel sperrt die Ausgabe.

**Bezug** §18.4 · UC-0016
