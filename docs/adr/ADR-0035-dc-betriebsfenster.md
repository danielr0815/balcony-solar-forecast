# ADR-0035: Eigene DC-Auswertung für gemeinsame Betriebsstunden

**Anforderungen** REQ-EVA-0059 REQ-EVA-0060

Status: Akzeptiert am 29.12.2026.

## Kontext

Solargespeiste Wechselrichter können im schwachen Licht verstummen. Eine
fehlende Tagesrandmessung lässt sich weder als echte Null noch als sicher
gemessener Ertrag behandeln. Der strenge Tagesfehler bleibt deshalb häufig
unbekannt. Ein Mittel über alle beobachteten Stunden gewichtet lange Tage
stärker und beantwortet eine andere Frage.

## Entscheidung

Je abgeschlossenem Ortstag vergleichen wir die DC-Energiesummen auf
identischen, vollständig gemessenen Stunden. Mindestens drei Stunden und
75 % der Pflichtstunden sichern einen Mindestumfang. Messlücken im Inneren
und ungesicherte Zeit- oder Quellenbezüge schließen den Vergleich aus.
Ungeklärte Ränder erlauben höchstens einen getrennten Teilvergleich.
Vollständige Tage und belegte Schlafränder zählen je einmal (SPEC §15.2).

Der Tages-MAE-Sensor und die Diagnose zeigen für höchstens 14 abgeschlossene
Ortstage die Zahl und das Alter der gewerteten Fenster, ihre Abdeckung und
Ausschlüsse (§14.6). Das Verfahren erzeugt keine Tagesmessung und hat keinen
Einfluss auf den strengen Tagesfehler, Modellentscheidungen, Drift oder Lernen.

## Folgen und Nachweise

Das Fenster kann an wolkigen Tagen später beginnen und früher enden.
Der ausgewiesene Fehler gilt nur für die belegten Stunden. Das Verfahren
verwendet vorhandene Berichte und erfordert keine weitere Recorder-Abfrage.

- [Kern](../../custom_components/balcony_solar_forecast/core/dc_operating_window.py) und [Berichtsprüfung](../../custom_components/balcony_solar_forecast/_dc_review.py).
- [Grenzen, Quellenbindung und Alter](../../tests/test_dc_operating_window.py).
