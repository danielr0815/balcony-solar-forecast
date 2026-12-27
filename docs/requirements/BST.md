# BST · Bootstrap

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-bst-0001"></a>
### REQ-BST-0001 · Explizites Bootstrap-Opt-in

Der CLI-Backfill darf DEFAULT_SITE nur bei ausdrücklichem --use-default-site verwenden.

**Abnahme** Die CLI lädt ohne diese Option bei fehlender Standortkonfiguration kein Beispiel und mit der Option lädt sie es mit Warnung.

**Bezug** §7.8 · UC-0001

<a id="req-bst-0002"></a>
### REQ-BST-0002 · Historische Rekonstruktion

Der Bootstrap muss einen aus historischen Daten rekonstruierten Lernstand vor der eigentlichen Übernahme als Vorschau ausgeben können.

**Abnahme** Ein Aufruf im Vorschau-Modus nennt neue und erhaltene Lernbereiche und verändert den bisherigen Store nicht.

**Bezug** §12 · UC-0012

<a id="req-bst-0003"></a>
### REQ-BST-0003 · Wetterherkunft je Fenster

Der historische Abruf muss Previous-Runs priorisieren und bei fehlender Vortagsstrahlung fensterweise mit Herkunftshinweis auf historische Analysedaten ausweichen.

**Abnahme** Ein erfolgreicher Vortagsabruf zählt als as_issued und bei Ausfall beider Anbieterpfade liefert der Lauf einen Fehler.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0004"></a>
### REQ-BST-0004 · Herkunftsgate für Prognoselerner

Der Bootstrap darf Bias und Quantile nur mit vollständig belegten Vortagsdaten aller erforderlichen Tageslichtstunden des betreffenden Tages trainieren.

**Abnahme** Ein ansonsten geeigneter Tag mit Analysewetter fließt ausschließlich in die Shademap ein, während ein gesonderter vollständig belegter Tag die Prognoselerner trainieren kann.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0005"></a>
### REQ-BST-0005 · Trockenlauf als Standard

Die Aktion run_bootstrap muss mit der Live-Anlage standardmäßig eine reine Vorschau liefern und darf nur mit ausdrücklich ausgeschaltetem Trockenlauf importieren.

**Abnahme** Ohne dry_run bleibt imported falsch und der Store unverändert, mit dry_run false wird der vorbereitete Payload übernommen.

**Bezug** §12.2 · UC-0012

<a id="req-bst-0006"></a>
### REQ-BST-0006 · Lokaler Datumsbereich

Der Datumsbereich für run_bootstrap muss in der HA-Zeitzone enden und eine explizit überlange Spanne ablehnen.

**Abnahme** Ohne Enddatum ergibt sich lokal gestern und eine explizite Spanne über 1826 Tage führt zur Validierungsfehlermeldung.

**Bezug** §12.2 · UC-0012

<a id="req-bst-0007"></a>
### REQ-BST-0007 · Expliziter CLI-Standort

Der CLI-Backfill muss vor Datenzugriff eine Standortdatei oder ausdrückliche Auswahl des Beispielstandorts verlangen.

**Abnahme** Bei fehlender Angabe endet der CLI-Aufruf mit Status 2 vor Netzverkehr und bei beiden Optionen gewinnt unverändert die Standortdatei.

**Bezug** §12.3 · UC-0012

<a id="req-bst-0008"></a>
### REQ-BST-0008 · Gemeinsamer Rekonstruktionskern

HA und CLI müssen bei denselben Eingaben byte-identische Bootstrap-Daten aus dem gemeinsamen HA-freien Kern erzeugen.

**Abnahme** Dieselben Standort-, Mess- und Wetterdaten ergeben über Aktionskern und CLI byte-identische JSON-Daten.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0009"></a>
### REQ-BST-0009 · Walk-forward ohne spätere Labels

Die historische Tagesprognose muss vor jeder Lernmutation mit dem nur aus früheren Tagen verfügbaren Lernstand berechnet werden.

**Abnahme** Eine Änderung der Messung am zweiten Tag ändert dessen vorab erzeugte Grundlage nicht und kann erst den Lernstand nach dem Tag verändern.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0010"></a>
### REQ-BST-0010 · UTC-Intervallzuordnung

Der Bootstrap muss den Endstempel historischer Strahlung der vorherigen Recorder-Stunde zuordnen und doppelte lokale Herbststunden getrennt halten.

**Abnahme** Zwei UTC-Stunden mit gleicher lokaler Uhrzeit bleiben getrennte Schlüssel und ein Wetter-Endstempel um elf UTC verbindet sich mit Recorder-Beginn um zehn UTC.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0011"></a>
### REQ-BST-0011 · Tageshygiene vor Mutation

Ungültige, doppelte, eingefrorene oder unzureichend belegte Modulstunden müssen einen Bootstrap-Tag vor jeder Lernmutation verwerfen.

**Abnahme** Ein Tag mit doppelter Stunde oder zu geringer Tageslichtabdeckung hinterlässt keine neue Lernzelle und kann nach gültiger Korrektur angenommen werden.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0012"></a>
### REQ-BST-0012 · Laufbezogene Idempotenz

Ein bereits erfolgreich verarbeiteter lokaler Tag darf denselben Akkumulator nicht ein zweites Mal trainieren.

**Abnahme** Zwei erfolgreiche Einlieferungsversuche desselben lokalen Tags ergeben denselben Zustand wie nur der erste.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0013"></a>
### REQ-BST-0013 · Validierter Ersatz von Lernzustand

Ein Import muss zugelassene Lernbereiche als ganze Bereiche ersetzen und eine vorhandene Quantilhistorie bei fehlendem Quantilabschnitt erhalten.

**Abnahme** Ein zulässiger Payload mit leeren Bias-Zellen und ohne Quantilabschnitt löscht die Bias-Zellen und bewahrt die bisherigen Quantile.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0014"></a>
### REQ-BST-0014 · Signatur und Trainingsherkunft

Der Import muss eine abweichende Standortsignatur oder einen Widerspruch der Trainingsbelege vor einer Übernahme ablehnen.

**Abnahme** Ein Payload für eine andere Geometrie und ein Payload mit widersprüchlicher Trainingsherkunft verändern weder Lernzustand noch Rücksetzring.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0015"></a>
### REQ-BST-0015 · Vollständige Importvorschau

Die Importvorschau muss dieselben Eingaben wie die Übernahme prüfen und Ziel, Zeitraum und Abschnittsentscheidungen mit Zählungen liefern.

**Abnahme** Eine Vorschau und anschließende Übernahme desselben Payloads liefern dieselben Abschnittsentscheidungen, wobei nur die Übernahme speichert.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0016"></a>
### REQ-BST-0016 · Walk-forward-Quantilseeding

Das Bootstrap-Seeding muss die vorab korrigierte und erneut elektrisch begrenzte Prognose der gemessenen Module als Quantilreferenz verwenden.

**Abnahme** Bei einem Beispiel mit aktiver Gruppenbegrenzung entspricht der gespeicherte Quotient der Messung dividiert durch die von Hand erneut begrenzte gemessene Teilprognose.

**Bezug** §12.6 · UC-0012

<a id="req-bst-0024"></a>
### REQ-BST-0024 · Unterstützte Importversion

Die Importprüfung muss eine nicht unterstützte oder nicht ganzzahlige Schemaversion vor der Übernahme zurückweisen.

**Abnahme** Eine Datei mit unbekannter ganzzahliger Version scheitert an der Schemaprüfung. Das bisherige Lernwissen bleibt erhalten.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0025"></a>
### REQ-BST-0025 · Begrenzte Shademap-Startbelegung

Der Bootstrap-Export muss die Beobachtungszahl je Shademap-Zelle auf das konfigurierte Startmaximum begrenzen.

**Abnahme** Ein gesättigter Bin behält seine gelernte Transmittanz und wird mit dem Standardlimit oder einem niedrigeren benutzerdefinierten Limit exportiert.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0026"></a>
### REQ-BST-0026 · Gültiges UTC-Abdeckungsfenster

Die historische Rekonstruktion muss ungültige Zeitfenster zur Abdeckungsprüfung ablehnen.

**Abnahme** Bei einem leeren, zweitägigen oder zeitzonenlosen Zeitfenster signalisiert die Intervallbildung einen ValueError.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0027"></a>
### REQ-BST-0027 · Tolerante Shademap-Nutzlast

Der interne Shademap-Konverter muss unabhängig von der strikten Importprüfung fehlerhafte Kanäle einzeln verwerfen und gültige Zellen mit begrenzter Transmittanz und Belegung behalten.

**Abnahme** Ein gültiger Kanal bleibt neben einem Nicht-Dict-Kanal erhalten und eine insgesamt ungültige Form ergibt einen leeren Shademap-Zustand.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0028"></a>
### REQ-BST-0028 · Tagesfortschritt

Die Rekonstruktion muss je geprüftem Kalendertag den Fortschrittscallback einmal mit laufender Nummer und Gesamtzahl aufrufen.

**Abnahme** Drei geprüfte Tage ergeben die Meldungen (1, 3), (2, 3) und (3, 3), einschließlich verworfener Tage.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0029"></a>
### REQ-BST-0029 · Quantilabschnitt im Export

Der Bootstrap-Export muss den Quantilzustand auch bei leerem Ring enthalten.

**Abnahme** Ein neuer leerer Akkumulator ergibt einen vorhandenen und als leer lesbaren Quantilabschnitt.

**Bezug** §12.6 · UC-0012

<a id="req-bst-0030"></a>
### REQ-BST-0030 · Kernfelder des Bootstrap-Exports

Der Bootstrap-Export muss die Schemaversion, Erzeugungszeit, Standortsignatur und serialisierten Lerner enthalten.

**Abnahme** Der Export einer bekannten Bias-Zelle und eines Shade-Bins ergibt die gültige Schemaversion und nach Laden dieselben Lernwerte.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0031"></a>
### REQ-BST-0031 · Formtreue Tagesdisaggregation

Der Rekonstruktionskern muss vorhandene Stundenwerte übernehmen und ersatzweise eine vorhandene gemessene Tagessumme proportional auf positive Modellstunden verteilen.

**Abnahme** 800 Wh und positive Modellanteile im Verhältnis 1 zu 3 ergeben 200 und 600 Wh, eine modellierte Nullstunde und fehlende Messdaten liefern kein Label.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0032"></a>
### REQ-BST-0032 · Tagesweise Messzuordnung

Der Bootstrap muss Wetterstunden nach lokalem Datum gruppieren und die Messreihen auf die Stunden der aktuellen Tagesgruppe begrenzen.

**Abnahme** Zwei Kalendertage bleiben getrennt und die ausgewählte Tagesgruppe enthält nur ihre passenden Messstunden.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0033"></a>
### REQ-BST-0033 · Pflichtfelder historischer Wetterstunden

Der historische Parser muss Zeilen ohne verwertbaren Zeitstempel, Temperatur oder Strahlung auslassen.

**Abnahme** Fehlt in einem zweistündigen Payload die Temperatur einer Stunde, bleibt nur die andere Stunde. Ein nicht zeichenförmiger Zeitstempel wird ebenfalls ausgelassen.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0034"></a>
### REQ-BST-0034 · Deckungsgleiche Bias-Basis im Bootstrap

Der Bootstrap-Bias muss die korrigierte Energie der gemessenen Teilmenge als Modellbasis verwenden.

**Abnahme** Ein passend gemessener Teil einer Anlage hält die gelernten Faktoren nahe eins.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0035"></a>
### REQ-BST-0035 · Statische Mischstunde im Bootstrap

Der Bootstrap darf eine Stunde mit statischem Horizontübergang innerhalb der Stunde für die Shademap nicht verwenden.

**Abnahme** Ein den statischen Rand kreuzendes Stundenintervall erzeugt keinen Shade-Bin.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0036"></a>
### REQ-BST-0036 · Schneefilter im Bootstrap

Der Bootstrap muss Schneestunden beim Geometrietraining auslassen.

**Abnahme** Ausschließlich verschneite sonst geeignete Stunden erzeugen keinen Shade-Bin.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0037"></a>
### REQ-BST-0037 · Deterministische Rekonstruktion

Der Bootstrap-Kern muss für dieselben Eingaben und denselben Erzeugungszeitpunkt denselben serialisierten Lernzustand liefern.

**Abnahme** Zwei unabhängige Rekonstruktionen mit identischer Eingabe ergeben dasselbe JSON.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0038"></a>
### REQ-BST-0038 · Zeitlimit für historischen Abruf

Der historische HTTP-Abruf muss das konfigurierte Zeitlimit an die Session übergeben.

**Abnahme** Die Testsession erhält den ursprünglichen Pfad und Parameter sowie ein ClientTimeout mit dem vorgesehenen Limit.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0039"></a>
### REQ-BST-0039 · Unvollständige Wetterherkunft

Der Bootstrap muss fehlenden und unbestätigten Wetterkontext je Stunde in seiner Herkunftszusammenfassung unterscheiden.

**Abnahme** Bei zweimal fehlender Sichtweite weist die Zusammenfassung zwei Stunden fehlenden Kontext aus, nach Ersatzabruf erscheint die Herkunft mit unbestätigtem Kontext.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0040"></a>
### REQ-BST-0040 · Inklusive Wetterfenster

Die Bootstrap-Aktion muss Mehrmonatsintervalle in lückenlose inklusive Abruffenster teilen.

**Abnahme** In einer mehr als drei Monate langen Spanne beginnt das zweite Fenster am Tag nach dem Ende des ersten und das letzte endet am geforderten Tag.

**Bezug** §12.2 · UC-0012

<a id="req-bst-0041"></a>
### REQ-BST-0041 · Fehlende Bootstrap-Datengrundlage

Die Bootstrap-Aktion muss bei fehlender historischer Mess- oder Wettergrundlage mit einer handlungsleitenden Validierungsmeldung abbrechen.

**Abnahme** Fehlender Recorder, fehlende Messquellen, leere Recorder-Daten oder fehlendes brauchbares Wetter liefern jeweils ServiceValidationError mit passender Ursache.

**Bezug** §12.2 · UC-0012

<a id="req-bst-0042"></a>
### REQ-BST-0042 · Gemeinsame Stundenphysik

Die Bootstrap-Stundenkurve muss Slow-only-Zelltemperatur aus der tatsächlichen POA und die ungegatete Beam-Referenz wie der Live-Pfad berechnen.

**Abnahme** Eine per Hand vorgegebene Referenz mit aktiver Shademap ergibt Quotient und Theta eins, und eine statisch opake Stunde hat passende ungegatete Live- und Bootstrap-Referenzwerte.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0043"></a>
### REQ-BST-0043 · Begrenzte importierte Shademap-Evidenz

Der Import muss die Zahl gutgeschriebener Proben je Shade-Bin deckeln und Lernparameter auf ihre gültigen Grenzen begrenzen.

**Abnahme** Eine übergroße Probenzahl und ein unzulässiger Tau-Wert landen auf den jeweiligen Höchstwerten und ein regulärer Bin bleibt unverändert.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0044"></a>
### REQ-BST-0044 · Import belegter Öffnungstage

Der Shademap-Import muss gültige Öffnungsevidenz opaker Zellen mit ihrem Datum erhalten.

**Abnahme** Ein importierter Bin mit bekannten Evidenztagen enthält nach erneutem Serialisieren dieselben Tage.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0045"></a>
### REQ-BST-0045 · Lesbares historisches Antwortformat

Der historische Parser muss fehlende Stundenobjekte und ungültige Zeitachsen mit einem Validierungsfehler melden.

**Abnahme** Ein Payload ohne Stundenobjekt und einer ohne gültige Zeitliste erzeugen ValueError.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0046"></a>
### REQ-BST-0046 · Optionaler historischer Wetterkontext

Der historische Parser muss verfügbare Schneehöhe und Sichtweite übernehmen und fehlenden Kontext als fehlend behandeln.

**Abnahme** Ein belegter Schneewert von 0,05 m bleibt erhalten. Eine Stunde ohne Sichtwert bleibt None, während ein vorhandener Wert 24000 m erhalten bleibt.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0047"></a>
### REQ-BST-0047 · Nichtnegative historische Strahlung

Der historische Parser muss numerisch negative Strahlung auf null begrenzen.

**Abnahme** Eine Stunde mit drei negativen Strahlungseingängen liefert für GHI, DNI und DHI jeweils null.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0048"></a>
### REQ-BST-0048 · Numerisch gültiges historisches Wetter

Die numerische Konvertierung muss unlesbare und nicht endliche Wetterwerte als fehlend behandeln.

**Abnahme** NaN, Inf und nichtnumerischer Text ergeben None, eine Zahl und numerischer Text ergeben denselben entsprechenden Zahlenwert.

**Bezug** §12.1 · UC-0012

<a id="req-bst-0049"></a>
### REQ-BST-0049 · Geometrietraining nur aus Stundenmessung

Der Bootstrap darf die Shademap ausschließlich mit tatsächlich gemessenen Stundenwerten trainieren.

**Abnahme** Bei gleicher Tagesenergiemenge trägt die echte Stundenmessreihe zum Geometrietraining bei, während die proportional disaggregierte Tagessumme keinen Shade-Bin erzeugt.

**Bezug** §12.4 · UC-0012

<a id="req-bst-0050"></a>
### REQ-BST-0050 · Eindeutige Importquelle

Die Importaktion muss genau eine Quelle akzeptieren und deren Inhalt als JSON-Objekt an die unterstützte Zielanlage übergeben.

**Abnahme** Eine Objektübergabe und dasselbe Objekt als JSON liefern dieselben Daten. Mehrere Quellen, Nichtobjekte, Syntaxfehler und nicht unterstützte Ziele werden abgewiesen.

**Bezug** §19 · UC-0012

<a id="req-bst-0051"></a>
### REQ-BST-0051 · Kanonische Bootstrap-Standortsignatur

Die Bootstrap-Standortsignatur muss relevante Geometrie abbilden und Änderungen der Darstellung, Quell-ID und gleichwertige Reihenfolgen unverändert lassen.

**Abnahme** Eine andere Modulorientierung ändert die Standortsignatur. Umgruppierte Reihenfolgen, reine Labeländerungen und eine andere Mess-Entity-ID lassen sie gleich.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0052"></a>
### REQ-BST-0052 · Gültige Bootstrap-Datumsgrenzen

Die Bootstrap-Aktion muss unlesbare Datumsangaben und ein Enddatum vor dem Startdatum ablehnen.

**Abnahme** Ein nicht parsebares Startdatum und ein invertierter Datumsbereich erzeugen eine zum Feld oder Bereich passende Validierungsmeldung.

**Bezug** §12.2 · UC-0012

<a id="req-bst-0053"></a>
### REQ-BST-0053 · Strikte Struktur vor Bootstrap-Übernahme

Der Import muss unspeicherbare Daten oder fehlerhafte Lernabschnitte vor Änderung der Lerner und des Rücksetzrings ablehnen.

**Abnahme** Ein fehlender erforderlicher Block, ein ungültiger Samplewert oder ein in HA unspeicherbarer Schlüssel lässt alle vorhandenen Lernabschnitte und Rücksetzpunkte unverändert.

**Bezug** §12.5 · UC-0012

<a id="req-bst-0054"></a>
### REQ-BST-0054 · Erhalt der Prognoselerner bei unbestätigter Herkunft

Der Bootstrap-Import muss Bias und Quantile bei unbestätigter Trainingsherkunft standardmäßig erhalten, auch wenn der vorbereitete Payload entsprechende Abschnitte enthält.

**Abnahme** Ein Payload mit geeigneter Shademap und unbestätigten Bias- und Quantilabschnitten ersetzt die Geometrie und übernimmt keine Prognoselerner.

**Bezug** §12.5 · UC-0012
