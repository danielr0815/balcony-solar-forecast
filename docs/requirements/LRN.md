# LRN · Lernverfahren

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-lrn-0001"></a>
### REQ-LRN-0001 · Mehrdeutige Altbindung

Eine mehrdeutige alte Messbindung muss die betroffenen Messungen für Lernen und Bewertung sperren.

**Abnahme** Beim Laden eines vorhandenen Bindungskonflikts meldet ein Repair-Issue den betroffenen Entry, die Prognose bleibt verfügbar und der gespeicherte Lernstand bleibt erhalten.

**Bezug** §7.3 · UC-0001

<a id="req-lrn-0002"></a>
### REQ-LRN-0002 · Erhaltener Bias-Startwert

Ein abweichender Modellfingerprint muss bei allen Bias-Zellen die Kovarianz öffnen, n deckeln und den bisherigen Faktor als Startwert erhalten.

**Abnahme** Eine trainierte Zelle mit n oberhalb DAY_AHEAD_BIAS_RESEED_N behält θ, lädt RLS_INIT_COVARIANCE und hat nach dem Wechsel n gleich der Kappungsgrenze.

**Bezug** §7.7 · UC-0002

<a id="req-lrn-0003"></a>
### REQ-LRN-0003 · Neue Vergleichsevidenz

Ein Modellfingerprintwechsel muss Quantilring, Driftbeobachtungen und die bisherige temporäre Trainingssperre zurücksetzen.

**Abnahme** Nach dem Wechsel bleiben Archive, Ist-Werte, Rollbacks und bereits deaktivierte Schichten erhalten, während Quantil- und Driftfenster leer sind.

**Bezug** §7.7 · UC-0002

<a id="req-lrn-0004"></a>
### REQ-LRN-0004 · Uhrzeit als Rückfall

Der Nachttrainer darf Uhrzeit-Bins ausschließlich für fehlende Standortlänge verwenden.

**Abnahme** Bei gültiger Länge bestimmt der Solartagesabschnitt den Trainingsschlüssel und bei fehlender Länge verwendet der Nachttrainer die Uhrgrenzen.

**Bezug** §8 · UC-0010

<a id="req-lrn-0005"></a>
### REQ-LRN-0005 · Getrennte Lernschichten

Die Integration muss jede Korrekturschicht nach ihren eigenen Freigabe- und Begrenzungsregeln anwenden.

**Abnahme** Bei ausgeschalteter Shademap und aktivem Bias bleibt der Bias auf der dafür passenden Physikbasis wirksam und die Shademap liefert keinen Faktor.

**Bezug** §9 · UC-0010

<a id="req-lrn-0006"></a>
### REQ-LRN-0006 · Unabhängige Lernschalter

Shademap, Intraday und Day-ahead-Bias müssen getrennt umschaltbar sein.

**Abnahme** Das Abschalten allein des Intraday-Skalars lässt die anderen beiden Schalter unverändert und erzwingt Intraday-Faktor eins.

**Bezug** §9 · UC-0010

<a id="req-lrn-0007"></a>
### REQ-LRN-0007 · AC-gebundenes Eta

Die Eta-Kalibrierung muss von einer passenden AC-Messbindung abhängen.

**Abnahme** Ohne AC-Quelle bleibt der konfigurierte Wirkungsgrad wirksam und ein gespeicherter fremder Eta-Wert wird nicht angewandt.

**Bezug** §9 · UC-0010

<a id="req-lrn-0008"></a>
### REQ-LRN-0008 · Beam-referenzierte Shademap

Die Shademap muss modulweise Transmittanz aus gemessener Leistung abzüglich Modell-Diffusleistung geteilt durch ungegatete Modell-Beamleistung lernen.

**Abnahme** Bei 140 W Messwert, 40 W Diffus und 200 W ungegatetem Beam ist das Lernlabel 0,5.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0009"></a>
### REQ-LRN-0009 · Horizontwechsel innerhalb der Stunde

Die Shademap muss eine Stunde bei wechselnder Sicht über oder unter der Horizontkante oder einer Transmissionstreuung ab 0,20 aus Training und Nachbarschaftsvergleich ausschließen.

**Abnahme** Eine Stunde mit gleicher Horizontseite und gemessener Modelltransmission von 0,5 bis 0,7 wird ebenso ausgeschlossen wie eine Stunde mit Sichtwechsel über die Kante.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0010"></a>
### REQ-LRN-0010 · Schneegrenze der Geometrie

Die Shademap muss Stunden mit mehr als einem Zentimeter Schneehöhe in einer beteiligten Viertelstunde ausschließen.

**Abnahme** Ein einzelner Viertelstundenwert von 1,1 Zentimetern unterbindet das Shademap-Training dieser Stunde, während andere Wetterkorrekturen verfügbar bleiben.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0011"></a>
### REQ-LRN-0011 · Solarzellen der Shademap

Die Shademap muss Beobachtungen je Modul in 5-Grad-Azimut-, 2,5-Grad-Elevations- und getrennte Halbjahresbins einsortieren.

**Abnahme** Zwei am selben Sonnenstand beobachtete Werte vor und nach Sommersonnenwende werden getrennten Bins zugeordnet.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0012"></a>
### REQ-LRN-0012 · Adaptiver EMA-Start

Neue Shademap-Bins müssen mit dem größeren Gewicht aus 0,15 und dem Kehrwert der aktuellen Probenzahl einschließlich der neuen Probe aktualisiert werden.

**Abnahme** Zwei frische Proben mit 0,2 und 0,6 ergeben den Binwert 0,4.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0013"></a>
### REQ-LRN-0013 · Klarheits- und Beam-Gate

Das Shademap-Training muss ein elevationsabhängiges quasi-klares und gegenüber dem Nachbarslot stabiles Strahlungssignal mit modelliertem Beam oberhalb fünf Prozent der Modul-Wp verlangen.

**Abnahme** Eine sonst klare Stunde mit modelliertem Beam genau bei fünf Prozent der Modul-Wp wird verworfen.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0014"></a>
### REQ-LRN-0014 · Messseitige Klarheit

Das Shademap-Training muss Tage unterhalb der messseitigen Klarheitsschwelle ausschließen.

**Abnahme** Ein klar prognostizierter, aber im gemessenen Segment eindeutig trüber Tag verändert die Shademap nicht.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0015"></a>
### REQ-LRN-0015 · Zensierte Gruppenstunde

Die Shademap muss Gruppenstunden mit fehlenden Messmitgliedern oder Erreichen von 95 Prozent des konfigurierten DC-Clip-Punkts auslassen.

**Abnahme** In einer Zweiportgruppe reicht ein fehlender Port oder eine nachgewiesene Gruppensättigung aus, um die Stunde für beide Gruppenmodule auszulassen, während ein freies Modul lernfähig bleibt.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0016"></a>
### REQ-LRN-0016 · Deckungsgleiche Anlagenbasis

Anlagenbezogene Shademap-Vergleiche müssen auf beiden Seiten exakt dieselbe gemessene Modulmenge verwenden.

**Abnahme** Bei einem von zwei gemessenen Modulen wird nur die exakte archivierte Kurve dieses Moduls verglichen und bei fehlender Kurve bleibt der Vergleich offen.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0017"></a>
### REQ-LRN-0017 · Öffnen opaker Zellen

Eine opake Shademap-Zelle darf erst ab drei unterschiedlichen UTC-Beobachtungstagen desselben Moduls und Bins mit plausibler Transmittanz von 0,05 bis 1,1 geöffnet werden.

**Abnahme** Drei Proben desselben Tages öffnen die Zelle nicht und eine plausible dritte Probe an einem dritten Tag schon.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0018"></a>
### REQ-LRN-0018 · Transmittanzklemme

Die gelernte Transmittanz muss auf null bis 1,1 begrenzt werden.

**Abnahme** Ein rechnerisches Label oberhalb 1,1 erzeugt maximal 1,1 und ein negativer Rest unterhalb des Diffusmodells führt zu null.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0019"></a>
### REQ-LRN-0019 · Statischer Startprior

Die wirksame Shademap muss den gelernten Binwert mit dem statischen Prior anhand des Gewichts n geteilt durch n plus K mischen.

**Abnahme** Bei n gleich K beträgt das wirksame Tau das arithmetische Mittel aus Prior und gelerntem Bin und ohne Proben gilt der Prior.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0020"></a>
### REQ-LRN-0020 · Modulweise Speicherung

Shademap-Beobachtungen müssen trotz Gruppierung dauerhaft separat je Modul gespeichert werden.

**Abnahme** Zwei Module derselben Gruppe lernen zwei getrennte Zustände, die nach Auflösen der Gruppe einzeln verfügbar bleiben.

**Bezug** §9.2 · UC-0010

<a id="req-lrn-0021"></a>
### REQ-LRN-0021 · Gewichtetes Lesepooling

Der gelesene Gruppenwert muss über die Bin-Probenzahlen der Poolmitglieder gewichtet werden.

**Abnahme** Zwei Mitglieder mit n von jeweils zwei und sechs sowie Tau 0,2 und 0,6 ergeben vor Shrinkage Tau 0,5 und n gleich acht.

**Bezug** §9.2 · UC-0010

<a id="req-lrn-0022"></a>
### REQ-LRN-0022 · Legacy-Gruppenkanal

Ein vorhandener historischer Gruppenkanal muss beim Lesen als zusätzliche Poolquelle zählen.

**Abnahme** Zwei Modulkanäle und ein davon unterschiedlicher Legacy-Gruppenkanal tragen jeweils einmal zum Pool bei.

**Bezug** §9.2 · UC-0010

<a id="req-lrn-0023"></a>
### REQ-LRN-0023 · Paarweise Ähnlichkeit

Der Gruppenvorschlag muss je Modulpaar die über gemeinsame Bins gewichtete mittlere absolute Tau-Differenz berechnen.

**Abnahme** Für zwei gemeinsame Bins gelten jeweils die kleineren beider Probenzahlen als Gewichte und einzelne nicht gemeinsame Bins beeinflussen das Ergebnis nicht.

**Bezug** §9.3 · UC-0010

<a id="req-lrn-0024"></a>
### REQ-LRN-0024 · Ähnlichkeitsschwellen

Der Gruppenvorschlag muss Mindestzahl gemeinsamer Bins und maximal erlaubte mittlere Tau-Differenz prüfen.

**Abnahme** Ein Paar mit zu wenigen gemeinsamen Bins meldet insufficient_data und ein Paar mit genau ausreichender Binzahl und Differenz gleich dem Maximum gilt als ähnlich.

**Bezug** §9.3 · UC-0010

<a id="req-lrn-0025"></a>
### REQ-LRN-0025 · Complete Linkage

Der Gruppenvorschlag darf zwei Gruppen nur verbinden, wenn jedes Kreuzpaar ähnlich ist.

**Abnahme** Sind A und B sowie B und C ähnlich, A und C aber verschieden, entsteht keine Dreiergruppe.

**Bezug** §9.3 · UC-0010

<a id="req-lrn-0026"></a>
### REQ-LRN-0026 · Flüchtiger Intraday-Skalar

Der Intraday-Skalar muss nach Neustart oder Reload neutral beginnen und darf nicht als Zustand persistiert werden.

**Abnahme** Nach einem Reload eines zuvor von eins abweichenden Laufs steht der servierte Startfaktor vor neuer Evidenz bei eins und im Store fehlt ein Skalarzustand.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0027"></a>
### REQ-LRN-0027 · Live-Grenze bei fünf Wh

Der Live-Sampler muss bei sonst gültigen Daten einen Slot mit genau fünf Wh modellierter Energie aufnehmen.

**Abnahme** Ein geeigneter Live-Slot mit 5 Wh liefert ein Sample und derselbe Slot mit 4,99 Wh liefert keines.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0028"></a>
### REQ-LRN-0028 · Recorder-Grenze über fünf Wh

Die Recorder-Rekonstruktion muss je Slot mehr als fünf Wh modellierte Energie fordern.

**Abnahme** Bei sonst gültigen Recorderwerten wird ein modellierter Slot mit genau 5 Wh ausgelassen und ein Slot mit 5,05 Wh ist zulässig.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0029"></a>
### REQ-LRN-0029 · Identische Module im Verhältnis

Messung und Prognose müssen im Intraday-Sample dieselbe vorhandene Modulmenge verwenden.

**Abnahme** Bei Ausfall eines von zwei Modulen stammt der modellierte Nenner nur vom weiterhin gültig gemessenen Modul und keine aggregierte DC-Anzeige ersetzt fehlende Modulwerte.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0030"></a>
### REQ-LRN-0030 · Rearm-Abdeckung

Der Intraday-Skalar muss nach Rekonstruktion neutral bleiben, solange keine 120 Minuten aus verschiedenen verwertbaren Viertelstunden belegt sind.

**Abnahme** Sieben verwertbare Viertelstunden liefern nach dem Wiederanlauf exakt den Neutralwert und acht gleichmäßig geeignete Viertelstunden können einen davon abweichenden Faktor liefern.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0031"></a>
### REQ-LRN-0031 · Vor-Intraday-Referenz

Die Intraday-Modellreferenz muss aus der exakten Slow-only-Modulkurve multipliziert mit eingefrorenem Day-ahead-Faktor entstehen.

**Abnahme** Bei 100 Wh RAW, 50 Wh Slow-only, θ gleich 0,8 und 40 Wh Messung ist das Verhältnis eins unabhängig vom bisherigen Intraday-Skalar.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0032"></a>
### REQ-LRN-0032 · Zensierte Intraday-Samples

Der Intraday-Sampler muss ab 95 Prozent der konfigurierten Gruppengrenze oder bei Modell-Clipping mit unvollständiger Messung auf ein Verhältnis verzichten.

**Abnahme** Ein gemessener Grenzfall bei 95 Prozent wird übersprungen und ein eindeutig zuordenbares Defizit unterhalb der Grenze bleibt mit der Vor-Clamp-Referenz lernbar.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0033"></a>
### REQ-LRN-0033 · Elevationsschwelle

Live-Sampling und Recorder-Rekonstruktion müssen Viertelstunden mit Sonnenhöhe unter fünf Grad an der Slotmitte auslassen.

**Abnahme** Eine sonst gültige Viertelstunde bei 4,9 Grad erzeugt auf beiden Pfaden kein Sample.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0034"></a>
### REQ-LRN-0034 · Neutraler Energieboden

Die reguläre Intraday-Aggregation muss Samples auslassen, wenn Messung und Modell beide unter 25 Wh liegen.

**Abnahme** Messung 1 Wh bei Modell 24 Wh wird ausgelassen und Messung 1 Wh bei Modell 25 Wh bleibt berücksichtigt, sofern die übrigen Gates erfüllt sind.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0035"></a>
### REQ-LRN-0035 · Energie- und Altersgewichtung

Die reguläre Aggregation muss Samples mit modellierter Energie mal exponentiellem Altersgewicht gewichten.

**Abnahme** Bei zwei gleich alten Samples trägt ein Slot mit 200 Wh viermal so viel Gewicht wie einer mit 50 Wh.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0036"></a>
### REQ-LRN-0036 · Ausreißergrenze

Das einzelne Intraday-Verhältnis muss vor der Aggregation nach oben auf 2,5 begrenzt werden.

**Abnahme** Ein Verhältnis von 100 bewirkt mit gleichen anderen Samples denselben kombinierten Faktor wie ein Verhältnis von 2,5.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0037"></a>
### REQ-LRN-0037 · Begrenzter Skalar

Der berechnete Intraday-Skalar muss zwischen 0,25 und 2,5 liegen.

**Abnahme** Ein ausschließlich aus gültigen Nullmessungen bestehendes Fenster ergibt 0,25 und konsistent hohe Verhältnisse ergeben höchstens 2,5.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0038"></a>
### REQ-LRN-0038 · Ratenbegrenzung

Der servierte Intraday-Skalar darf sich pro Recompute-Tick maximal um 0,15 ändern.

**Abnahme** Bei Zielwert 2,5 startet die Folge nach Reload von 1,0 und erreicht beim ersten Tick höchstens 1,15.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0039"></a>
### REQ-LRN-0039 · RLS je Zelle

Der Day-ahead-Lerner muss pro Wolkenklasse und solarem Tagesabschnitt einen RLS-Biasfaktor führen.

**Abnahme** Ein Training einer klaren Morgenzelle ändert bei gleicher sonstiger Evidenz den Faktor einer bedeckten Mittagszelle nicht.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0040"></a>
### REQ-LRN-0040 · Einheitliches Stundenlabel

Bias und Quantile dürfen eine Stunde nur bei vier verwendbaren Viertelstunden mit derselben Wolkenklasse, bei neuen Ausgaben derselben Wetterlage und demselben solaren Tagesabschnitt trainieren.

**Abnahme** Eine Stunde mit drei klaren und einer bedeckten Viertelstunde bleibt für beide Zelltrainings unbenutzt.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0041"></a>
### REQ-LRN-0041 · Passende Bias-Trainingsbasis

Der Day-ahead-Bias muss gegen exakt gemessene Slow-only-Module vor Anwendung des Biasfaktors lernen.

**Abnahme** Bei einer vorhersagenden Shademap und passenden Messwerten trainiert die Zelle Richtung eins, obwohl RAW von der Messung abweicht.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0042"></a>
### REQ-LRN-0042 · Mindestenergie der Biaszelle

Eine Biaszelle darf erst bei modellierter Tagesabschnittsenergie oberhalb RLS_MIN_DAY_SECTION_MODELED_WH trainieren.

**Abnahme** Ein Aggregat genau auf der Schwelle ändert n nicht und ein zulässiges Aggregat knapp oberhalb erhöht n.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0043"></a>
### REQ-LRN-0043 · Mindestbelegung der Biaszelle

Eine Biaszelle muss bis zum Erreichen von RLS_MIN_SAMPLES trainierten Tagen neutral servieren.

**Abnahme** Bei einem Tag unter dem Grenzwert liefert get_bias exakt DAY_AHEAD_BIAS_NEUTRAL und ab dem Grenzwert den gespeicherten Faktor.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0044"></a>
### REQ-LRN-0044 · Biasgrenzen

Das RLS-Ergebnis muss innerhalb DAY_AHEAD_BIAS_MIN und DAY_AHEAD_BIAS_MAX bleiben.

**Abnahme** Auch eine wiederholt extrem niedrige oder hohe Messung lässt θ nicht unter die untere oder über die obere Bandkante laufen.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0045"></a>
### REQ-LRN-0045 · Deaktivierter Bias

Ein automatisch durch Drift deaktivierter Day-ahead-Bias darf weder zur Ausgabe beitragen noch weiter trainieren.

**Abnahme** Eine ansonsten geeignete neue Messung lässt die betroffene Biaszelle unverändert und die ausgegebene Kurve behält Faktor eins.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0046"></a>
### REQ-LRN-0046 · Abhängige Lernbasis

Ein Wechsel der Shademap-Schicht muss die Bias-Kovarianz öffnen und abhängigen Quantilzustand und Drift bei Basiswechsel neu starten.

**Abnahme** Nach Ausschalten der Shademap behält θ seinen Startwert, seine Kovarianz springt zum Anfangswert und der Quantilring ist leer.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0047"></a>
### REQ-LRN-0047 · Gepaarte Eta-Kalibrierung

Die Integration muss standortweit den Wechselrichterwirkungsgrad als adaptiven EMA stündlicher gepaarter Gesamt-AC-zu-Gesamt-DC-Verhältnisse lernen.

**Abnahme** Bei einer zulässigen ersten Stunde mit 480 Wh AC und 500 Wh DC beträgt die erste Schätzung 0,96.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0048"></a>
### REQ-LRN-0048 · Gruppenweiser Eta-Clip-Ausschluss

Die Eta-Kalibrierung muss eine Stunde auslassen, sobald eine Gruppe 90 Prozent ihrer AC-Grenze erreicht.

**Abnahme** Eine Gruppe an der 90-Prozent-Grenze sperrt die Probe trotz deutlicher Reserve in einer anderen Gruppe.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0049"></a>
### REQ-LRN-0049 · Mindestlast für Eta

Die Eta-Kalibrierung muss mindestens 100 W summierte DC-Leistung in der Stunde verlangen.

**Abnahme** Eine sonst gültige Probe bei genau 100 W wird verwendet und eine bei 99,9 W nicht.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0050"></a>
### REQ-LRN-0050 · Vollständiger Eta-Nenner

Die Eta-Kalibrierung muss je Paar vollständige DC-Messwerte aller Module verlangen.

**Abnahme** Der Ausfall eines DC-Ports unterbindet das Lernen aus der betroffenen Stunde trotz vorhandener AC-Messung.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0051"></a>
### REQ-LRN-0051 · Plausibler Eta-Bereich

Die Eta-Kalibrierung muss Messverhältnisse außerhalb 0,90 bis 0,99 verwerfen.

**Abnahme** Ein Verhältnis 1,01 erhöht die Stichprobenzahl nicht und lässt einen zuvor gültigen Eta-Wert unverändert.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0052"></a>
### REQ-LRN-0052 · Eta-Mindestbelegung

Gelerntes Eta darf erst ab zwanzig geeigneten Stunden statt des konfigurierten Wirkungsgrads angewandt werden.

**Abnahme** Bei n gleich 19 gilt das Gruppen-Eta und bei n gleich 20 der gültig gelernte Wert.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0053"></a>
### REQ-LRN-0053 · Quellenbezogene Eta-Evidenz

Der Eta-Lernzustand muss an die AC-Quelle einschließlich deren Vorzeichenkonvention gebunden sein.

**Abnahme** Das Ersetzen der Quelle oder Ändern der Polarität setzt die wirksame Eta-Evidenz auf den Konfigurationswert zurück und verarbeitet Lernzeitpunkte unabhängig für die neue Quelle.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0054"></a>
### REQ-LRN-0054 · Entkoppelte Nachtverarbeitung

Der Nachtjob muss die archivierte Ausgabe mit den Belegen des abgeschlossenen Zieltags verarbeiten und seine Teilschritte unabhängig ausführen.

**Abnahme** Ein vorzeitig fehlschlagender Trainingsschritt verhindert weder die Verarbeitung späterer Tage noch die unabhängig mögliche Wertung.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0055"></a>
### REQ-LRN-0055 · Vollständige Site-Stunden

Eine Site-Iststunde muss auf der Schnittmenge der Stunden aller konfigurierten DC-Kanäle beruhen.

**Abnahme** Fehlt in einer von zwei konfigurierten Messreihen ein Stundenwert, fällt die komplette Site-Iststunde weg und ein fremder Altkanal ersetzt den fehlenden Wert nicht.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0056"></a>
### REQ-LRN-0056 · Tageslichtabdeckung

Die Nachtverarbeitung muss für die Tagesabdeckung ausschließlich geometrisch erwartete Tageslichtstunden des lokalen Zieltags zählen.

**Abnahme** Zusätzliche vollständige Nachtstunden gleichen eine fehlende erwartete Tageslichtstunde nicht aus.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0057"></a>
### REQ-LRN-0057 · Belegte Modellstunden

Für neue Lerndaten muss die archivierte Stunde vier bekannte Wetterviertelstunden und verifizierte Messung belegen.

**Abnahme** Eine Modellstunde mit nur drei bekannten Viertelstunden wird auch bei vollständiger Recordermessung nicht neu trainiert oder bewertet.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0058"></a>
### REQ-LRN-0058 · Kompatible Modellidentität

Die Nachtverarbeitung muss Ausgaben mit unpassender oder ungültiger Modellidentität für prognosebezogenes Training und Drift sperren.

**Abnahme** Nach Geometriewechsel oder bei ungültigem gespeicherten Hash bleiben Lerner und neue Driftbeobachtungen von der alten Ausgabe unberührt.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0059"></a>
### REQ-LRN-0059 · Kompatible Korrekturbasis

Die Nachtverarbeitung muss die bei Ausgabe freigegebenen Korrekturschichten als Lernbasis festhalten.

**Abnahme** Wird die Korrekturbasis nach Ausgabe gewechselt, kann die alte Ausgabe noch zur Bewertung, aber nicht mehr zum Nachtraining oder Driftupdate beitragen.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0060"></a>
### REQ-LRN-0060 · Nachholfenster

Das Nachttraining muss die letzten drei abgeschlossenen lokalen Tage bis gestern in aufsteigender Datumsfolge auf offene Teilschritte prüfen.

**Abnahme** Eine offene ältere Lücke wird trotz neuerem verarbeiteten Tag erneut geprüft und ein vier Tage alter Ausfall bleibt außerhalb des Fensters.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0061"></a>
### REQ-LRN-0061 · Idempotente Teilschritte

Jeder erfolgreich abgeschlossene Lernteilschritt darf pro Zieldatum nur einmal in seinen Lernzustand einfließen.

**Abnahme** Ein nachträglich vollständiger Recorderabruf kann die Wertung ergänzen, ohne bereits trainierte Bias-, Shademap- oder Eta-Zustände erneut zu aktualisieren.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0062"></a>
### REQ-LRN-0062 · Effektiver Ausgabezeitpunkt

Die Nachtverarbeitung muss für Ausgabeeignung den Zeitpunkt der ursprünglichen wirksamen Ausgabe verwenden.

**Abnahme** Eine früh ausgegebene Kurve bleibt bei später Archivsicherung geeignet und eine erstmals nach 06 Uhr lokal ausgegebene Kurve bleibt archiviert, ohne für Day-ahead oder Scoreboard zu zählen.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0063"></a>
### REQ-LRN-0063 · Produktion vor Ausgabe

Nachgewiesene Produktion vor effektiver Ausgabe muss neues Day-ahead-Lernen, Drift und Score ausschließen.

**Abnahme** Ein späterer positiver Messnachtrag vor Ausgabe entfernt vorhandenen Score, Driftwert und zugehörigen Verlustbeleg.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0064"></a>
### REQ-LRN-0064 · Ungeklärter Mitternachtsrand

Die Nachtverarbeitung muss bei ungeklärtem Produktionsbeginn im führenden Ortsmitternachtsfragment neue Lern- und Wertungsschritte zurückstellen.

**Abnahme** Ein altes Archiv ohne ausreichenden Beleg verliert bestehende Wertungen nicht und eine später wieder vollständig belegte Nullenergie vor Ausgabe kann neu bewertet werden.

**Bezug** §9.7 · UC-0010

<a id="req-lrn-0065"></a>
### REQ-LRN-0065 · Schutz vor falschen Labels

Ein eingefrorener positiver Messwert, verletzte Energie-Monotonie, Messkanalausfall oder ein unplausibler Stundenwert muss den ganzen Tag für beide geometrischen Lerner sperren.

**Abnahme** Ein Tag mit einem konfigurierten Kanal ohne verwertbare Tagesabdeckung verändert weder Shademap noch Day-ahead-Bias.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0066"></a>
### REQ-LRN-0066 · Eingefrorene Werte und Lücken

Die Erkennung eingefrorener Stundenwerte muss bei jeder fehlenden UTC-Stunde eine neue Serie beginnen.

**Abnahme** Zwei durch eine Lücke getrennte gleiche positive Serien unterhalb des Grenzwerts lösen gemeinsam keine Freeze-Markierung aus.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0067"></a>
### REQ-LRN-0067 · Datierte Verlustserie

Die automatische Drift-Abschaltung muss auf belegten Verlusturteilen für aufeinanderfolgende lokale Kalendertage beruhen.

**Abnahme** Eine Lücke im Verlustkalender unterbricht die Serie und ein alter undatierter Zähler reicht nicht zur Abschaltung.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0068"></a>
### REQ-LRN-0068 · Schichtbezogene Drift

Ein Verlust soll nur der Schicht zugerechnet werden, deren Kurve ihre eigene Referenz relativ und absolut ausreichend verfehlt.

**Abnahme** Verliert korrigiert gegen Slow-only, während Slow-only RAW übertrifft, verschlechtert sich allein die Day-ahead-Verlustfolge.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0069"></a>
### REQ-LRN-0069 · Automatischer Rücksetzpunkt

Eine automatisch abgeschaltete Schicht muss den letzten belegten Zustand vor der Verlustserie wiederherstellen und den Quantilring leeren.

**Abnahme** Beim ausgelösten Rollback entspricht die abgeschaltete Schicht dem Snapshot vor dem ersten Verlusttag und der Quantilring ist leer.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0070"></a>
### REQ-LRN-0070 · Persistente Kollapssperre

Ein Anlagenkollaps muss den Tag für persistente geometrische Lerner, Quantile, Drift und Score sperren.

**Abnahme** Bei nahezu null auf allen Messkanälen und hoher Prognose bleiben diese Zustände unverändert, auch nach einem Neustart vor Tagesende.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0071"></a>
### REQ-LRN-0071 · Manueller gemeinsamer Rollback

Die Rollback-Aktion muss Bias, Shademap und Quantilzustand auf denselben gespeicherten Stand zurücksetzen.

**Abnahme** Nach Aufruf entsprechen diese drei Zustände dem gewählten Ring-Snapshot und Eta, Intraday sowie Laufzeitschalter behalten ihre aktuellen Werte.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0072"></a>
### REQ-LRN-0072 · Anlaufschutz für Meldungen

Die Verwurfssträhne darf nur einmal je neuem Tag mit einer zuvor ausgelieferten Prognose wachsen.

**Abnahme** Weder ein Vorinstallationstag ohne Archiv noch die zweite Prüfung desselben verworfenen Archivtages erhöht den Zähler.

**Bezug** §10 · UC-0014

<a id="req-lrn-0073"></a>
### REQ-LRN-0073 · Begrenzte Bias-Rücksetzung

reset_day_ahead_bias darf ausschließlich die gelernten θ-Zellen löschen.

**Abnahme** Nach Reset sind die θ-Zellen leer und Shademap, Konfigurationsschalter, Driftzustand und Rücksetzring entsprechen dem früheren Stand.

**Bezug** §19 · UC-0015

<a id="req-lrn-0083"></a>
### REQ-LRN-0083 · Gültige Energie für Bias-Anwendung

Die Bias-Anwendung muss negative oder nicht endliche Eingangsenergien auf null setzen.

**Abnahme** Sowohl −50 Wh als auch NaN ergeben 0 Wh.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0084"></a>
### REQ-LRN-0084 · Zeitstempelbasierte Intraday-Kurve

Die Intraday-Kurvenanwendung muss ISO-Stunden einschließlich UTC-Z-Suffix verarbeiten und Werte vor dem aktuellen Zeitpunkt unverändert übernehmen.

**Abnahme** Eine vergangene Stunde bleibt unverändert und der sonst gleiche aktuelle Z-Schlüssel erhält den vollen Faktor.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0085"></a>
### REQ-LRN-0085 · Eigenständige Intraday-Ausgabekurve

Die Intraday-Anwendung muss eine neue Kurve erzeugen und das übergebene Mapping während der Skalierung unverändert lassen.

**Abnahme** Der unveränderte Originalwert bleibt nach der Skalierung erhalten, auch bei neutralem Faktor sind Eingabe und Ausgabe separate Mappings.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0086"></a>
### REQ-LRN-0086 · Intraday-Kurvenformat

Die Intraday-Kurvenanwendung muss eine Eingabe ohne Dict-Form als leere Kurve behandeln.

**Abnahme** Eine Eingabe None ergibt ein leeres Dict.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0087"></a>
### REQ-LRN-0087 · Unverwertbare Intraday-Kurveneinträge

Die Intraday-Kurvenanwendung muss Einträge mit unlesbarem Zeitstempel oder nicht endlicher Leistung unverändert übernehmen.

**Abnahme** Ein nicht lesbarer Zeitstempel behält seinen Wert und ein NaN an einem lesbaren Zeitstempel bleibt NaN.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0088"></a>
### REQ-LRN-0088 · Verwertbares Intraday-Zeitfenster

Der Intraday-Kern muss zukünftige Samples und Samples außerhalb seines Rückblickfensters aussortieren und ohne verwertbare Stichprobe den Neutralwert liefern.

**Abnahme** Nur zukünftige oder zu alte Daten ergeben 1, während ein gültiger Slot neben einem zukünftigen Slot den Faktor allein bestimmt.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0089"></a>
### REQ-LRN-0089 · Intraday-Eingangsgültigkeit

Der Intraday-Kern muss Samples mit nicht endlichen Werten, zu kleiner Modellenergie oder nicht positivem Modell-Klarheitsindex von der Quotientenbildung ausschließen.

**Abnahme** Ein ungültiger Slot beeinflusst den aus einem gültigen Slot bestimmten Faktor unabhängig von seiner Messenergie nicht.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0090"></a>
### REQ-LRN-0090 · Intraday-Verhältnis aus DC-Energien

Bei gleichen gültigen Mess-Modell-Verhältnissen muss der Intraday-Skalar ohne Eingriff einer Grenze dieses Verhältnis zurückgeben.

**Abnahme** Gleichartige Slots mit den Verhältnissen 0,6 oder 1,4 liefern jeweils den entsprechenden Faktor.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0091"></a>
### REQ-LRN-0091 · RLS-Konvergenz

Ein wiederholt beobachtetes konstantes positives DC-Verhältnis innerhalb des Bias-Bands muss den Bias in der beobachteten Zelle gegen dieses Verhältnis lernen lassen.

**Abnahme** Konstante Verhältnisse von 0,7 und 1,2 ergeben reife, positive Biasfaktoren innerhalb 0,02 des jeweiligen Verhältnisses und stabile endliche Kovarianzen.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0092"></a>
### REQ-LRN-0092 · Ablehnung ungültiger RLS-Beobachtungen

Das RLS-Training muss Beobachtungen mit fehlender gültiger Energie oder unbekannter Zellklassifikation überspringen.

**Abnahme** Null-Modellenergie, nicht endliche Energie oder eine nicht definierte Klassifikation legen keine neue Zelle an.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0093"></a>
### REQ-LRN-0093 · Unabhängiger RLS-Folgezustand

Ein RLS-Trainingslauf muss einen neuen Zustand mit unveränderter Schemaversion erzeugen und den Eingabezustand unverändert lassen.

**Abnahme** Nach einem gültigen Beispiel enthält die ursprüngliche Zellentabelle weiter keine Zellen und die Ausgangsversion bleibt erhalten.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0094"></a>
### REQ-LRN-0094 · Uhrzeitgrenzen des Rückfalls

Der Uhrzeit-Rückfall muss die Morgen-, Mittags- und Nachmittagsklasse an 10 und 14 Uhr trennen und ganzzahlige Stunden in den Tagesbereich falten.

**Abnahme** Eine Stunde 25 zählt zum Morgen, −1 zum Nachmittag und ungültige Eingabetypen ergeben eine definierte Klasse.

**Bezug** §8 · UC-0010

<a id="req-lrn-0095"></a>
### REQ-LRN-0095 · Komponentenbilanz der Lernkurve

Die Engine muss Beam- und Diffusleistung je Slot so fortführen, dass ihre Summe der korrigierten DC-Modulleistung entspricht.

**Abnahme** Die komponentenweise Summe stimmt vor und nach einer aktiven Korrektur oder Gruppenbegrenzung mit der DC-Modulleistung überein.

**Bezug** §9 · UC-0010

<a id="req-lrn-0096"></a>
### REQ-LRN-0096 · Unabhängige RAW-Referenz

Die Engine muss die RAW-Kurve unabhängig von aktiven Lernern berechnen und bei fehlender oder neutraler Korrektur identische RAW- und korrigierte Werte liefern.

**Abnahme** Dieselben Wetterdaten liefern bei aktiver Skalierung dieselbe RAW-Kurve wie ohne Lerner, bei Faktor eins stimmen RAW und korrigierte Leistung überein.

**Bezug** §9 · UC-0010

<a id="req-lrn-0097"></a>
### REQ-LRN-0097 · Ungültiger Slotfaktor

Die Engine muss bei nicht numerischem oder fehlerhaftem Slotfaktor auf den Neutralfaktor zurückfallen.

**Abnahme** Ein String oder eine Exception des Slot-Hooks lässt die DC-Kurve unverändert.

**Bezug** §9 · UC-0010

<a id="req-lrn-0098"></a>
### REQ-LRN-0098 · Slotfaktor auf korrigierter Kurve

Die Engine muss die korrigierte DC-Leistung unterhalb der Kappung mit einem gültigen Slotfaktor multiplizieren.

**Abnahme** Ein Faktor null löscht den korrigierten Slot, ein Faktor zwei verdoppelt ihn bis zur Grenze, die RAW-Kurve bleibt gleich.

**Bezug** §9 · UC-0010

<a id="req-lrn-0099"></a>
### REQ-LRN-0099 · Verwertbare Eta-Beobachtung

Ein Eta-Beobachtungsquotient muss auf einem endlichen AC- und positiven endlichen DC-Paar beruhen.

**Abnahme** Negative oder fehlende DC-Energie und NaN beziehungsweise Unendlich werden verworfen.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0100"></a>
### REQ-LRN-0100 · Eta-Quotient vor Evidenzfilter

Die Zulässigkeitsprüfung einer gepaarten Eta-Stunde muss den ungeklemmten Quotienten an den späteren Plausibilitätsfilter übergeben.

**Abnahme** Ein unterlastungsfreies und ungeclipptes Paar mit einem Verhältnis von 0,5 liefert den Quotienten 0,5, der die anschließende Evidenzprüfung nicht besteht.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0101"></a>
### REQ-LRN-0101 · Eta-Arithmetik beim Lernen

Die Eta-Kalibrierung muss den ersten gültigen Wert als Startwert nehmen, die ersten zehn Werte arithmetisch mitteln und anschließend mit Faktor 0,1 exponentiell gewichten.

**Abnahme** Zehn gleiche Werte erhalten das Niveau und nach dem elften Messwert entspricht der Schritt zehn Prozent der Differenz.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0102"></a>
### REQ-LRN-0102 · Keine Eta-Änderung ohne Evidenz

Eine Eta-Aktualisierung muss ohne verwertbaren Quotienten den unveränderten Zustand zurückgeben.

**Abnahme** Leere, nicht endliche oder fehlerhaft geformte Beobachtungen erhöhen die Zahl gültiger Beobachtungen nicht.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0103"></a>
### REQ-LRN-0103 · Geklemmtes Eta bei Laden und Ausgabe

Das gelernte Eta muss in der Ausgabe und nach Aktualisierung im zulässigen Wirkungsgradband bleiben.

**Abnahme** Ein gespeicherter Wert außerhalb des Bands wird beim Servieren begrenzt, und ein gültiges neues Sample bringt den gespeicherten Wert in das Band.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0104"></a>
### REQ-LRN-0104 · Legacy-Kanalwahl

Die Legacy-Kanalwahl muss für gruppierte Module den Gruppenbezeichner und für freie Module die Modulidentität liefern.

**Abnahme** Ein Modul mit Pool south liefert south, ein ungruppiertes Modul M2 liefert M2.

**Bezug** §9.2 · UC-0010

<a id="req-lrn-0105"></a>
### REQ-LRN-0105 · Stabiler Vorschlagsname

Ein Verschattungsgruppenvorschlag muss als Vorschlagsnamen den Modulbezeichner des ersten Mitglieds in der Konfigurationsreihenfolge verwenden.

**Abnahme** Die ähnliche Gruppe [C, A, B] erhält den Vorschlagsnamen C.

**Bezug** §9.3 · UC-0010

<a id="req-lrn-0106"></a>
### REQ-LRN-0106 · Sichere Beam-Transmissionsableitung

Die Beam-Transmissionsableitung muss eine fehlende positive Referenz ablehnen und bei ungültiger Messenergie einen neutralisierten Messwert verwenden.

**Abnahme** Nicht endlicher, negativer oder fehlender Beam liefert keine Stichprobe und eine NaN-Messung liefert bei gültiger Beam-Referenz null Transmission.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0107"></a>
### REQ-LRN-0107 · Unabhängiger Shademap-Folgezustand

Ein Shademap-Update muss einen eigenständigen Folgezustand erzeugen und die vorherigen Zellen unverändert lassen.

**Abnahme** Nach zwei Aktualisierungen enthalten ursprünglicher, erster und zweiter Zustand null, eins und zwei Beobachtungen.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0108"></a>
### REQ-LRN-0108 · Wirkungsgrad in Kurven-Audit und Archiv

Das Kurven-Audit muss die Herkunft des angewandten Wirkungsgrads nennen. Das Archiv muss die ausgegebene AC-Kurve und bei gemeinsamem Wirkungsgrad dessen Wert bewahren.

**Abnahme** Bei unterschiedlichen Gruppenwirkungsgraden meldet das Audit mixed_config, bei einheitlicher Konfiguration config. Die Archivabfrage liefert dieselbe AC-Kurve und kennzeichnet den gespeicherten η-Wert mit snapshot oder einen fehlenden gemeinsamen Wert mit unavailable.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0109"></a>
### REQ-LRN-0109 · Erste Fingerprint-Speicherung

Beim ersten Erfassen eines Modellfingerprints muss das Setup den Hash erfassen und vorhandene gültige Bias-Evidenz erhalten.

**Abnahme** Ein bisher nicht gespeicherter Fingerprint wird gesetzt und n, Kovarianz und Reparaturmeldungen bleiben unverändert.

**Bezug** §7.7 · UC-0002

<a id="req-lrn-0110"></a>
### REQ-LRN-0110 · Begrenzte Drift-Evidenz

Die Drift-Auswertung muss die gespeicherten Tagesfehler auf das festgelegte Rückblickfenster beschränken.

**Abnahme** Nach mehr ausgewerteten Tagen als DRIFT_WINDOW_DAYS enthält der Zustand höchstens DRIFT_WINDOW_DAYS Einträge.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0111"></a>
### REQ-LRN-0111 · Unabhängige Eta-Fehlerbehandlung

Ein Fehler beim Lesen der AC-Stundenmessung darf die bestehende Eta-Kalibrierung nicht verändern.

**Abnahme** Eine Recorder-Exception belässt den zuvor gültigen Kalibrierungszustand unverändert.

**Bezug** §9.6 · UC-0010

<a id="req-lrn-0112"></a>
### REQ-LRN-0112 · Eindeutige Intraday-Viertelstunden

Die Wiederanlaufrekonstruktion muss die aktuell live erfasste Viertelstunde aus der rückwirkenden Stichprobe auslassen.

**Abnahme** Die aktuelle Viertelstunde ist nach Recorder-Wiederanlauf und Live-Sampling genau einmal im Ring vorhanden.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0113"></a>
### REQ-LRN-0113 · Rollback ohne Rücksetzpunkt

Ein manueller Lerner-Rollback muss ohne vorhandenen Rücksetzpunkt einen Fehler melden.

**Abnahme** Der Aufruf bei leerem Snapshot-Ring löst ValueError aus.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0114"></a>
### REQ-LRN-0114 · Neutraler Intraday-Ausgang bei nicht unterstützter Aggregation

Eine nicht unterstützte Intraday-Aggregation muss den effektiven Skalar auf neutral setzen.

**Abnahme** Eine NotImplementedError-Ausnahme bei sonst geeigneten Live-Daten hinterlässt Skalar 1.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0115"></a>
### REQ-LRN-0115 · Unverwertbarer Shademap-Kanal

Das stundenbasierte Shademap-Training muss fehlende Modulbindungen und nicht unterstützte Bin-Updates ohne Änderung des bisherigen Zustands behandeln.

**Abnahme** Eine unbekannte Modul-ID oder eine NotImplementedError-Ausnahme beim Aktualisieren des einzigen gültigen Samples erzeugt keinen Bin.

**Bezug** §9.1 · UC-0010

<a id="req-lrn-0116"></a>
### REQ-LRN-0116 · Fingerprint-Abgleich ohne vorhandenen Speicherzugriff

Der Setup-Abgleich muss ohne unterstützte Store-Zugriffe auf einen Reseed verzichten.

**Abnahme** Ein Stub ohne Fingerprint-Zugriffe löst keine Änderung des Bias-Zustands aus.

**Bezug** §7.7 · UC-0002

<a id="req-lrn-0117"></a>
### REQ-LRN-0117 · Positive eingefrorene Messreihe

Die Frozen-Erkennung muss eine hinreichend lange gleichbleibende positive Stundenfolge verwerfen.

**Abnahme** Eine genügend lange Folge bei 180 W gilt als eingefroren, eine gleich lange Nullfolge oder variierende Folge bleibt davon unberührt.

**Bezug** §9.8 · UC-0010

<a id="req-lrn-0118"></a>
### REQ-LRN-0118 · Bootstrap-Geometrie der Messkanäle

Der Bootstrap muss geeignete Stundenmessungen als geometrische Evidenz je zugeordnetem Modul speichern.

**Abnahme** Ein geeigneter klarer Tag erzeugt plausible Shade-Bins in den gemessenen Frontmodulen, während ein ungemessener Nachbar keinen eigenen Bin erhält.

**Bezug** §12.4 · UC-0012

<a id="req-lrn-0119"></a>
### REQ-LRN-0119 · Anhaltendes Schwachlicht

Bei weniger als acht regulär nutzbaren Viertelstunden darf nur ein aktuelles, lückenloses Schwachlichtfenster nach §9.4 eine gedämpfte Intraday-Korrektur liefern.

**Abnahme** Acht Viertelstunden mit je 20 Wh Messung und 10 Wh Modell ergeben 1,5. Lücken, veraltete Fenster und widersprüchliche Richtungen ergeben 1,0. Die reguläre Aggregation hat Vorrang.

**Bezug** §9.4 · UC-0009

<a id="req-lrn-0120"></a>
### REQ-LRN-0120 · Begrenzte nächtliche Lernschritte

Bei ausdrücklich gewählter Schrittbegrenzung muss die nächtliche RLS-Aktualisierung jeder bereits anwendbaren Zelle die Änderung ihres Faktors je akzeptierter Tagesbeobachtung auf ±0,15 begrenzen. Kovarianz, Zählung, Ablehnungsregeln und globales Faktorband bleiben erhalten.

**Abnahme** Nach Wiederöffnung mit θ = 0,5 liefert ein Beobachtungsverhältnis von 1,4 höchstens 0,65. Die Gegenrichtung ist ebenfalls begrenzt. Wiederholte gleichgerichtete Beobachtungen erlauben weitere Anpassungen. Ohne Auswahl sowie für die ersten drei Proben bleibt die bisherige Rekursion erhalten.

**Bezug** §9.5 · UC-0010

<a id="req-lrn-0121"></a>
### REQ-LRN-0121 · Ausdrückliche Wahl der Schrittbegrenzung

Die Option `limit_day_ahead_updates` muss bei bestehenden und neuen Anlagen standardmäßig aus sein. Ihre Änderung muss in Diagnose und Vergleichsserie erkennbar sein und vorhandene Faktoren, Quantile und Geometrie erhalten.

**Abnahme** Nur ein ausdrücklich gesetztes true aktiviert den Schutz. Das Speichern, erneute Öffnen und Deaktivieren erhält die übrigen Einstellungen. Eine alte Anlage behält ohne Auswahl dieselbe Berechnungsidentität.

**Bezug** §9.5 · UC-0010
