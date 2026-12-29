# EVA · Bewertung

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-eva-0001"></a>
### REQ-EVA-0001 · Ergänzende DC-Intervallprüfung

Der Nachtlauf muss im Nachholfenster DC-Fünfminutenbelege auch bei vorhandenen vollständigen DC-Stunden für Zusatzwertungen erneut lesen.

**Abnahme** Eine beim Erstlauf unbelegte und beim zweiten Lauf verfügbare Fünfminutenphase wird ergänzt, ohne bereits trainierte Lernwerte oder Eta zu verändern.

**Bezug** §9.7 · UC-0010

<a id="req-eva-0002"></a>
### REQ-EVA-0002 · Drift als Stunden-MAE

Der Drift-Monitor muss einen rollierenden Stunden-MAE für RAW, Slow-only und korrigiert über vollständige relevante Tageslichtstunden berechnen.

**Abnahme** Zwei Stundenfehler plus 100 Wh und minus 100 Wh ergeben einen mittleren absoluten Fehler von 100 Wh und einen Tagesbias von null.

**Bezug** §9.8 · UC-0010

<a id="req-eva-0003"></a>
### REQ-EVA-0003 · Vollständige Prognosefehler

Der Drift-Monitor muss vollständige Stunden mit positiver Messung auch bei Modellwert null berücksichtigen.

**Abnahme** Eine Stunde mit 0 Wh Prognose und 90 Wh gemessener Produktion trägt 90 Wh absoluten Fehler bei.

**Bezug** §9.8 · UC-0010

<a id="req-eva-0004"></a>
### REQ-EVA-0004 · Getrennte Scoreboard-Basen

Das Scoreboard muss ausgegebene Prognosen getrennt auf ihrer belegten AC- und DC-Messbasis vergleichen.

**Abnahme** Eine nicht belegte DC-Stunde verhindert keine sonst zulässige AC-Wertung und eine fehlende archivierte AC-Kurve wird für den Score nicht aus DC rekonstruiert.

**Bezug** §15 · UC-0013

<a id="req-eva-0005"></a>
### REQ-EVA-0005 · Absoluter Tagesenergiefehler

Die Primärmetrik muss den absoluten Fehler der DC-Tagesenergie in kWh verwenden.

**Abnahme** Bei 3 kWh Prognose und 2 kWh Messung für einen Tag beträgt der Tagesfehler 1 kWh.

**Bezug** §15.1 · UC-0013

<a id="req-eva-0006"></a>
### REQ-EVA-0006 · Taglicht-Stundenfehler

Der Stunden-MAE muss nur Stunden mit materieller Energie auf mindestens einer der beiden Seiten einbeziehen.

**Abnahme** Das Ergänzen vollständig leerer Nachtstunden ändert den Stunden-MAE nicht und eine einseitig positive Stunde trägt ihren vollen Absolutfehler bei.

**Bezug** §15.1 · UC-0013

<a id="req-eva-0007"></a>
### REQ-EVA-0007 · Kapazitätsbezogener DC-nRMSE

Der DC-nRMSE muss die gemeinsamen Stunden gleich gewichten und den quadratischen Fehler auf die installierte Leistung der gemessenen Module für eine Stunde normieren.

**Abnahme** Zwei Stundenfehler von 0 und 100 Wh bei 500 Wp gemessener Kapazität ergeben gerundet 14,14 % unabhängig von ungemessener Zusatzkapazität.

**Bezug** §15.1 · UC-0013

<a id="req-eva-0008"></a>
### REQ-EVA-0008 · Wetterstratifizierung

Die Fehleraufschlüsselung muss Tage nach clear, mixed, overcast und fog ausweisen.

**Abnahme** Ein Satz Tage mit vier expliziten Wetterklassen erscheint in vier getrennten Strata und Saisonangaben erzeugen kein zusätzliches Wetterstratum.

**Bezug** §15.1 · UC-0013

<a id="req-eva-0009"></a>
### REQ-EVA-0009 · Zeitgerechte ausgegebene Referenz

Die Nachtwertung muss die eingefrorene korrigierte Ausgabe gegen passende Messung bewerten und nur eine spätestens um lokal 06 Uhr nachweisbar verfügbare Ausgabe zulassen.

**Abnahme** Eine Ausgabe um 06 Uhr kann zulässig sein, während fehlendes issued_at oder ein erst danach liegendes gültiges computed_at keinen Score erlaubt.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0010"></a>
### REQ-EVA-0010 · Dauerhaftes Verspätungsveto

Ein bestätigtes Verspätungsveto muss DC- und AC-Wertung der betroffenen archivierten Ausgabe gemeinsam dauerhaft zurückziehen.

**Abnahme** Ein belegter Vorlaufverstoß zieht beide Wertungen auch bei pausiertem Scoreboard zurück und bleibt nach Neustart und Verdrängung der Ausgabe wirksam.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0011"></a>
### REQ-EVA-0011 · Zeitzone der archivierten Ausgabe

Die Nachtwertung muss die Nachholung bei abweichender nachgewiesener Ausgabezeitzone aussetzen und vorhandene Messungen und Wertungen erhalten.

**Abnahme** Ein Wechsel der HA-Zone überspringt den betroffenen Nachtwertungstag ohne Vetoeintrag und die ursprüngliche Zone ermöglicht danach wieder eine Bewertung.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0012"></a>
### REQ-EVA-0012 · Belegte lokale DC-Tagesenergie

Die DC-Tageswertung muss vollständige Tageslichtmessung aller gebundenen Kanäle auf zur Ausgabe passender Modellbasis verlangen.

**Abnahme** Eine fehlende Pflichtstunde verhindert die Tageswertung und bei jeder Pflichtstunde belegten Messungen einer Teilanlage werden die archivierten Werte genau dieser Module verglichen.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0013"></a>
### REQ-EVA-0013 · Ungültige Tageskurven

Die Wertung muss nicht endliche, negative oder teilweise numerisch beschädigte Tagesprognosen und Messungen ohne neuen Tageswert ablehnen.

**Abnahme** Eine korrigierte Kurve mit einem ungültigen Eintrag führt zu keiner Wertung, während ein vollständig fehlendes korrigiertes Archivfeld eine gültige alte RAW-Kurve zulässt.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0014"></a>
### REQ-EVA-0014 · Vollständiger AC-Tagesvergleich

Der separate AC-Vergleich muss die exakte archivierte AC-Kurve und die vollständige vorzeichenrichtige Messung desselben Quellenhashs und lokalen Tags verwenden.

**Abnahme** Ein lokaler DST-Tag mit vollständigen vier Prognosevierteln und zwölf eindeutigen Messwerten je UTC-Stunde bleibt wertbar, eine einzige fehlende Messung oder ein Quellenwechsel sperrt die AC-Wertung.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0015"></a>
### REQ-EVA-0015 · Begrenzte AC-Nachttoleranz

Der AC-Vergleich darf positive Vorab-Nettoenergie nur bis insgesamt 3 Wh bei Sonnenhöhe von höchstens minus 7° an sämtlichen betroffenen Messmittelpunkten als Nachtrauschen zulassen.

**Abnahme** Eine identische positive Vorabmessung unter 3 Wh bleibt nachts in der Energiebilanz und sperrt bei Tageslicht die Wertung.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0016"></a>
### REQ-EVA-0016 · Eigenständige DC-Stundenwertung

Die DC-Stundenprüfung muss auch bei unvollständigem Tag die gemeinsamen gültigen UTC-Stunden separat auswerten.

**Abnahme** Ein Tag unter 75 % Abdeckung liefert für fünf gültige gemeinsame Stunden ausschließlich einen Stundenbericht und keinen Tageswert oder eine Lernfreigabe.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0017"></a>
### REQ-EVA-0017 · DC-nRMSE nur für belegte Kapazität

Die Stundenwertung muss für den DC-nRMSE eine passende archivierte Quellenbindung, Konfigurationsidentität und gemessene Kapazität voraussetzen.

**Abnahme** Nach Änderung der gemessenen Kapazität bleibt die Stunden-MAE früherer geeigneter Werte erhalten, während Tage ohne passende Kapazitätsbasis aus dem aktuellen nRMSE entfallen.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0018"></a>
### REQ-EVA-0018 · Randenergieschätzung mit Schlafbeleg

Eine DC-Randenergieschätzung darf nur ohne innere Pflichtlücke und bei konsistenten Schlafgrenzen auf allen Messkanälen ausgewiesen werden.

**Abnahme** Ein sonst identischer partieller Tag mit innerer Lücke zeigt nach Neuauswertung kein estimated_day_wh, während die beobachtete Randenergie unverändert als Messbeobachtung erscheint.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0019"></a>
### REQ-EVA-0019 · Passiver M4-M8-Parallelversuch

Der Parallelversuch muss aus derselben veröffentlichten Generation eine zusätzliche M4-M8-Kurve bei erkannter Referenzgeometrie berechnen, ohne deren produktive Ausgabe zu verändern.

**Abnahme** Bei passender Geometrie werden die fünf Dreiminutenmitten je Viertelstunde des Kandidaten aus denselben Wetterdaten berechnet und ein fehlerhafter Kandidatenlauf lässt die reguläre Prognose bestehen.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0020"></a>
### REQ-EVA-0020 · Gemeinsame Stunden des Parallelversuchs

Der stündliche Parallelvergleich muss nur gemeinsame Mess- und Prognosestunden der beiden Module derselben Konfiguration berücksichtigen.

**Abnahme** Fehlt eine der beiden Messungen, trägt diese Stunde zu keinem Variantenfehler bei. Wechsel der Wetterlage innerhalb einer Klasse schließen die Stunde nur aus der Wettergliederung des Parallelversuchs aus. Im Gesamtvergleich zählen vollständig gepaarte Stunden weiter.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0021"></a>
### REQ-EVA-0021 · Geometrischer Viertelstundenplan

Das Archiv des Wandversuchs muss aus den lokalen Ausgabegrundlagen unveränderte produktive und alternative DC-Viertelstunden mit dem zur Ausgabe bestimmten Azimutplan sichern.

**Abnahme** Aus den mittigen Sonnenpositionen werden Viertelstunden in die halboffenen Abschnitte zwischen 170° und 210° eingeteilt und ein Altsnapshot ohne beide Reihen liefert keinen Phasenvergleich.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0022"></a>
### REQ-EVA-0022 · Einheitliche Phasenstundenbelege

Die Phasenauswertung muss je Viertelstunde drei gültige Fünfminutenwerte jedes Moduls sowie rechtzeitige Ausgabe und stabile Bindungen verlangen.

**Abnahme** Eine fehlende Fünfminutenmessung sperrt nur die betroffene Viertelstunde und bestätigte frühere Produktion sperrt die Ausgabe dauerhaft auch nach Recorder-Revision.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0023"></a>
### REQ-EVA-0023 · Betriebsfenster beider Module

Das Betriebsfenster muss auch außerhalb des Wandplans nur zeitgleich belegte Viertelstunden ab dem späteren Ausgabezeitpunkt beider Modelle bewerten.

**Abnahme** Eine gültige gemeinsame Viertelstunde außerhalb des Azimutplans zählt im Betriebsfenster und bei fehlenden Paaren bleiben Energie und Fehlermittel unbekannt.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0024"></a>
### REQ-EVA-0024 · Hoymiles-Zählervergleich

Der separate Hoymiles-Zählervergleich muss beide DC-Tagesprognosen für diese Vergleichsbasis mit 0,9472 multiplizieren und nur einem eindeutig gebundenen Zähler mit gültigen Tagesgrenzen gegenüberstellen.

**Abnahme** Bei 100 Wh DC entstehen für beide Varianten je 94,72 Wh Vergleichsprognose und eine Zuordnung zu einem anderen Port führt zu keinem Ergebnis.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0025"></a>
### REQ-EVA-0025 · Zähler-Nachholfenster

Die Zählerauswertung muss fehlende passende M4-M8-Wertungen aus dem vierten bis neunten Ortstag getrennt nachholen.

**Abnahme** Ein älterer Tag mit belegtem passendem Zählerpaar wird nachgewertet und löst dabei weder erneutes Training noch AC-Scoring oder Kalibrierung aus.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0026"></a>
### REQ-EVA-0026 · Rückblickende AC-Referenzen

Der AC-Score muss Modell und Mittel der unmittelbar vorausgehenden ein bzw. drei Kalendertage für dieselben Zieltage paarweise vergleichen.

**Abnahme** Bei einer Lücke im Dreitagesvorlauf fehlt das betreffende Referenzpaar und eine Ausgabe mit null Paaren liefert unbekannte Fehler statt null Wh.

**Bezug** §15.5 · UC-0013

<a id="req-eva-0027"></a>
### REQ-EVA-0027 · Einheit und Vorlauf pro Bewertungsziel

Die Bewertung muss AC-Tagesenergie, DC-Modulenergie, Momentanleistung und Bänder mit konsistenten Einheiten, Ausgabezeitpunkten und belegtem Messumfang vergleichen.

**Abnahme** Der geplante Auswertungssatz verwirft nach Messzeit entstandene Prognosen und Vergleiche mit abweichenden Quellen oder Zeitfenstern.

**Bezug** §21 · UC-0018

<a id="req-eva-0028"></a>
### REQ-EVA-0028 · Unabhängige Fehlermetriken

Die Auswertung muss je Ziel MAE, vorzeichenbehafteten Bias, WAPE und Datenverfügbarkeit sowie gegebenenfalls Bandgüte getrennt berichten.

**Abnahme** Echte Nullmessungen zählen zum Absolutfehler, eine durchgängig gemessene Nullsumme liefert kein WAPE und unvollständige Grenzen gelten nicht als geprüftes Band.

**Bezug** §21 · UC-0018

<a id="req-eva-0029"></a>
### REQ-EVA-0029 · Grenzen der Vorbewertung

Die Vorbewertung muss mindestens 30 vollständige Ortstage, mindestens 5 % relativen MAE-Gewinn, eine positive untere gepaarte 95-%-Intervallgrenze und keinen Verlust verfügbarer Ziele verlangen.

**Abnahme** Wenn einer der vier Nachweise fehlt, liefert der Vergleich selbst bei Verbesserung der Punktkennzahl keine positive Vorbewertung.

**Bezug** §21 · UC-0018

<a id="req-eva-0030"></a>
### REQ-EVA-0030 · Unabhängige Schattenreferenz

Die Auswertung des Schattenfilters muss Fehlalarme nur anhand unabhängiger Referenzen zählen und die Prognosewirkung als ungemessen kennzeichnen.

**Abnahme** Ein vom beobachteten Panel selbst abgeleitetes Schattenlabel gilt als unbekannte Referenz. Die Auswertung liefert predictive_improvement mit dem Wert not_measured und verändert weder Bias noch Quantilfilter.

**Bezug** §21 · UC-0013

<a id="req-eva-0034"></a>
### REQ-EVA-0034 · Dominante Tageswetterklasse

Die Scoreboard-Schichtung muss die Tageswetterklasse aus passendem archiviertem Stundenkontext ableiten, bei Altformat ohne Energiekurve nach Stundenzahl.

**Abnahme** Fremddatums- und ungültige Zeitstempel werden ignoriert, bei reiner Altformat-Klassifikation gewinnt das häufigste Stundenlabel.

**Bezug** §15.1 · UC-0013

<a id="req-eva-0035"></a>
### REQ-EVA-0035 · Unterintervall-Schattenreferenz

Die Schattensimulation muss bei mehreren Teilintervallen den Strahltransmissionsmittelwert vor der Temperatur- und Leistungsumrechnung verwenden.

**Abnahme** Ein Schattenkantenfall trifft dieselbe DC-Kurve wie ein konstant auf den erwarteten Mittelwert gedämpfter Beam.

**Bezug** §21 · UC-0013

<a id="req-eva-0036"></a>
### REQ-EVA-0036 · Erhalt des operativen Schattenreferenzlaufs

Die Schattensimulation muss bei einem Mittelpunktsample die operative RAW-Kurve erhalten und darf die gemeinsamen Gruppen-Clamps nicht umgehen.

**Abnahme** Ein Einzelsample erhält die Slotreihenfolge und RAW-Identität, eine gemeinsame 100-W-Grenze bleibt bei ungleich verschatteten Modulen eingehalten.

**Bezug** §21 · UC-0013

<a id="req-eva-0037"></a>
### REQ-EVA-0037 · Begrenztes DC-Wertungsfenster

Die DC-Wertungsreihe muss auf das konfigurierte Scoreboard-Fenster zugeschnitten werden.

**Abnahme** Bei einem Zwei-Tage-Fenster bleiben von vier aufeinanderfolgenden Tagen die zwei jüngsten.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0038"></a>
### REQ-EVA-0038 · Keine rückwirkende Archivbindung

Ein Nachtlauf darf bei einem Altsnapshot ohne belegte Messbindung keine neue DC-Wertungsberechtigung ableiten.

**Abnahme** Selbst nach bestätigter Recorder-Leistungsdimension bleibt die historische Abfrage ohne archivierten Bindungsnachweis unverified_binding.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0039"></a>
### REQ-EVA-0039 · Nachweis der Leistungsdimension bei Neuwertung

Neue Tageswertungen müssen aktualisierte Messungen mit verifizierter Leistungsdimension und passender Quellenbindung voraussetzen.

**Abnahme** Alte Werte allein reichen nicht für eine neue Wertung, eine vollständige bestätigte Neuabfrage kann denselben Tag danach freigeben.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0040"></a>
### REQ-EVA-0040 · Gültiger Vergleichskandidat

Die experimentelle Stichprobenauswertung darf eine rechnerisch ungültige Kandidatenkurve nicht bewerten.

**Abnahme** Der Test übergibt einen ungültigen Kandidaten und erhält ValueError anstatt eines Vergleichswerts.

**Bezug** §21 · UC-0018

<a id="req-eva-0041"></a>
### REQ-EVA-0041 · Messbelege des Anlagenexports

Die Auswertung muss Zeitstempel im Standortkalender auswerten, beschädigte Statistikwerte ausschließen und die gespeicherten Datei-Prüfsummen kontrollieren.

**Abnahme** Vollständige Tage über die Zeitumstellung werden erkannt. Ein veränderter Export wird abgewiesen und ein unbrauchbarer Wert zählt nicht als Messung.

**Bezug** §21 · UC-0013

<a id="req-eva-0042"></a>
### REQ-EVA-0042 · Unveränderte Vergleichseingaben

Der Modellvergleich muss Eingaben mit den deklarierten Rollen, Einheiten und Prüfsummen abgleichen und sie vor Überschreiben schützen.

**Abnahme** Falsche Prüfsummen und Ausgabepfade, die über einen zweiten Dateinamen auf die Eingabe zeigen, werden abgewiesen.

**Bezug** §21 · UC-0013

<a id="req-eva-0043"></a>
### REQ-EVA-0043 · Kurzzeitkandidat mit abklingender Korrektur

Der Vergleichskandidat darf auf die langsame Prognose mit Bias nur eine zum Ausgabezeitpunkt verfügbare, begrenzte Abweichung anwenden.

**Abnahme** Bei 100 Wh und Verhältnis 0,6 entstehen ohne Wetterabschlag zunächst 60 Wh, nach 60 Minuten 80 Wh und nach 120 Minuten 100 Wh.

**Bezug** §21 · UC-0013

<a id="req-eva-0044"></a>
### REQ-EVA-0044 · Tagesbänder im Modellversuch

Ein experimentelles Tagesband darf nur vollständige und bei Ausgabe verfügbare Tagesbelege verwenden und muss die Intervallgüte auf gemeinsamen Tagen bewerten.

**Abnahme** Ein verspäteter oder unvollständiger Tag erhöht die Stichprobe nicht. Für ein verfehltes enges Band fällt ein höherer Intervallfehler an.

**Bezug** §21 · UC-0013

<a id="req-eva-0045"></a>
### REQ-EVA-0045 · Gemeinsame Geometriestichprobe

Die Geometrieauswertung muss die zulässigen Intervalle vor dem Kandidatenvergleich aus einer bestätigten Referenz bestimmen.

**Abnahme** Eine fehlende Bestätigung oder eine ungültige Spannweite schließt das Intervall für alle Kandidaten aus.

**Bezug** §21 · UC-0013

<a id="req-eva-0046"></a>
### REQ-EVA-0046 · Zeitgerechte Lernsimulation

Die Wiederholungsrechnung darf Messungen erst nach ihrer Verfügbarkeit zum Lernen freigeben und muss Prognoseeingaben von Auswertungsdaten trennen.

**Abnahme** Ein verspätetes Label bleibt bis zur nächsten zulässigen Ausgabe ausstehend und die Varianten sehen denselben Qualitätsfilter.

**Bezug** §21 · UC-0013

<a id="req-eva-0047"></a>
### REQ-EVA-0047 · Vergleich physikalischer Lernvarianten

Die physikalische Wiederholung muss für jede Variante eigene Lernreferenzen bei identischen zulässigen Messungen führen.

**Abnahme** Widersprüchliche Zeitfolgen werden abgewiesen und eine unvollständige Strahlungsstunde fällt nur für die betroffenen Vergleichspaare aus.

**Bezug** §21 · UC-0013

<a id="req-eva-0048"></a>
### REQ-EVA-0048 · Vollständige lokale Zielachse

Der Vergleich muss geplante Ausgaben und die tatsächlichen Grenzen des lokalen Tages einschließlich der Zeitumstellung berücksichtigen.

**Abnahme** Fehlende Ausgabephasen bleiben im Nenner. Bei der Zeitumstellung bleiben beide wiederholten Stunden erhalten und Intervalle über die Tagesgrenze sind unzulässig.

**Bezug** §21 · UC-0013

<a id="req-eva-0049"></a>
### REQ-EVA-0049 · Identische Vergleichsintervalle

Die Auswertung muss Fehler je Ausgabe getrennt zählen und überlappende Ziele bei der Tagesaggregation vor Doppelzählung schützen.

**Abnahme** Zwei Ausgaben desselben Intervalls ergeben zwei Einzelfehler und höchstens einen Energiebeitrag. Widersprüchliche Messbelege dürfen keinen Kandidaten bevorzugen.

**Bezug** §21 · UC-0013

<a id="req-eva-0050"></a>
### REQ-EVA-0050 · Bandgüte auf gemeinsamer Messbasis

Bandbreite und Abdeckung dürfen nur für passende Messumfänge und belegte Intervalle ausgewiesen werden.

**Abnahme** Eine Teilmessung belegt kein Anlagenband. Ein Punktband erhöht die ausgewiesene Abdeckung echter Bandbreiten nicht.

**Bezug** §21 · UC-0013

<a id="req-eva-0051"></a>
### REQ-EVA-0051 · Unabhängige Wettergliederung

Die Güteauswertung muss Prognosewetter und beobachtetes Wetter getrennt ausweisen.

**Abnahme** Eine Wetterprognose allein belegt keine beobachtete Wetterlage und eine Verschlechterung innerhalb einer Gruppe bleibt sichtbar.

**Bezug** §21 · UC-0013

<a id="req-eva-0052"></a>
### REQ-EVA-0052 · Vortagsvergleich ohne Vorgriff

Ein Vortagswert muss zum Ausgabezeitpunkt verfügbar sein und auf derselben Zielmenge bewertet werden.

**Abnahme** Verspätet verfügbare Referenzwerte erhöhen die Zahl gemeinsamer Vergleichsintervalle nicht.

**Bezug** §21 · UC-0013

<a id="req-eva-0053"></a>
### REQ-EVA-0053 · Getrennte Schattenphasen

Die Phasenauswertung muss vorab deklarierte Viertelstunden je Modul und Schattenphase auf vollständige Belegung prüfen.

**Abnahme** Eine fehlende Viertelstunde bei M4 sperrt nur dessen Tag. Der vollständige M8-Tag bleibt getrennt nach Beginn, Übergang und Vollschatten auswertbar.

**Bezug** §21 · UC-0013

<a id="req-eva-0054"></a>
### REQ-EVA-0054 · Eindeutige Sonneneinstrahlung für Schattenversuche

Die Schattenstichprobe muss eine eindeutige Folge gültiger Viertelstunden verwenden.

**Abnahme** Leere, doppelte, rasterfremde oder physikalisch ungültige Wetterintervalle werden zurückgewiesen.

**Bezug** §21 · UC-0013

<a id="req-eva-0055"></a>
### REQ-EVA-0055 · Zeitachsenintegrität des Parallelversuchs

Der Parallelversuch muss einen lückenlosen gültigen und geordneten Verlauf aller Viertelstunden des Zieltags verlangen.

**Abnahme** Ungültige Viertelstunden auch nachts sowie fehlende, doppelte und ungeordnete Viertelstunden unterbinden die Kandidatenkurve.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0056"></a>
### REQ-EVA-0056 · AC-Leistung bei Dunkelheit

Drei direkt aufeinanderfolgende vollständige Fünfminutenintervalle mit jeweils mindestens 15 W Erzeugung und Sonnenhöhe höchstens −7° am jeweiligen Mittelpunkt müssen die AC-Tageswertung und die Wirkungsgradkalibrierung des Tages sperren.

**Abnahme** Die Sperre greift auch nach Ausgabe und über eine Stundengrenze. Eine Lücke unterbricht die Folge. Bezug und einzelne Spitzen bleiben zulässig.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0057"></a>
### REQ-EVA-0057 · Korrekturen je Wetterklasse

Die DC-Nachprüfung muss je archivierter Wetterklasse die Stunden-MAE von Rohmodell, Schattenkorrektur und ausgegebener Prognose auf identischen Messkanälen und Stunden ausweisen.

**Abnahme** Fehlt die vollständige Messung, die Wetterklasse oder eine der drei Kurven, bleibt die betroffene Stunde aus dem Schichtvergleich ausgeschlossen.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0058"></a>
### REQ-EVA-0058 · Zählerbasis und Leistungsintegral

Die Diagnose darf eine Differenz zwischen beobachteter DC-Energie und bestätigtem Hoymiles-Tageszähler nur bei durchgehender Leistungsmessung über die belegten Zähleranstiege ausweisen.

**Abnahme** Eine doppelte oder fehlende Innenmessung zeigt die Lücke. Fehlt der Anfang oder das Ende, entfällt der Zahlenvergleich.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0059"></a>
### REQ-EVA-0059 · Fehler der DC-Energie im Betriebsfenster

Das Scoreboard muss die ausgegebene DC-Energie je geschlossenem Ortstag über dieselben vollständigen Produktionsstunden aller zugeordneten Messkanäle vergleichen. Mindestens drei gemeinsame Stunden und 75 % der Pflichtstunden sind erforderlich. Nur vollständige oder an allen fehlenden Rändern schlafkompatible Tage ohne Innenlücke zählen zum Mittel. Bei Teilanlagen muss jede für den Vergleich verwendete Modulkurve gültig sein.

**Abnahme** Bei sieben von neun Stunden mit 1.470 Wh Prognose und 1.480 Wh Messung beträgt der Fensterfehler −10 Wh. Eine ungeklärte Randstunde erlaubt höchstens einen getrennten Teilvergleich, auch bei Ausfall eines Einzelports außerhalb des Fensters. Eine geänderte Pflichtstundenmenge oder fehlende RAW-Referenz sperrt die Wiederverwendung. Beginnt das erste positive Fünfminutenintervall um 05:30 Uhr, scheidet eine erst um 05:40 Uhr berechnete Ausgabe auch bei einem gespeicherten Bericht aus. Lücken im Fenster, fehlende Quellenbelege, verspätete Ausgaben und unplausible Messungen verhindern die Wertung. Strenge Tageswertung und Lernen bleiben unabhängig.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0060"></a>
### REQ-EVA-0060 · Aktualität und Ausschlüsse des DC-Betriebsfensters

Der Tages-MAE-Sensor und die Diagnose müssen die Fensterfehler je Datum sowie gleich gewichtete Mittelwerte, Stundenabdeckung, Datenalter und Ausschlüsse über höchstens 14 abgeschlossene Ortskalendertage ausweisen.

**Abnahme** Zwei zugelassene Fenster mit −10 und +100 Wh ergeben 55 Wh MAE und +45 Wh Bias. Fehlt der Quellennachweis zu einer älteren Ausgabe, erscheint auch ohne gespeicherten Bericht `unverified_binding`. Teilvergleiche und zurückgezogene oder abgelaufene Tage zählen weder zum Mittel noch zum Bezugsdatum. Ohne zugelassene Fenster bleiben Fehler und Alter unbekannt.

**Bezug** §14.6 · UC-0013

<a id="req-eva-0061"></a>
### REQ-EVA-0061 · Historische AC-Tagesprüfung

Der Tagesvergleich muss die archivierte AC-Kurve mit der vorzeichenrichtigen Messung desselben abgeschlossenen Ortstags vergleichen und bei fehlender Zeit-, Wetter-, Quellen- oder Intervallbestätigung den Grund ausweisen.

**Abnahme** Tage mit 23 und 25 Stunden liefern bei vollständiger Deckung stündliche Soll-Ist-Paare und den Tagesfehler. Eine fehlende Fünfminutenmessung sperrt die Tagessumme. Eine fehlende AC-Kurve wird nie mit heutigem η ergänzt.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0062"></a>
### REQ-EVA-0062 · Zeitgerechte DC-Ausgaben nach Vorlauf

Die Integration muss bei aktivem Scoreboard frische Ausgaben für 15, 30, 60, 120, 360 und 1.440 Minuten Mindestvorlauf auf vorab geplanten Tageslichtviertelstunden je Serie getrennt festhalten.

**Abnahme** Eine Ausgabe um 09:00 UTC kann die Viertelstunde 09:15 für den kürzesten Vorlauf belegen. Eine Mikrosekunde später kommt dafür frühestens 09:30 infrage. Je Ziel bleibt die jüngste gültige Ausgabe mit ihren ursprünglichen Eingaben erhalten. Unbrauchbare Wetterintervalle, spätere Messmerkmale und fremde Serien dürfen keinen Wert ergänzen.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0063"></a>
### REQ-EVA-0063 · Gemeinsamer Soll-Ist-Vergleich der Prognosestufen

Jede Auswertung muss die DC-Energie vor Korrektur, nach langsamen Korrekturen und bei Ausgabe gegen dieselben vollständigen Messviertelstunden prüfen. Je Vorlauf müssen Anzahl, Abdeckung, MAE, Bias und WAPE sowie die zusätzliche Schnittmenge aller Vorläufe erkennbar sein.

**Abnahme** Drei eindeutige Fünfminutenwerte je Modul sind Pflicht. Eine fehlende Nachtkurve verhindert keine gültigen Kurzfristpaare. Eine spätere Dublette entzieht dem betroffenen Intervall die Wertung. Ein anhaltend unplausibler Kanal sperrt unabhängig von der Kanalreihenfolge den Tag. Nach Änderung der Modulleistung bleiben frühere Messbelege unverändert. Eine echte Null bleibt erhalten. Bei ausschließlich null gemessenen Wh ist WAPE unbekannt. Fehlt ein Vorlauf, zählt die Viertelstunde nur für die einzelnen belegten Vorläufe.

**Bezug** §15.2 · UC-0013

<a id="req-eva-0064"></a>
### REQ-EVA-0064 · Historischer Vergleich auf belegten Eingaben

Die lokale Auswertung muss bis zu 365 aufeinanderfolgende Ortstage aus archivierten Vorlaufexporten prüfen, fehlende Tage ausweisen und Kandidaten auf denselben belegten Ausgaben und Messwerten je Serie vergleichen.

**Abnahme** Bei einem gültigen Export in einem Jahresplan bleiben 364 Tage offen. Eine beschädigte Eingabe sperrt die Auswertung. Für die kurzen Vorläufe verwenden alle Persistenzvarianten ausschließlich zur Ausgabe bekannte Messmerkmale. Das Ergebnis kann kein Modell freischalten.

**Bezug** §21 · UC-0013
