# UNC · Unsicherheit

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-unc-0001"></a>
### REQ-UNC-0001 · Bandobergrenze

Die Quantilbänder müssen der aus der letzten DC-Grenze abgeleiteten Slot-Obergrenze folgen.

**Abnahme** Ein aus Fehlerresiduen zu hoch berechnetes P90 überschreitet das AC-Gruppenlimit nicht.

**Bezug** §6.4 · UC-0004

<a id="req-unc-0002"></a>
### REQ-UNC-0002 · Zusammenspiel der Bänder

Die Integration muss empirisch gelernte Quantilbänder mit einer optionalen Erweiterung der äußeren Bandgrenzen durch das Wetterensemble bereitstellen.

**Abnahme** Ein weiteres Ensembleintervall kann P10 senken und P90 erhöhen, während ein engeres Intervall die gelernten Grenzen erhält.

**Bezug** §11 · UC-0011

<a id="req-unc-0003"></a>
### REQ-UNC-0003 · Unverschobener Median

Die Ensemblefusion muss das empirische P50 unverändert weitergeben.

**Abnahme** Ein verschobener empirischer Median bleibt nach Fusion mit nicht symmetrischen Ensemblefaktoren numerisch gleich.

**Bezug** §11 · UC-0011

<a id="req-unc-0004"></a>
### REQ-UNC-0004 · Empirischer Fehlerquotient

Die Quantilmultiplikatoren müssen aus den historischen Quotienten von Messung und ausgelieferter Korrektur derselben Wetter- und Tageszelle stammen.

**Abnahme** Die aus einer kleinen handberechneten Quotientenreihe interpolierten Perzentile und der Median entsprechen den empirischen Referenzwerten.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0005"></a>
### REQ-UNC-0005 · Gemeinsames Datumsfenster

Training und Ausgabe müssen das Datumsfenster für alle Quantilzellen einschließlich unberührter Zellen und zukünftiger Stichproben anwenden.

**Abnahme** Beim historischen Bezugsdatum fallen alte und zukünftige Werte sowohl in der Diagnose als auch bei der Bandausgabe aus.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0006"></a>
### REQ-UNC-0006 · Mindestanzahl unabhängiger Tage

Eine Quantilzelle darf erst mit der vorgegebenen Anzahl Stichproben und nachweisbarer unterschiedlicher Tage ein gespreiztes Band liefern.

**Abnahme** Eine ausreichend große Stichprobe aus nur einem Tag kollabiert neutral und dieselben Quotienten auf genügend Tage verteilt erzeugen eine Spreizung.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0007"></a>
### REQ-UNC-0007 · Tagescap und Legacy-Evidenz

Der Quantiltrainer muss die Beiträge pro Datum deckeln und undatierte Altstichproben über die Untergrenze aus Stichprobenzahl geteilt durch Tagescap berücksichtigen.

**Abnahme** Wiederholte Einlieferung desselben Datums überschreitet den Cap nicht und die effektive Tageszahl dreier undatierter Stichproben bei einem Cap von zwei beträgt zwei.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0008"></a>
### REQ-UNC-0008 · Gemessene Modellteilmenge

Das Nachttraining muss den korrigierten Archivwert auf die gemessenen Ebenen begrenzen.

**Abnahme** Eine teilgemessene Anlage verwendet nur die gebundenen Ebenen und ein Altsnapshot ohne Modulaufschlüsselung erzeugt für sie keine Stichprobe.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0009"></a>
### REQ-UNC-0009 · Elektrische Bandgrenzen

Die Bandausgabe muss die korrigierte Kurve multiplizieren und die DC- und AC-Ergebnisse an ihren getrennten elektrischen Obergrenzen deckeln.

**Abnahme** Ein hoher P90-Faktor wird auf die jeweilige Obergrenze geklemmt und eine Änderung des AC-Ausgabefelds allein lässt die DC-Bänder unverändert.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0010"></a>
### REQ-UNC-0010 · Intraday-Entlastung des Tages-P10

Das tägliche AC-P10 muss pro Slot bei Aufwärtskorrektur den Quotienten skalarfreier und servierter Punktleistung anwenden und bei Abwärtskorrektur das servierte Band erhalten.

**Abnahme** Ein Intraday-Faktor über eins hebt die P10-Tagesaggregation gegenüber der entsprechenden skalarfreien Basis nicht an, während P90 der servierten Kurve folgt.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0011"></a>
### REQ-UNC-0011 · Ensemble als Hüllkurve

Das optionale Wetterensemble muss per Hüllkurve nur die äußeren Grenzen des gelernten Bands erweitern können.

**Abnahme** Ein engeres Ensemble ändert keine Grenze, ein breiteres Ensemble erweitert die betroffenen Grenzen und das P50 bleibt identisch.

**Bezug** §11.3 · UC-0011

<a id="req-unc-0012"></a>
### REQ-UNC-0012 · Externe Nutzung der Bänder

Externe Verbraucher sollen P50 für die Planung, P10 als konservative Reserve und P90 als Hinweis zur Lastverschiebung heranziehen.

**Abnahme** Bei einer manuellen Prüfung des externen Verbrauchers sind diese drei Verwendungszwecke den drei Größen entsprechend zugeordnet.

**Bezug** §11.4 · UC-0011

<a id="req-unc-0013"></a>
### REQ-UNC-0013 · Gemeinsame Seeding-Grenzen

Das Backfill-Seeding muss dieselben Tagescaps und das auf den letzten Backfill-Tag bezogene Datumsfenster wie der Live-Quantiltrainer anwenden.

**Abnahme** Ein überfüllter historischer Tag bleibt beim Tagescap und eine außerhalb des Fensters liegende Stichprobe fehlt im Ausgabezustand.

**Bezug** §12.6 · UC-0012

<a id="req-unc-0019"></a>
### REQ-UNC-0019 · Optionale AC-Quantilkurven

Bei aktiven Quantilen muss die Engine die AC-Quantilwerte je Slot und UTC-Stunde zur berechneten AC-Punktkurve ausrichten.

**Abnahme** Die AC-Bandwerte sind bei aktiver Bandausgabe mit den Slot- und Stundenschlüsseln ausgerichtet und bei inaktiver Ausgabe leer.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0020"></a>
### REQ-UNC-0020 · Gültiger Quantilzellschlüssel

Der Quantiltrainer muss nichtleere unbekannte Wetterklassen und Tagesabschnitte ablehnen.

**Abnahme** Bei einem unbekannten Tagesabschnitt entsteht trotz vorhandener Messung kein Quantilbin.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0021"></a>
### REQ-UNC-0021 · Slotweise Bandanwendung

Alle Quantilkurven müssen dieselben Stützstellen wie die korrigierte Kurve behalten und dort den jeweils vorliegenden Faktor anwenden.

**Abnahme** Ein korrigierter Slot von 400 W ergibt bei Faktoren 0,5, 1 und 1,5 die Kurvenwerte 200, 400 und 600 W, ein Slot ohne Faktoreintrag bleibt unverändert.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0022"></a>
### REQ-UNC-0022 · Stündliche Bandenergie

Die stündlichen Quantilwerte müssen die Bandwattwerte der zugehörigen Viertelstunden integrieren.

**Abnahme** Vier Slots derselben Stunde ergeben je Quantil ein gemeinsames Stundenlabel und die Summe ihrer Wattwerte mal 0,25 h.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0023"></a>
### REQ-UNC-0023 · Bereitstellung separater Bandfelder

Ohne Bänder müssen deren Ergebnisfelder leer bleiben und Bandfaktoren dürfen die zentrale korrigierte Punktkurve nicht verändern.

**Abnahme** Ein leerer Bänder-Hook liefert leere Bandfelder, ein gesetzter Hook ändert keine zentralen Watt- und Energiewerte.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0024"></a>
### REQ-UNC-0024 · Ortsdatierte Bandbereitschaft

Die Bereitschaftsdiagnose muss positive Slots dem Ortsdatum zuordnen und für datierte Evidenz nur die verschiedenen gespeicherten Tage im gültigen Fenster zählen.

**Abnahme** Ein nach Berliner Mitternacht liegender Slot zählt zum Berliner Folgetag und mehrfaches Auftreten desselben Evidenzdatums erhöht die Zahl nicht.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0025"></a>
### REQ-UNC-0025 · Randfälle der Perzentile

Der Perzentilhelfer muss bei leerer Stichprobe neutral bleiben und ein Prozent außerhalb des Bereichs an der nächsten Grenze auswerten.

**Abnahme** Die leere Reihe ergibt eins, Werte unter 0 und über 100 ergeben Minimum beziehungsweise Maximum.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0026"></a>
### REQ-UNC-0026 · Gültige Quantilstichprobe

Das Quantiltraining muss ungültige Samples und Samples an oder unter der Mindestenergie auslassen.

**Abnahme** Eine ansonsten gültige Stunde oberhalb der Modellschwelle erzeugt eine Probe, eine schwächere oder numerisch ungültige Stunde erzeugt keine.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0027"></a>
### REQ-UNC-0027 · Begrenzte Quantilfehler

Das Quantiltraining muss den Quotienten aus gemessener und korrigierter Stundenenergie an den Fehlergrenzen klemmen.

**Abnahme** Ein Quotient oberhalb der Obergrenze landet genau auf der Obergrenze.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0028"></a>
### REQ-UNC-0028 · Seitenwirkungsfreies Quantiltraining

Das Quantiltraining muss beim Fortführen des Rings den Eingabezustand unverändert lassen.

**Abnahme** Eine zusätzliche Probe erscheint nur im Rückgabewert und ein Aufruf ohne Probe liefert einen äquivalenten Ring.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0029"></a>
### REQ-UNC-0029 · AC-Tagesbandsensoren

Die AC-Bandsensoren müssen die Energie der zugehörigen AC-Bandkurve für heute summieren und ohne verwertbare heutige Bandwerte unbekannt bleiben.

**Abnahme** 400 Wh geeignete Bandenergie ergeben 0,4 kWh, fehlende oder ausschließlich andere Kalendertage betreffende Bänder ergeben None.

**Bezug** §11.2 · UC-0011

<a id="req-unc-0030"></a>
### REQ-UNC-0030 · Nachtsampling mit belegter Ausgabe

Das nächtliche Quantiltraining darf nur bei aktivem Lerner, zum Tag passendem Archiv und gemeinsamen Mess- und Prognosestunden neue Stichproben ablegen.

**Abnahme** Abgeschaltetes Training, fremder Archivtag, fehlendes Archiv und leere Schnittmenge lassen den Zustand jeweils unverändert.

**Bezug** §11.1 · UC-0011

<a id="req-unc-0031"></a>
### REQ-UNC-0031 · Bandenergie je Viertelstunde

Die öffentliche Bandzeitreihe muss Engine-Leistungswerte in Viertelstundenenergie umrechnen.

**Abnahme** Die über dieselbe Viertelstunde ausgegebenen 100, 200 und 300 W ergeben 25, 50 und 75 Wh.

**Bezug** §14.4 · UC-0011
