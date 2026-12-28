# ADR-0030: Intraday-Korrektur bei anhaltendem Schwachlicht

**Anforderungen** REQ-LRN-0034 REQ-LRN-0119

Status: Akzeptiert, umgesetzt in v0.38.0.

## Kontext

Bei geringer Winterproduktion können Modell und Messung über Stunden eine
gleichgerichtete Abweichung zeigen. Der reguläre Energieboden lässt schwache
Paare aus, damit Messrauschen den Intraday-Faktor bei niedrigen Leistungen
weniger beeinflusst. Das kann die Korrektur verzögern.

## Entscheidung

Die reguläre Aggregation behält Vorrang. Bei weniger als acht regulär
nutzbaren Viertelstunden darf der Kern auf ein aktuelles Fenster aus acht
lückenlosen Viertelstunden zurückgreifen (SPEC §9.4). Je Viertelstunde
zählt der jüngste gültige Wert. Das Fenster endet im aktuellen oder
unmittelbar vorherigen Slot. Jede Viertelstunde braucht
mindestens 12,5 Wh gemessene und mehr als 5 Wh modellierte DC-Energie.
Mindestens fünf Paare liegen beidseitig unter 25 Wh und mindestens sechs
Verhältnisse auf derselben Seite von eins. Der Faktor liegt auf halber
Strecke zwischen eins und dem Median der Verhältnisse. Vor dem Median
werden die Quotienten einzeln nach oben begrenzt. Der Median selbst
wird auf das bestehende Skalarband begrenzt.
Bei unzureichenden Belegen bleibt die Schätzung neutral. Die bestehenden
Prüfungen für Modulbezug, Sonnenelevation und Clipping sowie
Ratenbegrenzung und zeitliches Abklingen gelten weiter.

## Alternativen und Folgen

Ein generell niedrigerer Energieboden würde den normalen Schätzer auch bei
kurzen oder widersprüchlichen Schwachlichtphasen verändern. Die separate,
gedämpfte Schätzung benötigt eine zusammenhängende Messperiode und
reagiert entsprechend später. In der historischen Gegenprobe sank der
DC-Stunden-MAE von 28,113 auf 27,780 Wh über 64 gemeinsame Stunden
vom 18. bis 25. und am 28. Dezember 2026. Drei Stunden änderten sich.
Die historischen Stundenprognosen wurden für diesen Vergleich gleichmäßig
auf Viertelstunden verteilt. Eine getrennte Gegenprobe simulierte einen
Ausgabeboden von 0,65 relativ zur Slow-only-Prognose. Bei globaler
Anwendung wurden die wechselhaften Stunden ungenauer. Für diese Probe
wurde kein RLS-Neutraining durchgeführt. Die RLS-Untergrenze bleibt erhalten.

## Implementierung und Nachweise

- [Intraday-Kern](../../custom_components/balcony_solar_forecast/core/bias.py)
  mit `_low_light_scalar` und `compute_intraday_scalar`.
- [Regressionstests](../../tests/core/test_winter_intraday.py) für Zustimmung
  der Verhältnisse, Störspitzen, Lücken, Wiederanlauf und Vorrang des
  regulären Schätzers.
