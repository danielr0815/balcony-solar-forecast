# STO · Persistenz

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-sto-0001"></a>
### REQ-STO-0001 · Klassifikator-Umstellung

Die Klassifikatorumstellung muss den bisherigen Lernstand dauerhaft sichern, bevor die neuen Klassen aktiviert werden.

**Abnahme** Ein abgebrochener erster oder zweiter Schreibvorgang lässt den letzten bestätigten Zustand nutzbar und ein erfolgreicher Neustart setzt bereits übernommene Lernwerte nicht erneut zurück.

**Bezug** §8 · UC-0010

<a id="req-sto-0002"></a>
### REQ-STO-0002 · Sicheres Laden der Lernzustände

Die Lerner müssen beschädigte Zustandswerte auf neutrale Vorgaben validieren und klemmen.

**Abnahme** Ein beschädigter Eintrag erzeugt beim Setup neutrale Werte und der Entry startet weiter.

**Bezug** §9.8 · UC-0010

<a id="req-sto-0003"></a>
### REQ-STO-0003 · Bestätigte atomare Übernahme

Der Import darf den neuen Lernzustand erst nach bestätigter Sicherung mitsamt Rücksetzpunkt sichtbar machen.

**Abnahme** Ein erzwungener Schreibfehler und eine während des Imports fällige Routinepersistenz lassen die alten Lerner und bisherigen Rollback-Einträge unverändert.

**Bezug** §12.5 · UC-0012

<a id="req-sto-0004"></a>
### REQ-STO-0004 · Kurvenattribute im Recorder

Die Integration muss große Zeitreihenattribute der Energiesensoren von der regulären Recorder-Aufzeichnung ausnehmen.

**Abnahme** Die Liste unrecorded_attributes enthält die Kurvenfelder einschließlich wh_period und das betreffende Sensorobjekt bleibt über seinen Zustand lesbar.

**Bezug** §14.4 · UC-0007

<a id="req-sto-0005"></a>
### REQ-STO-0005 · Store je Anlage

Die Integration muss persistierte Zustände je Config-Entry isoliert speichern.

**Abnahme** Zwei Entry-IDs erzeugen getrennte Speicherobjekte und das Entfernen eines Entries lässt die Store-Datei des anderen bestehen.

**Bezug** §16 · UC-0015

<a id="req-sto-0006"></a>
### REQ-STO-0006 · Additive Store-Migration

Die äußere HA-Store-Version muss 1 bleiben und die innere v2-zu-v3-Migration muss vorhandene Schlüssel unverändert durchreichen.

**Abnahme** Ein v2-Store behält nach der Migration sämtliche bisherigen Werte byte-identisch und neue Standardbereiche sind leer.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0007"></a>
### REQ-STO-0007 · Eingefrorene Ausgabekurven

Das Issued-Archiv muss ausgegebene DC- und AC-Kurven aus derselben veröffentlichten Generation mit getrennten Rechen-, Ausgabe- und Archivzeitpunkten speichern.

**Abnahme** Ein Wetterabruf zwischen Ausgabe und Archivierung ändert die gespeicherten Kurven nicht und ein fehlgeschlagenes Update erzeugt keinen neuen Snapshot.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0008"></a>
### REQ-STO-0008 · Sektionsweise Lade-Robustheit

Der Lader muss korrupte Speicherbereiche lokal neutralisieren und gültige Nachbarbereiche unverändert erhalten.

**Abnahme** Ein Store mit beschädigtem Quantilblock und gültigem Bias-Block startet mit leerem Ring und behält die gültigen Bias-Zellen.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0009"></a>
### REQ-STO-0009 · Entfernen einer Anlage

Beim Entfernen eines Entries muss die Integration seine Speicherdatei und seine eigenen Repair-Issues löschen.

**Abnahme** Nach Entfernen einer Anlage sind ihre Store-Datei und Issues weg, fremde Issues und die globalen Kartenressourcen bleiben erhalten.

**Bezug** §16.5 · UC-0017

<a id="req-sto-0010"></a>
### REQ-STO-0010 · Künftige Store-Schemata

Unbekannte innere Schemaversionen müssen mit Warnung verworfen werden.

**Abnahme** Ein Store mit einer expliziten zukünftigen inneren Versionsnummer wird nicht als v3 behandelt und erzeugt eine Warnung.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0011"></a>
### REQ-STO-0011 · Gebundener Ausgabenachweis

Provenienz und Bandkurven eines Snapshots müssen aus dem gebundenen Berechnungspayload stammen und dürfen keine privaten Rohzustände archivieren.

**Abnahme** Ein Roundtrip behält bekannte Versionskennung, Hashes und Bands bei und enthält keine Koordinaten oder später aktualisierte Lernwerte.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0012"></a>
### REQ-STO-0012 · Begrenztes Ist-Stundenarchiv

Der Store muss verifizierte DC-Tagessummen und Stundenwerte in getrennten datumsgebundenen Ringen halten.

**Abnahme** Bei Überlaufen des Stundenrings fällt der älteste Stundenbestand heraus und gültige Tageswerte bleiben gemäß ihrem eigenen Ring erhalten.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0013"></a>
### REQ-STO-0013 · Gemeinsame Lerner-Sicherungen

Ein Rücksetzpunkt muss Bias, Shademap und Quantile gemeinsam erfassen.

**Abnahme** Ein Store-Roundtrip mit nicht leerem Quantilzustand ermöglicht dessen Rücksetzung und ein historischer Rücksetzpunkt ohne Quantilfeld lädt mit leerem Ring.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0014"></a>
### REQ-STO-0014 · Kalibrierungsmarker unabhängig vom DC-Training

Erfolgreiche Inverterkalibrierungen müssen ihren eigenen begrenzten Ring lokaler Tagesmarker pflegen.

**Abnahme** Nach Neustart verhindert dieser Marker eine zweite Kalibrierung desselben Tags auch ohne gleichnamigen DC-Trainingsmarker.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0015"></a>
### REQ-STO-0015 · Invalidierung ungültiger Tagesmessung

Eine Tagesmessung mit beschädigtem Modulwert oder belegtem fehlendem Modul muss ihre Leistungsbestätigung verlieren.

**Abnahme** Mit NaN in genau einem Modul entfällt die Bestätigung des Tages vollständig und andere Tage oder bestehende gültige Wertungen bleiben erhalten.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0016"></a>
### REQ-STO-0016 · Lokal verworfener Wettercache

Ein fehlender oder ungültiger Wetterzeitpunkt muss ausschließlich den Wettercache verwerfen und einen neuen Abruf erlauben.

**Abnahme** Ein überlaufender oder nicht lesbarer Zeitstempel hindert weder Lernzustand am Laden noch den nächsten Wetterabruf.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0017"></a>
### REQ-STO-0017 · Geschützte Dashboard-Installation

Der Installer muss ausschließlich ein vorhandenes Storage-Dashboard speichern und fremde nicht leere Inhalte ohne ausdrückliches Überschreiben erhalten.

**Abnahme** Ein fremdes Dashboard mit Sections oder unbekannten Feldern bleibt ohne overwrite unverändert, ein markiertes Dashboard kann aktualisiert werden und ein YAML-Dashboard wird abgelehnt.

**Bezug** §18.2 · UC-0016

<a id="req-sto-0018"></a>
### REQ-STO-0018 · Rücksetzpunkt vor Lernersatz

Importierender Bootstrap und Dateiimport müssen den bisherigen Lernstand vor Übernahme in dem von rollback_learners verwendeten Ring sichern.

**Abnahme** Nach bestätigtem Import kann die Standardrücksetzung den unmittelbaren früheren Stand von Bias, Shademap und Quantilen wiederherstellen.

**Bezug** §19 · UC-0007

<a id="req-sto-0024"></a>
### REQ-STO-0024 · Tolerante Eta-Persistenz

Der Eta-Zustand muss bei fehlender oder unbrauchbarer Nutzlast auf neutral zurückfallen und gültige Felder beim Dict-Rundlauf erhalten.

**Abnahme** Ein fehlerhaftes Objekt lädt mit null Beobachtungen und Standard-Eta, ein gültiges Objekt übersteht den Serialisierungsrundlauf unverändert.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0025"></a>
### REQ-STO-0025 · Optionale Referenzfelder im Issued-Snapshot

Der Issued-Snapshot muss optionale Eta- und Slow-only-Referenzwerte unverändert übernehmen und fehlende Werte ohne erfundene Evidenz laden.

**Abnahme** Ein Snapshot mit beiden Werten hält diese im Rundlauf, ein Legacy-Snapshot ohne Werte lädt ohne Eta und ohne Slow-only-Kurve.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0026"></a>
### REQ-STO-0026 · Begrenzter datumsgebundener Rollback-Ring

Der Rollback-Ring muss pro Verarbeitungstag höchstens einen Snapshot anlegen und alte Einträge gemäß Kapazität auslaufen lassen.

**Abnahme** Mehrere Läufe am selben Tag erzeugen einen Eintrag, überzählige Tage bleiben auf LEARNER_SNAPSHOT_RING begrenzt.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0027"></a>
### REQ-STO-0027 · Verlustfreier Lernzustands-Rundlauf

Die serialisierten Lernzustände müssen gültige Bias-, Shademap- und Drift-Werte beim Laden erhalten und Altformate ohne neue Optionsfelder neutral ergänzen.

**Abnahme** Ein nicht neutraler Zustand lädt dieselben Faktoren, Zählwerte und Sperrmarkierungen, fehlende optionale Felder bleiben unbekannt.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0028"></a>
### REQ-STO-0028 · Byte-treuer leerer Rücksetzring

Ein Lerner-Snapshot muss einen leeren Quantilzustand bei der Serialisierung auslassen.

**Abnahme** Ein leerer Ring fügt der früheren Snapshotform kein quantile-Feld hinzu, ein belegter Ring wird serialisiert.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0029"></a>
### REQ-STO-0029 · Neutrale nicht gespeicherte Lernerzustände

Die Store-Abfrage muss fehlenden Bias-, Shademap- und Drift-Zustand als neutral liefern.

**Abnahme** Bei einem leeren Store bleiben Zellen, Gruppen und die Verlustserie leer.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0030"></a>
### REQ-STO-0030 · Unbekannte Bias-Sektionsversion

Das Laden einer unbekannten Bias-Sektionsversion muss die Bias-Zellen mit Warnung verwerfen.

**Abnahme** Ein zukünftiger Bias-Block erzeugt einen leeren bekannten Zustand und eine Versionswarnung.

**Bezug** §16.4 · UC-0014

<a id="req-sto-0031"></a>
### REQ-STO-0031 · Lesbarer Quantilring

Der Loader muss gültige datierte und alte undatierte Quantilproben erhalten und fehlerhafte Elemente lokal auslassen.

**Abnahme** Ein gemischter Ring lädt gültige Werte mit ihrem Datum beziehungsweise leerem Datum und übersteht erneutes Serialisieren.

**Bezug** §16.4 · UC-0014

<a id="req-sto-0032"></a>
### REQ-STO-0032 · Stabile Archivtypimporte

Die Archivtypen müssen über den bisherigen Kernimport als dieselben Klassen erreichbar bleiben.

**Abnahme** Alte und neue Importe liefern identische Typobjekte und die Modulzuordnung des Snapshots lässt sich per Typintrospektion auflösen.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0033"></a>
### REQ-STO-0033 · Kanonischer Nachweis-Hash

Das Hashen archivierter Metadaten muss von der Schlüsselreihenfolge unabhängig sein und ungültige numerische Werte ablehnen.

**Abnahme** Umgeordnete Schlüssel ergeben denselben Hash, abweichende Werte einen anderen und NaN ist unzulässig.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0034"></a>
### REQ-STO-0034 · Abwärtskompatible Archivwerte

Der Archivloader muss bekannte numerische Nullwerte bewahren und unbekannte oder unbrauchbare optionale Felder auslassen.

**Abnahme** Eine alte Ausgabe behält ihre Schlüsselmenge und eine beschädigte AC-Kurve lässt gültige Nullen erhalten.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0035"></a>
### REQ-STO-0035 · Unveränderte historische Wertung

Beim Laden älterer DC-Wertungen müssen gültige Altwerte erhalten bleiben und veraltete Vergleichsfelder oder unbelegte Prüfentscheidungen entfallen.

**Abnahme** Ein alter Tag bleibt numerisch unverändert und weder Vergleichsfelder noch eine fehlende oder ungültige Prüfentscheidung erscheinen im Export.

**Bezug** §16.4 · UC-0013

<a id="req-sto-0036"></a>
### REQ-STO-0036 · Unbekannte Lern- und Wertungsabschnitte

Beim Laden unbekannter Versionsstände von Scoreboard und Shademap muss der jeweilige Abschnitt verworfen und seine Version gemeldet werden.

**Abnahme** Zukünftige Versionen erzeugen leere bekannte Abschnitte mit Warnung, während bekannte Versionen ihre Werte behalten.

**Bezug** §16.4 · UC-0014

<a id="req-sto-0037"></a>
### REQ-STO-0037 · Neutraler Kanalgesundheitszustand

Die Validierung muss einen fehlenden oder beschädigten Kanalgesundheitsabschnitt durch neutrale Diagnosewerte ersetzen.

**Abnahme** Ein leerer Altstore und ein beschädigter Health-Abschnitt laden mit Zähler null und ohne letzte Ursache.

**Bezug** §16.4 · UC-0014

<a id="req-sto-0038"></a>
### REQ-STO-0038 · Begrenzte Ausgabe- und Rücksetzringe

Beim Laden müssen der Ausgabering und der Rücksetzring auf ihre getrennten Aufbewahrungsgrenzen begrenzt werden.

**Abnahme** Ein überfüllter Ausgabering behält die letzten 90 Tage und ein überfüllter Rücksetzring die jüngsten zulässigen Snapshots.

**Bezug** §16.2 · UC-0015

<a id="req-sto-0039"></a>
### REQ-STO-0039 · Ablesbare Archivdaten

Der Store muss das aktive Schema und die sortierten vorhandenen Datumsschlüssel des Stundenmessarchivs bereitstellen.

**Abnahme** Ein neuer Store meldet das aktuelle Schema und nach Eintrag zweier Tage beide Datumsschlüssel in aufsteigender Reihenfolge.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0040"></a>
### REQ-STO-0040 · Kein Migrationsschreiben für aktuelles Schema

Ein bereits im aktuellen inneren Schema gespeicherter Zustand darf allein durch den Ladevorgang keine erneute Speicherung auslösen.

**Abnahme** Ein aktueller Store mit vorhandener Bias- und Shademap-Evidenz wird ohne verzögerte Speicherung geladen.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0041"></a>
### REQ-STO-0041 · Begrenzter Legacy-Vergleichsring

Der Loader muss den Legacy-Vergleichsring auf gültige Tagesobjekte und die Aufbewahrungsgrenze beschränken.

**Abnahme** Nach dem Laden eines überfüllten Vergleichsrings bleiben 90 gültige Einträge und ein fehlerhafter Tag fehlt.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0042"></a>
### REQ-STO-0042 · Verlustfreie Wertungsobjekte im Store

Der Store muss eine gültige DC-Tageswertung mit ihren Mess- und Prognosewerten erhalten.

**Abnahme** Eine gespeicherte Wertung von 9 kWh gemessen und 10 kWh prognostiziert liefert nach dem Lesen dieselben Werte.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0043"></a>
### REQ-STO-0043 · Lesbarer Modellfingerprint im Store

Der Store muss einen gültigen Modellfingerprint erhalten und eine leere oder ungeeignete Kennung als fehlend behandeln.

**Abnahme** Ein gültiger String übersteht Validierung und Getter-Roundtrip, eine fehlende oder beschädigte Kennung wird zu None.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0044"></a>
### REQ-STO-0044 · Neutrale Lerner bei fehlenden Store-Gettern

Verwendet der Coordinator einen Store ohne Lerner-Getter, muss er die betroffenen Lerner beim Laden neutral initialisieren.

**Abnahme** Ohne Bias-, Shademap- und Scoreboard-Getter meldet der Coordinator die Initialisierung als erledigt und die drei Zustände enthalten keine Einträge.

**Bezug** §16.4 · UC-0015

<a id="req-sto-0045"></a>
### REQ-STO-0045 · Erhalt der Eta-Kalibrierung

Der Store muss gültige Eta-Schätzung und Probenzahl bei der Validierung und beim Laden erhalten.

**Abnahme** Ein gespeicherter gültiger Eta-Wert und 37 Proben erscheinen unverändert im geladenen Zustand.

**Bezug** §16.1 · UC-0015

<a id="req-sto-0046"></a>
### REQ-STO-0046 · Kurzlebige Profilattribute

Der Sensor muss die berechneten Profilkurven und Achsen als Attribute bereitstellen und von der Recorder-Aufzeichnung ausnehmen.

**Abnahme** Eine Neuberechnung aktualisiert die Attribute. Die Liste der ausgeschlossenen Attribute umfasst die Kurven und Achsen.

**Bezug** §17.1 · UC-0005

<a id="req-sto-0047"></a>
### REQ-STO-0047 · Begrenzte Speicherung des Vorlaufvergleichs

Die Integration muss die Vorlaufdaten auf höchstens 45 lokale Zieltage begrenzen und mit den regulären Sicherungen speichern. Der Ausfall eines Tages darf keinen anderen Tag, Wettercache oder Lernstand verwerfen.

**Abnahme** Der 46. Zieltag verdrängt den ältesten. Nach Neustart stimmen Ausgaben und Messungen. Ungültige Zeitbezüge, Prüfsummen, Zonen und unbekannte Datenfelder betreffen nur den jeweiligen Tag.

**Bezug** §16.2 · UC-0015
