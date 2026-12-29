# DIA · Diagnose

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-dia-0001"></a>
### REQ-DIA-0001 · DC-Diagnosesensoren

Die DC-Diagnosesensoren müssen die DC-Prognose getrennt sichtbar machen.

**Abnahme** Der DC-Leistungssensor meldet im Test mit abweichenden DC- und AC-Payloadwerten den DC-Payloadwert.

**Bezug** §6.5 · UC-0004

<a id="req-dia-0002"></a>
### REQ-DIA-0002 · Reseed-Hinweis

Ein Modellfingerprintwechsel muss eine persistente Reparaturmeldung über das Bias-Reseed setzen.

**Abnahme** Nach Änderung der Modellgeometrie enthält der betroffene Entry das Issue config_changed_bias_reseed.

**Bezug** §7.7 · UC-0002

<a id="req-dia-0003"></a>
### REQ-DIA-0003 · Polardarstellung

Die Aktion dump_shademap muss die Shademap pro Kanal als Polartabelle ausgeben.

**Abnahme** Die Ausgabe für zwei gespeicherte Kanäle führt je Kanal die Werte an ihren zugehörigen Azimut- und Elevationsbins.

**Bezug** §9.1 · UC-0010

<a id="req-dia-0004"></a>
### REQ-DIA-0004 · Energiedominante Wetterklasse

Die stündliche Wetterdiagnose muss bei Zellwechsel die Klasse mit größter DC-Energiesumme und bei Gleichstand die erste Klasse verwenden.

**Abnahme** Eine spätere Klasse mit mehr Modellenergie gewinnt und bei Gleichstand bleibt die erste.

**Bezug** §9.5 · UC-0010

<a id="req-dia-0005"></a>
### REQ-DIA-0005 · Persistente Driftwarnung

Die automatische Abschaltung muss ein persistentes und an den Entry gebundenes Repair-Issue erzeugen.

**Abnahme** Nach Abschalten des Day-ahead-Lerners und anschließendem Neustart bleibt das Issue mit historischem Fast-Key für den betroffenen Entry sichtbar.

**Bezug** §9.8 · UC-0010

<a id="req-dia-0006"></a>
### REQ-DIA-0006 · Messkanalpräsenz beim Start

Die Integration muss nach abgeschlossenem HA-Start je fehlender konfigurierter DC-Quelle Ebene und Entity-ID im Repair-Issue melden.

**Abnahme** Eine weder im State noch in der Registry vorhandene Quelle löst das Issue aus und eine registrierte unavailable-Quelle löst es nicht aus.

**Bezug** §10 · UC-0014

<a id="req-dia-0007"></a>
### REQ-DIA-0007 · Ursachenbezogene Verwurfssträhne

Die Integration muss wiederholte nächtliche Vollverwürfe unter der jeweils zutreffenden Ursache als Repair-Issue melden.

**Abnahme** Bei fünf Wiederholungen eines Verwurfs derselben Ursache erscheint das Issue ab der definierten Schwelle und verschwindet nach dem ersten angenommenen Tag.

**Bezug** §10 · UC-0014

<a id="req-dia-0008"></a>
### REQ-DIA-0008 · AC-Verhältnisse außerhalb des Bandes

Der η-Wächter muss aufeinanderfolgende ausgelieferte Tage mit einem rohen Tagesmedian außerhalb des zulässigen Bands als eigenes Issue melden.

**Abnahme** Drei Fälle werden getrennt geprüft, nämlich Überschreiten der definierten Zähltage, Zurücksetzen durch einen Tag im Band und Löschen des alten Befunds bei Quellenwechsel.

**Bezug** §10 · UC-0014

<a id="req-dia-0009"></a>
### REQ-DIA-0009 · Lerngesundheit im Download

Der Diagnosedownload muss den letzten Verwurfgrund samt Strähne und die Präsenz der DC- und optionalen AC-Kanäle ausweisen.

**Abnahme** Bei fehlender AC-Quelle und einem dokumentierten DC-Verwurf zeigt der Download beide Befunde und es entsteht kein AC-Präsenz-Issue.

**Bezug** §10 · UC-0014

<a id="req-dia-0010"></a>
### REQ-DIA-0010 · Fehlerstatus und Provenienz

Nach einem fehlgeschlagenen Update muss die Diagnose alte Kurven ausblenden und den tatsächlich gültigen Quellenstatus ausweisen.

**Abnahme** Ein fehlgeschlagener Refresh hinterlässt keine aktuelle AC- oder DC-Kurve, während ein abgebrochener neuer Lauf die veröffentlichte Herkunft nicht überschreibt.

**Bezug** §13 · UC-0014

<a id="req-dia-0011"></a>
### REQ-DIA-0011 · DC-Diagnosewerte

Die DC-Diagnosesensoren müssen die DC-Punktleistung und die DC-Tagesenergie separat veröffentlichen.

**Abnahme** Bei unterschiedlichen AC- und DC-Werten entsprechen Leistung und Energie der DC-Diagnose den DC-Schlüsseln.

**Bezug** §14.2 · UC-0014

<a id="req-dia-0012"></a>
### REQ-DIA-0012 · Wirkungsgradherkunft

Die Momentanleistung muss den angewandten η-Wert samt Herkunft config oder learned ausweisen.

**Abnahme** Ohne AC-Zähler ist die Quelle config und allein vorhandene gelernte, aber nicht angewandte Werte ändern diese Quelle nicht.

**Bezug** §14.2 · UC-0014

<a id="req-dia-0013"></a>
### REQ-DIA-0013 · Tagesbezogene Revisionen

Der Kurven-Audit muss Änderungen oberhalb der Prüfschwelle je lokalem Zieltag zählen.

**Abnahme** Beim Tageswechsel folgt der bisherige Heute-Zähler seinem Kalendertag in den Gestern-Bestand, wobei nur eine ausreichend große Änderung hochzählt.

**Bezug** §14.4 · UC-0007

<a id="req-dia-0014"></a>
### REQ-DIA-0014 · Quantilbereitschaft aus dem Servierstand

Die Quantildiagnose muss trainierte und positive Slots je Prognosetag mit demselben Gate wie die Bandausgabe zählen.

**Abnahme** Nacht-Nullslots zählen nicht zum Nenner und ein zugelassener konstanter Ring zählt als trainiert auch bei kollabiertem Band.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0015"></a>
### REQ-DIA-0015 · Echte Speicher- und Lernzähler

Der Diagnosedump muss die tatsächlichen Store-Füllstände und Lernzellzahlen getrennt ausweisen.

**Abnahme** Nach einem vorgegebenen Eintrag in ausgewählte Ringe und Lerner entspricht jede gemeldete Anzahl dem jeweiligen Bestand.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0016"></a>
### REQ-DIA-0016 · Beobachtender Panelindikator

Der Panelindikator muss gemeinsame Leistungsmuster gegen die zur Messzeit gültige Prognosegeneration beobachten, ohne die Prognose zu verändern.

**Abnahme** Ein kohärentes Rampenmuster mit ausreichender Vielfalt erscheint in der Diagnose, lässt aber Prognose und Lerner unverändert und der Verlust einer Quelle startet die Vergleichsreihe neu.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0017"></a>
### REQ-DIA-0017 · Nur tatsächlich wirksame Lerner

Die Lernstatussensoren müssen kalte, abgeschaltete, eingefrorene oder wirksame Schichten anhand der tatsächlich angewandten Ausgabe unterscheiden.

**Abnahme** Eine aktivierte, leere Shademap und ein nicht servierreifer Bias melden cold_start und erscheinen nicht als aktive Korrekturquelle.

**Bezug** §14.7 · UC-0014

<a id="req-dia-0018"></a>
### REQ-DIA-0018 · Gelernte und angewandte Faktoren

Die Biasdiagnose muss gelernte Zellwerte von den auf der aktuellen Kurve freigegebenen Faktoren unterscheiden.

**Abnahme** Eine nicht servierreife Zelle zeigt bei gesunder Prognose den Anwendungsfaktor 1 und bei fehlgeschlagener Prognose bleibt ihr Lernwert mit applied null sichtbar.

**Bezug** §14.7 · UC-0014

<a id="req-dia-0019"></a>
### REQ-DIA-0019 · Bandquelle nur bei Band

Die Sensordiagnose darf eine Bandquelle ausschließlich bei ausgegebenem Band melden.

**Abnahme** Bei deaktiviertem Band fehlt band_source im Zustand und nach Aktivierung erscheint die Herkunft des tatsächlich ausgegebenen Bands.

**Bezug** §14.7 · UC-0014

<a id="req-dia-0020"></a>
### REQ-DIA-0020 · Unpräfixierte DC-MAE-Sensoren

Die beiden DC-Scoreboard-Sensoren müssen den Tages-kWh-MAE und den Tageslicht-Stunden-MAE unter ihren unpräfixierten Objekt-IDs ausgeben.

**Abnahme** Entitäten mit den Schlüsseln daily_kwh_mae und hourly_mae geben unterschiedliche Energiefehler aus und bleiben ohne gewertete Tage unbekannt.

**Bezug** §15.5 · UC-0013

<a id="req-dia-0021"></a>
### REQ-DIA-0021 · Alter gewerteter DC-Tage

Die DC-Sensoren und Diagnose müssen die Frische der Tages- und Stundenwertung gegenüber dem jüngsten abgeschlossenen Ortstag separat markieren.

**Abnahme** Der letzte Tageswert bleibt bei einem Tag Rückstand sichtbar und erhält stale true, während die Stundenwertung ihre eigene beitragende Datumsgrenze ausweist.

**Bezug** §15.5 · UC-0013

<a id="req-dia-0022"></a>
### REQ-DIA-0022 · Letzte Tagesentscheidung

Die Diagnose und der Tages-MAE-Sensor müssen die jüngste geprüfte Tagesentscheidung mit Ergebnis, Ursache und belegten fehlenden UTC-Stunden veröffentlichen.

**Abnahme** Der erneute Prüflauf desselben Tags ersetzt dessen Entscheidung und eine spätere Prüfung eines älteren Tags lässt die jüngste Entscheidung unverändert.

**Bezug** §15.5 · UC-0013

<a id="req-dia-0023"></a>
### REQ-DIA-0023 · Getrennte Profilevidenz

Der Profilsensor muss im Gruppenprofil und dessen Einzelansicht die jeweils wirksame Evidenz und den zugehörigen Schattenanteil ausweisen.

**Abnahme** Bei einer Gruppe stimmen die gepoolten Stichproben mit der Summe der beiden wirksamen Kanäle überein und die Einzelansicht zeigt die Evidenz des ausgewählten Kanals.

**Bezug** §17.1 · UC-0005

<a id="req-dia-0024"></a>
### REQ-DIA-0024 · Messbasis der Diagnose

Die Prognosezusammenfassung im Diagnosedownload muss den Tagesertrag für Wechselstrom und Gleichstrom getrennt ausweisen.

**Abnahme** Eine Ausgabe mit unterschiedlichen Tagesenergien enthält pro Tag eigene DC- und AC-Werte in kWh.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0030"></a>
### REQ-DIA-0030 · Verfügbare Intraday-Skalaranzeige

Der Intraday-Skalar-Sensor muss einen vorhandenen Wert auf drei Dezimalstellen runden und ohne Faktor einen unbekannten Zustand liefern.

**Abnahme** Ein Faktor von 1,23456 ergibt bei verfügbarer Quelle 1,235, ein fehlender Faktor ergibt None.

**Bezug** §14.7 · UC-0014

<a id="req-dia-0031"></a>
### REQ-DIA-0031 · Robuste Orientierungskohorten

Der Panelindikator muss nahezu gleiche Panelnormalen derselben Orientierungskohorte zuordnen.

**Abnahme** Eine bekannte Menge Modulausrichtungen bildet dieselben drei Kohorten unabhängig von der Eingabereihenfolge und ungültige Geometrie zählt nicht.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0032"></a>
### REQ-DIA-0032 · Lebenszyklus des Panelindikators

Der Panelindikator darf seine Messquellen nur einmal abonnieren und muss sein Abonnement beim Stopp lösen.

**Abnahme** Zwei Startaufrufe und ein Stopp ergeben genau eine Registrierung und eine Abmeldung.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0033"></a>
### REQ-DIA-0033 · Bandherkunft nach Begrenzung

Die Bandherkunft darf nur tatsächlich ausgeweitete gerundete Grenzen im jeweiligen DC- oder AC-Ausgabebereich als Ensemblebeitrag zählen.

**Abnahme** Bei bereits geklemmter AC-Grenze bleibt die AC-Herkunft learned, selbst wenn die entsprechende DC-Grenze als ensemble zählt.

**Bezug** §11.3 · UC-0011

<a id="req-dia-0034"></a>
### REQ-DIA-0034 · Verfügbarkeit einzelner Diagnoseblöcke

Der Diagnosedownload muss fehlende oder fehlerhafte Auskunftsgeber blockweise als nicht verfügbar melden.

**Abnahme** Ohne Coordinator weist die Antwort coordinator_missing aus, bei einzelnen Getterfehlern bleiben andere Blöcke abrufbar.

**Bezug** §14.6 · UC-0014

<a id="req-dia-0035"></a>
### REQ-DIA-0035 · Bandzeitreihen außerhalb des Recorders

Die veröffentlichten umfangreichen Bandkurvenattribute müssen von der Recorder-Aufzeichnung ausgeschlossen sein.

**Abnahme** Die Attribut-Ausschlussliste des Energiesensors enthält DC- und AC-Bandzeitreihen.

**Bezug** §14.4 · UC-0007

<a id="req-dia-0036"></a>
### REQ-DIA-0036 · Präsenzprüfung nach HA-Start

Die Präsenzprüfung muss nach HA-Start stattfinden, beim Unload einen noch ausstehenden Listener entfernen und bei Fehler einen unbekannten Befund veröffentlichen.

**Abnahme** Der Test startet HA einmal vor und einmal nach Anlageeinrichtung und entfernt einen wartenden Eintrag vor der Prüfung.

**Bezug** §10 · UC-0014

<a id="req-dia-0037"></a>
### REQ-DIA-0037 · Aktueller Tagesverwurfsgrund

Die DC-Statistikprüfung muss den konkreten Verwurfsgrund mit betroffenen Modulen und in einer späteren erfolgreichen Auswertung keinen alten Verwurf melden.

**Abnahme** Ein fehlender Kanal meldet Modul und fehlende Stunde, ein anschließend geeigneter Tag hat kein dropout-Objekt.

**Bezug** §10 · UC-0014

<a id="req-dia-0038"></a>
### REQ-DIA-0038 · Fehlertolerante Ursachenbuchführung

Fehler beim Fortschreiben der Lern-Gesundheit müssen als Warnung behandelt werden und ein fehlender Storezugriff darf kein Issue erzeugen.

**Abnahme** Ein fehlschlagender Setter erzeugt einen Warnlog, ein nicht verfügbarer Health-Store erzeugt keine Reparaturkarte.

**Bezug** §10 · UC-0014

<a id="req-dia-0039"></a>
### REQ-DIA-0039 · Chronologische Ursachenbuchführung

Die Ursachenbuchführung muss nachträgliche Befunde vor dem jüngsten maßgeblichen Tag auslassen.

**Abnahme** Ein älterer DC-Verwurf überschreibt keine neuere Annahme, eine ältere Annahme löscht keinen neueren DC-Verwurf und ein alter Eta-Ausreißer belebt keine gelöschte Warnung.

**Bezug** §10 · UC-0014

<a id="req-dia-0040"></a>
### REQ-DIA-0040 · Wertungs- und Kalibrierungsnachweise für einen AC-Tag

Die nur lesende Adminaktion `review_ac_day` muss gespeicherte AC-Wertungen und nachweisbare η-Beteiligung getrennt von der erneuten Prüfung der heute verfügbaren Messpaare zeigen.

**Abnahme** Abweichende nachträgliche Messungen lassen den gespeicherten AC-Score und Lerndaten unverändert. Bei fehlender Ausgabe oder fehlender AC-Bindung der Prognose bleiben separat quellengebundene Belege sichtbar. Ohne passenden Trainingsnachweis bleibt die damalige η-Beteiligung ungeklärt. Die Paarprüfung benennt fehlende Stunden, zu geringe Last, Nähe zum AC-Limit und Werte außerhalb des η-Bands.

**Bezug** §19 · UC-0013

<a id="req-dia-0041"></a>
### REQ-DIA-0041 · Belege für Änderungen der Tagesprognose

Die Integration muss Änderungen der veröffentlichten Tageswerte nur bei gleicher Vergleichsserie, gleichem Modell und gleicher Version den belegbar veränderten Wetterdaten des Ortstags, dem aktiven Lernstand für Tageswerte oder beiden zuordnen. In allen anderen Fällen muss der Grund unbekannt bleiben.

**Abnahme** Ein Wechsel nur des Wetters, nur des Lernstands oder beider Eingaben liefert jeweils den passenden Hinweis. Ohne gültigen Beleg, bei Serienwechsel oder bei unveränderten Eingaben bleibt der Grund unbekannt. Intraday-Skalar, untrainierte oder in beiden Ausgaben ungenutzte Bias-Zellen, Änderungen außerhalb der Sonnenbahn und Wetteränderungen des Folgetags zählen nicht als Lernänderung. Eine neue Wetterklasse bei gleichen Koeffizienten liefert nur den Wetterhinweis.

**Bezug** §18.4 · UC-0016

<a id="req-dia-0042"></a>
### REQ-DIA-0042 · Ausgabe und Diagnose des Vorlaufvergleichs

Die Diagnose muss die letzte zusammengehörige Serie der letzten 14 abgeschlossenen Ortstage zusammenfassen. Die nur lesende Adminaktion `review_forecast_leads` muss den separaten Export eines abgeschlossenen Tages erlauben.

**Abnahme** Fehlende Tage sind sichtbar. Tage aus einer anderen Zeitzone bestimmen nicht die Diagnoseserie. Das Ändern der Antwort verändert das Archiv nicht. Ohne Adminrechte bleibt der Handler gesperrt. Die Diagnose enthält weder Einzelbeobachtungen noch Messquellenschlüssel.

**Bezug** §14.6 · UC-0014
