# MSR · Messwerte

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-msr-0001"></a>
### REQ-MSR-0001 · Drei Recorderintervalle

Die Recorder-Rekonstruktion muss je verwendeter Ebene drei eindeutige gültige Fünfminutenwerte für die abgeschlossene Viertelstunde verlangen.

**Abnahme** Zwei gültige Zeilen plus eine Wiederholung ersetzen keine dritte eindeutige Zeile und erlauben für dieses Modul kein Sample.

**Bezug** §9.4 · UC-0009

<a id="req-msr-0002"></a>
### REQ-MSR-0002 · Recorder-Abfragezeitraum

Die Abfrage der vorzeichenlosen DC-Portwerte muss genau eine Fensterlänge vor dem Tick beginnen und an der letzten abgeschlossenen UTC-Slotgrenze enden.

**Abnahme** Bei einem Tick um 10 Uhr 07 UTC endet die Abfrage um 10 Uhr UTC und ihr ungerundeter Start liegt genau die konfigurierte Fensterdauer vor 10 Uhr 07 UTC.

**Bezug** §9.4 · UC-0009

<a id="req-msr-0003"></a>
### REQ-MSR-0003 · Gültige Leistungsdimension

Der Recorder-Leser muss statistische arithmetische Mittel mit nach Watt konvertierbarer Leistungseinheit verlangen.

**Abnahme** Ein bei Abfrage nach Watt zurückgelieferter Energiesensor mit Einheit Wh erzeugt keine Leistungslabels.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0004"></a>
### REQ-MSR-0004 · Zwölf gültige Fünfminutenwerte

Eine UTC-Stunde muss je gemessenem Port aus zwölf verschiedenen gültigen Fünfminutenwerten auf dem vorgesehenen Raster gebildet werden.

**Abnahme** Elf Buckets und ein Duplikat erzeugen keinen Stundenwert, zwölf Buckets mit 120 W gemittelter Leistung ergeben 120 Wh.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0005"></a>
### REQ-MSR-0005 · Gültige Bucket-Grenzen

Die DC-Fünfminutenstatistik muss endliche geordnete Minimal-, Mittel- und Maximalwerte zwischen null und 1,25 mal Modul-Wp enthalten.

**Abnahme** Ein Mittelwert genau einen Gleitkommaschritt außerhalb der geordneten Extremwerte wird auf die nahe Grenze korrigiert und eine größere Abweichung verwirft das Intervall.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0006"></a>
### REQ-MSR-0006 · Ortsmitternachtsränder

Bei gebrochenem UTC-Offset muss die lokale Tagesenergie aus anteiligen Bucket-Beiträgen an beiden Ortsmitternachten gebildet werden.

**Abnahme** Ein von Ortsmitternacht geschnittener Fünfminutenwert zählt nur mit seiner Überlappungsdauer zur lokalen Tagesenergie, während UTC-Stunden vollständig bleiben.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0007"></a>
### REQ-MSR-0007 · Sekunden und Millisekunden

Numerische Recorder-Startzeitpunkte müssen nach ihrer Größenordnung korrekt als Unix-Sekunden oder Unix-Millisekunden gelesen werden.

**Abnahme** Sekunden- und Millisekundenrepräsentation desselben Zeitpunktes ergeben denselben UTC-Stundenschlüssel.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0008"></a>
### REQ-MSR-0008 · Gültige Live-Einzelleistung

Die Live-Summenbildung muss negative, nicht endliche oder über dem doppelten Kanal-Wp liegende Portwerte als fehlend behandeln.

**Abnahme** Bei einem 400-Wp-Kanal wird ein Wert von 801 W ausgeschlossen und ein gültiger Wert von 800 W bleibt verwendbar.

**Bezug** §9.8 · UC-0010

<a id="req-msr-0009"></a>
### REQ-MSR-0009 · Stündliche Kanalplausibilität

Eine volle Stunde oberhalb von 125 % der konfigurierten Kanalleistung muss den ganzen Tag für Lernen und Scoring verwerfen.

**Abnahme** Bei zwei sonst gleichen vollständigen Tagen bleibt genau 125 % zulässig und 126 % ergibt den Grund implausible_channel.

**Bezug** §10 · UC-0014

<a id="req-msr-0010"></a>
### REQ-MSR-0010 · Ereignisgesteuerte DC-Summe

Die DC-Messsumme muss konfigurierte gültige Leistungsquellen bei deren Zustandsänderung unabhängig vom Forecast-Zyklus aktualisieren.

**Abnahme** Eine Änderung einer gemeldeten Modulquelle aktualisiert die Summe auch bei fehlgeschlagenem Coordinator und ein unmöglicher Wert wird als verworfen gezählt.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0011"></a>
### REQ-MSR-0011 · Leistungseinheiten und Transportfrische

Die Live-Messauswertung muss W und kW normieren und die Transportfrische bevorzugt aus last_reported bestimmen.

**Abnahme** Gleiche physikalische Werte in W und kW ergeben dieselbe Leistung, kWh wird verworfen und ein frisch gemeldeter konstanter Wert gilt als transportfrisch.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0012"></a>
### REQ-MSR-0012 · Vorzeichenkorrigierte AC-Messung

Die AC-Ist-Leistung muss aus genau dem konfigurierten Anlagenzähler mit dessen optionaler Vorzeichenkorrektur stammen.

**Abnahme** Bei gemeldetem Minuswert und gesetzter Inversion ergibt sich die entsprechende positive AC-Leistung ohne DC-Quellanteile.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0013"></a>
### REQ-MSR-0013 · Eindeutige Recorder-Stunden

Die Recorder-Auswertung muss für Leistungsstunden arithmetische Mittel in kompatiblen Einheiten und eindeutige UTC-Stunden je Kanal verlangen.

**Abnahme** Doppelte Recorder-Zeilen sperren die betroffene UTC-Stunde und eine Energiestatistik liefert keinen Leistungswert.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0014"></a>
### REQ-MSR-0014 · Nachweis der Hoymiles-Ruhephasen

Die Moduldiagnose muss einen Schlafübergang nur bei übereinstimmenden Recorder-Belegen zweier eindeutig gebundener Ports desselben Geräts bestätigen.

**Abnahme** Ein synchroner Übergang binnen zwei Sekunden nahe dem Sonnenstand von höchstens vier Grad absolut mit höchstens 1 W und belegten Zählern kann bestätigt werden, ein widersprüchlicher Zählerbeleg bleibt unbestätigt.

**Bezug** §15.2 · UC-0013

<a id="req-msr-0016"></a>
### REQ-MSR-0016 · Unbekannter Abdeckungsnenner bei statistischer Auswertung

Die interne Messwertreduktion darf ohne übergebene Tageslichtgrenze keine Coverage-Schwelle erfinden.

**Abnahme** Ein kurzer Satz sonst gültiger Stunden wird bei unbekannter Tageslichtgrenze mit seiner belegten Energie zurückgegeben.

**Bezug** §9.7 · UC-0010

<a id="req-msr-0017"></a>
### REQ-MSR-0017 · Ereignisunabhängige AC-Anzeige

Der AC-Messsensor muss nur bei konfiguriertem AC-Zähler eingerichtet werden und seine Verfügbarkeit aus dem Zählerzustand unabhängig vom Prognoseerfolg bestimmen.

**Abnahme** Ohne Quelle fehlt die Entität, bei gesunder Quelle sind 42 W trotz Prognosefehler verfügbar und bei ausgefallener Quelle ist der Wert unbekannt.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0018"></a>
### REQ-MSR-0018 · DC-Summe für gemessene Ebenen

Die Einrichtung darf die DC-Summenentität nur bei mindestens einer aktiven Modul-Messbindung anlegen.

**Abnahme** Eine Anlage ohne Quellen erhält keine Summe, bei teilweise gemessener Anlage verwendet die Summe nur die konfigurierten Quellen.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0019"></a>
### REQ-MSR-0019 · Stabile DC-Messentität

Die DC-Summenentität muss ihre Entry-bezogene Kennung und die Home-Assistant-Metadaten für Leistung in Watt liefern.

**Abnahme** Ein Entry abc123 führt zur Kennung abc123_measured_dc_power_total und einem Leistungssensor in W mit Zustandstyp measurement.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0020"></a>
### REQ-MSR-0020 · Anlagengebundene Datenaufnahme

Die Auswertung muss aktive Messrollen über den gewählten Anlageneintrag auflösen und umbenannte Entitäten berücksichtigen.

**Abnahme** Ein ähnlicher Anzeigename, eine deaktivierte Entität oder ein fremder Eintrag erzeugt keine Messbindung.

**Bezug** §21 · UC-0013

<a id="req-msr-0021"></a>
### REQ-MSR-0021 · Start und Ausfall der DC-Summe

Die Diagnose muss die Wartezeit bis zur ersten gültigen Leistung von späteren vollständigen Meldepausen trennen.

**Abnahme** Eine gemeldete Null beendet die Startphase. Eine spätere Unterbrechung wird gezählt und kein veralteter Leistungswert ausgegeben.

**Bezug** §14.3 · UC-0008

<a id="req-msr-0022"></a>
### REQ-MSR-0022 · Optionale AC-Leistungsquelle je Wechselrichter

Eine Gruppe muss eine eigene optionale AC-Leistungsquelle erlauben, die gegenüber allen DC- und AC-Messrollen eindeutig ist und weder den Modellfingerprint noch die Prognoseserie verändert.

**Abnahme** Der Assistent und der erweiterte Editor weisen doppelte oder fachfremde Sensoren ab. Nach Entfernen fehlt der Schlüssel. Eine reine Sensorergänzung erhält die ausgegebene Kurve und die Lernidentität.

**Bezug** §7.5 · UC-0001

<a id="req-msr-0023"></a>
### REQ-MSR-0023 · Gemeinsame Messintervalle der AC-Wege

Die Prüfung muss die AC-Ausgänge je Wechselrichter mit ihrer zugeordneten DC-Energie und die vollständige Summe der AC-Ausgänge mit dem Anlagenzähler auf jeweils identischen gültigen Fünfminutenintervallen vergleichen.

**Abnahme** Bei 600 Wh DC, 572 Wh Wechselrichter-AC und 564 Wh Anlagen-AC über dieselben Intervalle beträgt die Messwegdifferenz −8 Wh. Eine Lücke verkürzt das betroffene Fenster für alle Operanden. Bei fehlender Gruppe gibt es keine Anlagensumme. Ein bei Ausgabe ungruppiertes Modul verhindert die vollständige Bilanz auch nach seinem Entfernen. Dunkelheit, ungesicherte Ränder, Schlafhinweise und Quellenwechsel bleiben erkennbar.

**Bezug** §15.2 · UC-0013
