# WTH · Wetter

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-wth-0001"></a>
### REQ-WTH-0001 · Rohwetterabruf

Der reguläre Wetterabruf muss Strahlungsrohkomponenten und Temperatur als Viertelstundenwerte sowie Bewölkung, Sicht und Schnee als Stundenkontext für ICON Seamless anfordern.

**Abnahme** Die Anfrage enthält die in §3 genannten minutely_15- und hourly-Felder sowie models=icon_seamless und enthält kein GTI.

**Bezug** §3 · UC-0003

<a id="req-wth-0002"></a>
### REQ-WTH-0002 · UTC-Abfragefenster

Die Wetteranfrage muss einen vergangenen und vier prognostizierte UTC-Kalendertage abdecken.

**Abnahme** Die Anfrageparameter lauten timezone=UTC, past_days=1 und forecast_days=4.

**Bezug** §3 · UC-0003

<a id="req-wth-0003"></a>
### REQ-WTH-0003 · Leere Antworten

Der Wetterabruf muss eine erfolgreiche HTTP-Antwort mit ausschließlich fehlenden Wetterwerten als Fehlschlag behandeln.

**Abnahme** Ein HTTP-200-Payload mit durchgehend null in den Viertelstundenfeldern wird verworfen.

**Bezug** §3 · UC-0003

<a id="req-wth-0004"></a>
### REQ-WTH-0004 · Zeitachsenvalidierung

Der Wetterabruf muss vor Cache-Übernahme beide Zeitachsen vollständig auf Parsebarkeit, Raster, Kontiguität und strikten Anstieg prüfen.

**Abnahme** Je eine Antwort mit unlesbarem Zeitstempel, Lücke oder Wiederholung wird abgelehnt und verändert den Last-Good-Payload und dessen Altersanker nicht.

**Bezug** §3 · UC-0003

<a id="req-wth-0005"></a>
### REQ-WTH-0005 · Numerische Wetterwerte

Die Wetterverarbeitung muss boolesche Strahlungs- oder Temperaturwerte als fehlend behandeln.

**Abnahme** Nach Abruf und nach Cache-Restore ist derselbe Slot mit einer Temperatur true unbekannt und ein Slot mit expliziter numerischer Nullstrahlung gültig.

**Bezug** §3 · UC-0003

<a id="req-wth-0006"></a>
### REQ-WTH-0006 · Nutzbares Nahintervall

Der Abruf muss mindestens ein noch offenes nutzbares Viertelstundenintervall im 24-Stunden-Fenster verlangen.

**Abnahme** Ein gültiges Nullstrahlungsintervall zählt kurz vor seinem Ende und zählt exakt an seinem Ende nicht mehr, während lediglich ferne Intervalle einen Retry auslösen.

**Bezug** §3 · UC-0003

<a id="req-wth-0007"></a>
### REQ-WTH-0007 · Konstanter Abrufbezug

Der Wetterabruf muss für alle Versuche desselben Abrufs denselben UTC-Bezugszeitpunkt verwenden.

**Abnahme** Ein ursprünglich offener Slot wird bei fortschreitender Uhr in einem Wiederholungsversuch gegen denselben Startbezug geprüft.

**Bezug** §3 · UC-0003

<a id="req-wth-0008"></a>
### REQ-WTH-0008 · Cache-Kennung

Der Wettercache muss einen gespeicherten Payload nur bei passender Anfragekennung wiederverwenden.

**Abnahme** Beim Neustart am selben Standort mit demselben Modell ist der Cache wieder nutzbar und nach Änderung des Modells oder der Koordinaten wird frisches Wetter angefordert.

**Bezug** §3 · UC-0003

<a id="req-wth-0009"></a>
### REQ-WTH-0009 · Abdeckungsrangfolge

Die Wetterauswahl muss Kandidaten zuerst nach Anzahl naher nutzbarer Intervalle, dann nach spätestem Nahintervallende und erst danach nach gesamter Zukunftsabdeckung ordnen.

**Abnahme** Bei gleicher Nahabdeckung gewinnt der Kandidat mit dem später endenden Nahintervall auch dann, wenn der andere mehr Fernintervalle besitzt.

**Bezug** §3 · UC-0003

<a id="req-wth-0010"></a>
### REQ-WTH-0010 · Cache-Alter

Der Cache darf einen Ersatz nach Ablauf von MAX_PAYLOAD_AGE_HOURS nicht zurückhalten.

**Abnahme** Ein alter abgelaufener Cache mit mehr historischen Intervallen wird durch eine kürzere verwendbare Vorhersage ersetzt und ein bei der Auswahl behaltener Cache behält seinen Altersanker.

**Bezug** §3 · UC-0003

<a id="req-wth-0011"></a>
### REQ-WTH-0011 · Recheck bei Veröffentlichung

Eine neue Prognose darf nur veröffentlicht und archiviert werden, solange mindestens ein verwendbares Wetterintervall im Nahfenster offen bleibt.

**Abnahme** Läuft das letzte nutzbare Intervall im Engine-Durchlauf ab, bleiben der veröffentlichte Stand und das Archiv unverändert.

**Bezug** §3 · UC-0003

<a id="req-wth-0012"></a>
### REQ-WTH-0012 · Begrenzte Wiederholungen

Der Wetterabruf muss die Zahl seiner Versuche durch MAX_TRIES begrenzen.

**Abnahme** Bei durchgängigem Abruffehler endet der Aufruf nach höchstens MAX_TRIES Versuchen mit einem Fehlschlag.

**Bezug** §3 · UC-0003

<a id="req-wth-0013"></a>
### REQ-WTH-0013 · Langes Retry-After

Der Wetterabruf darf einen Retry-After-Hinweis oberhalb der Inline-Grenze nicht im laufenden Tick abwarten.

**Abnahme** Ein Hinweis oberhalb _RETRY_AFTER_MAX_INLINE_SECONDS beendet den Versuch ohne Inline-Wartezeit.

**Bezug** §3 · UC-0003

<a id="req-wth-0014"></a>
### REQ-WTH-0014 · Kadenz nach Fehlschlag

Der Coordinator muss nach einem erfolglosen Wetterabruf mindestens bis zur kleineren Dauer aus Fetch-Intervall und FAILED_FETCH_MIN_INTERVAL_SECONDS auf den nächsten Abruf warten.

**Abnahme** Bei 30 Minuten Fetch- und fünf Minuten Recompute-Intervall führt der nächste Recompute-Tick zu keiner Wiederholung und lässt das Cache-Alter weiter steigen.

**Bezug** §3 · UC-0003

<a id="req-wth-0015"></a>
### REQ-WTH-0015 · Endmarkierte Anbieterintervalle

Ein vom Anbieter am Intervallende markierter Wetterwert muss dem vorangehenden Viertelstundenintervall zugeordnet werden.

**Abnahme** Eine Endmarke um 11 Uhr trägt zur um 10 Uhr beginnenden Recorderstunde bei.

**Bezug** §4.7 · UC-0004

<a id="req-wth-0016"></a>
### REQ-WTH-0016 · Gemeinsame Zellschlüssel

Bias, Quantile, Scoreboard und Bootstrap müssen Wolkenklasse und solaren Tagesabschnitt nach derselben Taxonomie bestimmen.

**Abnahme** Bei derselben Wolkenklasse und Sonnenzeit landen Ausgabe und historische Trainingsdaten in derselben Zelle.

**Bezug** §8 · UC-0010

<a id="req-wth-0017"></a>
### REQ-WTH-0017 · Vorrangige Nebelregel

Gemessene Sicht unter 1000 Metern oder tiefe Bewölkung oberhalb der Nebelschwelle in der Nebelsaison muss zu fog führen.

**Abnahme** Bei 999 Metern Sicht sticht fog eine hohe Klarheit aus und starke tiefe Bewölkung allein löst außerhalb Oktober bis Februar kein fog aus.

**Bezug** §8 · UC-0010

<a id="req-wth-0018"></a>
### REQ-WTH-0018 · Fehlende Sichtweite

Fehlende, negative oder ungültige Sichtweite muss als unbekannt behandelt werden.

**Abnahme** Im ansonsten gleichen Wetterfall führt numerisch null Meter zur Nebelklasse und ein fehlendes Sichtfeld löst die Sichtregel nicht aus.

**Bezug** §8 · UC-0010

<a id="req-wth-0019"></a>
### REQ-WTH-0019 · Klarheitsklassifikation

Bei ausreichender Sonnenhöhe und vorhandenem GHI muss der Klarhimmelindex die Klasse clear, mixed oder overcast bestimmen.

**Abnahme** Die Werte genau am oberen beziehungsweise unteren Klassengrenzwert liefern clear beziehungsweise overcast.

**Bezug** §8 · UC-0010

<a id="req-wth-0020"></a>
### REQ-WTH-0020 · Schicht-Rückfall

Bei zu geringer Sonnenhöhe oder fehlendem GHI muss die Wolkenklasse aus der Random-Overlap-Bedeckung folgen.

**Abnahme** Ein Twilight-Slot mit Schichtbedeckung meldet dieselbe Klasse wie bei fehlender GHI und derselben Bedeckung.

**Bezug** §8 · UC-0010

<a id="req-wth-0021"></a>
### REQ-WTH-0021 · Sonnenstand zur Slotmitte

Der Viertelstundenklassifikator muss die Sonnenhöhe 450 Sekunden nach Slotbeginn für den Klarhimmelindex verwenden.

**Abnahme** An einem niedrigen Morgenslot mit Klassengrenzübergang verwenden Klassifikation und Leistungsberechnung denselben Sonnenstand zur Mitte.

**Bezug** §8 · UC-0010

<a id="req-wth-0022"></a>
### REQ-WTH-0022 · Wetterstatus für Wiederanlauf

Die Recorder-Rekonstruktion darf nur mit Wetterstatus FRESH oder CACHED erfolgen.

**Abnahme** Bei frischem Wetter werden verfügbare DC-Portstatistiken angefragt und im reinen Physik-Fallback bleibt der Ring ohne rekonstruierte Einträge.

**Bezug** §9.4 · UC-0009

<a id="req-wth-0023"></a>
### REQ-WTH-0023 · Ensemblestrahlung je Stunde

Der Abruf muss die Kontrollstrahlung und gültige gestörte Member der Ensemble-API zu stündlichen Bandfaktoren verarbeiten.

**Abnahme** Bei Referenzstrahlung und einer bekannten Reihe gültiger Member ergeben sich die handberechneten Typ-7-Perzentilfaktoren.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0026"></a>
### REQ-WTH-0026 · Unbekannte Schichtbedeckung

Die Wolkenklassifikation muss eine nicht endliche Schichtbedeckung beim Random-Overlap-Rückfall als null Prozent behandeln.

**Abnahme** Eine nicht endliche Schicht bei sonst freiem Himmel ergibt clear.

**Bezug** §8 · UC-0010

<a id="req-wth-0027"></a>
### REQ-WTH-0027 · Geschlossene Wolkentaxonomie

Die Wolkenklassifikation muss für ihre unterstützten Wetterlagen ausschließlich clear, mixed, overcast oder fog zurückgeben.

**Abnahme** Jedes ausgewertete Wetterbeispiel liefert eine der vier zulässigen Klassen.

**Bezug** §8 · UC-0010

<a id="req-wth-0028"></a>
### REQ-WTH-0028 · Wiederverwendete Wetterinterpretation

Der Wettercache muss einen erfolgreich interpretierten Payload bis zur nächsten Übernahme wiederverwenden.

**Abnahme** Mehrere Recomputes parsen einmal, ein neuer Payload erzwingt erneutes Parsen, und eine fehlgeschlagene Interpretation wird nicht gespeichert.

**Bezug** §3 · UC-0003

<a id="req-wth-0029"></a>
### REQ-WTH-0029 · Wiederholbarkeit von Abruffehlern

Der reguläre Wetterabruf muss Server-, Transport- und JSON-Lesefehler als wiederholbar und dauerhafte Clientfehler als abschließend behandeln.

**Abnahme** HTTP 500, Timeout und ein nicht lesbarer JSON-Body sind wiederholbar, HTTP 404 bricht ohne anschließenden Versuch ab.

**Bezug** §3 · UC-0003

<a id="req-wth-0030"></a>
### REQ-WTH-0030 · Wetter-Payload-Form

Der Wetterabruf muss die zwei erwarteten Wetterblöcke einschließlich Pflichtarrays in passender Rasterlänge prüfen.

**Abnahme** Ein korrekter Körper wird gelesen, bei fehlendem Block, falscher Repräsentation oder abweichender Arraylänge wird ein FetchError ausgelöst.

**Bezug** §3 · UC-0003

<a id="req-wth-0031"></a>
### REQ-WTH-0031 · Stundenkontext der Wetterdaten

Die Wetterverarbeitung muss Sicht, Wolken und Schnee der UTC-Stunde des jeweiligen Slotbeginns übernehmen.

**Abnahme** Eine Stundenendmarke übernimmt Kontext der vorangehenden Stunde, bei Schneefall 2 cm und Schneedecke 0,15 m bleiben beide Werte in ihren ursprünglichen Einheiten.

**Bezug** §3 · UC-0003

<a id="req-wth-0032"></a>
### REQ-WTH-0032 · Strahlungsplatzhalter bei Lücken

Die Wetterverarbeitung muss negative Strahlung numerisch auf null begrenzen und fehlende Strahlung mit null sowie fehlender Strahlungsevidenz kennzeichnen.

**Abnahme** Negative Strahlung ergibt null, fehlende GHI wird als null ohne GHI-Evidenz geführt und numerische Null bleibt numerisch bekannter Wert.

**Bezug** §3 · UC-0003

<a id="req-wth-0033"></a>
### REQ-WTH-0033 · Strahlungs-Rohabdeckungszählung

Die Zählung der Strahlungsabdeckung darf nur Viertelstunden mit vorhandenen Strahlungswerten zählen.

**Abnahme** Bei vier ursprünglich vorhandenen GHI-Werten entstehen vier Zählungen, bei zwei fehlenden GHI-Werten bleiben zwei und ein leerer Payload liefert null.

**Bezug** §3 · UC-0003

<a id="req-wth-0034"></a>
### REQ-WTH-0034 · Wetter-Restore ohne Frischebehauptung

Der Wettercache muss bei Wiederanlauf den gespeicherten UTC-Abrufzeitpunkt erhalten und weiter einen ersten Live-Abruf zulassen.

**Abnahme** Nach Restore ist der alte Abrufzeitpunkt definiert, ein Live-Versuch ist fällig und der Status ist cached.

**Bezug** §3 · UC-0003

<a id="req-wth-0035"></a>
### REQ-WTH-0035 · Unbekannte Temperatur im Wetterraster

Die Wetterverarbeitung muss eine fehlende Temperatur als unbekannt erhalten und vorhandene Temperaturen numerisch übernehmen.

**Abnahme** Eine fehlende Temperatur bleibt None und der benachbarte Wert 1 bleibt 1 Grad Celsius.

**Bezug** §3 · UC-0003

<a id="req-wth-0036"></a>
### REQ-WTH-0036 · Robuste Ensemblefaktoren

Stündliche Ensemblefaktoren dürfen nur bei hinreichender Referenzstrahlung und gültigen Membern entstehen und müssen auf null bis drei begrenzt bleiben.

**Abnahme** Fehlende oder zu niedrige Referenzstrahlung und zu wenige Member ergeben keinen Eintrag, ein übergroßer Memberquotient erhöht P90 nicht über drei.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0037"></a>
### REQ-WTH-0037 · Deterministischer Stundenmittelwert

Als Ensemble-Nenner muss die Ausgabe den Mittelwert der vier deterministischen GHI-Viertelstunden derselben UTC-Stunde verwenden.

**Abnahme** Vier GHI-Werte mit Mittel 500 W pro Quadratmeter ergeben den Stundenwert 500.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0038"></a>
### REQ-WTH-0038 · Ensemble-Cachekadenz

Die Integration muss den Ensembleabruf bis zur separaten Ensemblefrist aussetzen und einen erneuerten Payload mit Zeitpunkt und Stundenfaktoren im Speicher bereitstellen.

**Abnahme** Ein frischer Cache unterbindet den Abruf, ein überalterter wird einmal abgerufen und Diagnosealter und Abdeckung sind ablesbar.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0039"></a>
### REQ-WTH-0039 · Separater Ensemble-Endpunkt

Die Ensembleanfrage muss die regionale gestörte GHI-Reihe am Ensemble-Endpunkt anfordern.

**Abnahme** Die erfasste HTTP-Anfrage nutzt ENSEMBLE_URL und hourly=shortwave_radiation.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0040"></a>
### REQ-WTH-0040 · Validierte Ensembleantwort

Der Ensembleparser muss vor der Verarbeitung ein gültiges Stundenobjekt mit Zeitachse und gleich langen Memberreihen verlangen.

**Abnahme** Fehlender Stundenblock, leere Zeitachse, fehlende Member und falsch lange Memberreihen erzeugen jeweils FetchError.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0041"></a>
### REQ-WTH-0041 · UTC-Intervallstart des Ensembles

Der Ensembleparser muss Stundenendstempel zu zeitzonenbewussten UTC-Intervallstarts verschieben.

**Abnahme** Der auf 05 Uhr lautende Stempel liefert den Schlüssel 04 Uhr UTC mit der ursprünglichen Memberreihenfolge.

**Bezug** §11.3 · UC-0011

<a id="req-wth-0042"></a>
### REQ-WTH-0042 · Getrennte Wetter-Abrufzeitpunkte

Der Wettercache muss den letzten Versuch getrennt vom Zeitpunkt des zuletzt übernommenen Payloads führen.

**Abnahme** Fehler und erfolgreiche schlechtere Payloads aktualisieren den Versuch, lassen das Payloadalter aber unverändert. Eine erfolgreiche Übernahme aktualisiert beide Zeitpunkte.

**Bezug** §3 · UC-0003

<a id="req-wth-0043"></a>
### REQ-WTH-0043 · Erfolgreicher Wetterabruf

Der Abruf muss die erste gültige Antwort ohne weitere Versuche zurückgeben.

**Abnahme** Nach einem erfolgreichen ersten Versuch erhält der Aufrufer die unveränderte Antwort ohne Wartezeit oder weiteren Netzaufruf.

**Bezug** §3 · UC-0003

<a id="req-wth-0044"></a>
### REQ-WTH-0044 · Wetterlage und Sichtnachweis

Die Wetterdiagnose muss vorhergesagte Sicht unter 1000 Metern von tiefer Winterbewölkung, fehlender Sichtangabe und wechselnder Bewölkung unterscheiden. Der lokale Nebelverdacht setzt zusätzlich zur anhaltenden Abschwächung einen gültigen Sichtnebelhinweis voraus.

**Abnahme** Bei identischer tiefer Wolkendecke und anhaltender Abschwächung löst eine Sichtprognose von 999 Metern einen Verdacht aus, 1000 Meter oder eine fehlende Angabe dagegen nicht. Eine echte Sicht von null Metern bleibt gültig.

**Bezug** §8 · UC-0010

<a id="req-wth-0045"></a>
### REQ-WTH-0045 · Wechsel innerhalb einer Wetterklasse

Neue Nachtprognosen müssen auch den Wechsel der Wetterlage innerhalb derselben Lernklasse als Übergang erkennen und solche Stunden vom Bias- und Quantiltraining ausschließen. Die prognostizierte Energie und die bisherige Klassenbezeichnung bleiben erhalten.

**Abnahme** Eine vollständige Stunde mit Übergang zwischen Sichtnebel und tiefen Wolken behält ihre Klasse fog und erscheint als wechselhaft. Auch bei stündlich gleichbleibendem Wolken- und Sichtkontext muss ein Wechsel des Klarheitsindex über die Aufhellungsgrenze bei tiefen Winterwolken erkannt werden. Eine einheitliche Stunde bleibt lernfähig. Altarchive erhalten keine nachträglich abgeleiteten Wetterangaben.

**Bezug** §8 · UC-0010
