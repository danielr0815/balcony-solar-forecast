# ADR-0037: Änderungen der veröffentlichten Tagesprognose

**Anforderungen** REQ-DIA-0041 REQ-API-0030 REQ-UI-0033

Status: Akzeptiert am 29.12.2026.

## Kontext

Eine geänderte Prognoseleistung zur Mittagszeit kann mit einer unveränderten
Tagesprognose einhergehen. Auch die Summe der gelieferten Viertelstunden
kann wegen der kurzfristigen Intraday-Korrektur vom Tageswert abweichen.
Eine nachträgliche Summierung oder Umrechnung mit dem heutigen Wirkungsgrad
würde den damals angezeigten Ausgangswert verfälschen.

## Entscheidung

Der Nachtlauf ergänzt das Archiv um das veröffentlichte Wertepaar in kWh
für AC und DC, wenn der lokale Ausgabetag vollständig belegt ist. Aus
diesem Paar und den höchstens 100 vorhandenen frischen Folgeausgaben entsteht
auf Anfrage eine chronologische Liste der geänderten Tageswerte (SPEC §18.4).
Der erste belegte Eintrag hat kein Delta. Ältere Archive ohne gespeichertes
Nachtwertepaar beginnen mit dem ersten erhaltenen Folgepunkt.

Die Berechnung bindet interne Prüfmerkmale an die Ausgabe. Sie erfassen
die Vergleichsserie samt Modell und Version, die Wetterdaten des Ortstags
und den für die Tageswerte herangezogenen Lernstand. Änderungen am
Intraday-Faktor, an Quantilen oder an Wetterdaten des Folgetags allein
gehen nicht in diesen Vergleich ein.

Für jede der zwölf Bias-Zellen bleiben der Fingerabdruck des trainierten
Koeffizienten und seine Verwendung getrennt erhalten. Neutralwerte brauchen
keinen Fingerabdruck. Der Vergleich prüft dieselben Zellenschlüssel in
beiden Ständen. Eine Zelle zählt, wenn sie in mindestens einem Stand mit
positivem Gewicht zu einem nichtneutralen Faktor einer Viertelstunde mit
positiver Tagesprognose beitrug. Dies schließt die Übergänge zwischen
den solaren Tagesabschnitten ein. Ein Wechsel der Wetterklasse kann
andere Zellen auswählen, ohne dass sich deren Koeffizienten geändert haben.

Für die Shademap zählen die je Ebene wirksamen, gemeinsam gewichteten
Transmissionsgrade entlang der Sonnenbahn des Ortstags über dem Horizont.
Die Berechnung verwendet für beide Stände die jeweiligen gebundenen
Korrekturen an diesen Positionen, unabhängig von der vorhergesagten
Direktstrahlung. Der Vergleich erfasst außerdem den verwendeten gelernten
Wechselrichterwirkungsgrad. Er belegt die geänderten Eingaben. Ob eine
einzelne Korrektur bei fehlender Direktstrahlung oder durch eine
Wechselrichtergrenze den Ertrag beeinflusste, bleibt offen.

Bei gleichbleibender Serie benennt der Verlauf die seit dem vorherigen
angezeigten Stand veränderten Eingaben. Ihr jeweiliger Beitrag zur Änderung
bleibt offen. Fehlen Belege, wechseln Serie oder Modell oder bleibt jede
Eingabe gleich, ist der Grund unbekannt. Die internen Prüfmerkmale bleiben
im Archiv.

## Folgen und Nachweise

Die täglichen Wertepaar- und Herkunftsdaten wachsen nur innerhalb des
bestehenden Archivrings. Es gibt keinen zusätzlichen Speichertakt. Beim
Aufklappen lädt die Tagesansicht den Verlauf über die vorhandene Leseaktion.
Der Schwellenzähler im Kurven-Audit und das Lernen bleiben unverändert.

- [Archiv und Auswertung](../../custom_components/balcony_solar_forecast/_forecast_history.py) und [Archivantwort](../../custom_components/balcony_solar_forecast/_issued_response.py).
- [Nachtwert, Neustart, Zeitwechsel und Ursachen](../../tests/test_daily_revisions.py) und [Kartenbedienung](../../tests/harness/cards_daily_revisions.mjs).
