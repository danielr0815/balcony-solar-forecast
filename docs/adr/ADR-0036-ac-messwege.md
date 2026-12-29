# ADR-0036: AC-Messwege auf gemeinsamen Intervallen prüfen

**Anforderungen** REQ-MSR-0022 REQ-MSR-0023 REQ-EVA-0061 REQ-DIA-0040

Status: Akzeptiert am 29.12.2026.

## Kontext

Die Summe der vom Wechselrichter gemeldeten AC-Leistungen kann vom
Anlagenzähler abweichen. Eigenverbrauch, andere Verbraucher am Messpunkt,
abweichende Messzeiten und die Gerätefirmware können dazu beitragen.
Schlafende Geräte liefern oft keine Statistik. Aus verschiedenen Zeiträumen
gebildete Summen lassen daher keinen belastbaren Vergleich zu.

## Entscheidung

Jede Gruppe kann einen zusätzlichen, exklusiven Sensor für die positive
AC-Ausgangsleistung erhalten (§7.5). Eine private Kennung im Ausgabe-Archiv
bindet die Sensoren an den Eintrag, die damalige Gruppenzuordnung sowie alle
damaligen Module. Auch ein später entferntes, ungruppiertes Modul zählt zum
ursprünglichen Anlagenumfang. Die Quelle ist rein diagnostisch. Eine Änderung
lässt Prognoseserie, Lernzustand und Hauptwertung unberührt.

Die Adminaktion `review_ac_day` (§19) liest für einen abgeschlossenen Ortstag
die aktuellen Fünfminutenstatistiken des Recorders. Die Tagesprüfung verwendet
die archivierte AC-Prognose und dieselben Zeit- und Vollständigkeitsregeln wie
die nächtliche AC-Wertung (§15.2). Gespeicherte Wertungen und belegte Beiträge
zur η-Kalibrierung werden anhand ihrer eigenen Quellenbindung separat
ausgewiesen. Die Kalibrierung kann auch ohne ausgegebene Prognose erfolgen.
Eine fehlende Ausgabe sperrt nur die erneute Prüfung. Diese liefert
keinen Beleg für die damalige Entscheidung des Nachtjobs.

Für den Messwegvergleich zählen je Ergebnis nur die auf allen beteiligten
Kanälen gültigen Intervalle außerhalb tiefer Dunkelheit. Ein fehlender Port
bleibt fehlend, auch wenn zugehörige Zustandswechsel und Zählerstände mit
Wechselrichterschlaf vereinbar sind. Für den Vergleich beider AC/DC-Verhältnisse
verwenden wir dieselbe DC-Energie. Die Differenz der AC-Messwege gibt die
Richtung der Abweichung an. Sie belegt keine bestimmte Verlustursache.

## Folgen und Nachweise

Die Einzelprüfung benötigt weiterhin die kurzzeitig verfügbaren
Fünfminutenstatistiken. Ältere Stundenstatistiken belegen deren Vollständigkeit
nicht. Die Abfrage erzeugt keinen weiteren Messdatenbestand und aktualisiert
weder das Scoreboard noch die Kalibrierung.

- [Messwegvergleich](../../custom_components/balcony_solar_forecast/core/ac_comparison.py) und [Tagesprüfung](../../custom_components/balcony_solar_forecast/_ac_review.py)
- [Zuordnung, Abdeckung und Datengrenzen](../../tests/test_ac_review.py) und [Recorder mit SQLite](../../tests/integration/test_ac_review.py)
