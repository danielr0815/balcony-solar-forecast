# ADR-0032: Optionale Begrenzung nächtlicher Lernschritte

**Anforderungen** REQ-LRN-0120 REQ-LRN-0121

Status: Akzeptiert für den zuschaltbaren Testbetrieb am 29.12.2026.

## Kontext

Nach dem Wiederöffnen der Kovarianz kann eine einzelne unerwartete Wetterlage
fast das gesamte Gewicht erhalten. Ein bisher angewendeter Faktor ändert
sich dann sprunghaft. Eine pauschal kleinere Anfangskovarianz würde auch die
gewünschte Anpassung bei der Ersteinrichtung bremsen.

## Entscheidung

Der nächtliche Lerner begrenzt auf ausdrücklichen Wunsch die Änderung eines
bereits aktiven Faktors auf ±0,15 je akzeptierter Beobachtung (SPEC §9.5).
Der Wert orientiert sich am bisherigen Schrittmaß der Intraday-Korrektur.
Gezählt wird die Evidenz vor dem Update. Die Kovarianz folgt der normalen
RLS-Rekursion. Dieselbe Messung darf nur einmal eingehen. Bei wiederholter
Bestätigung passt sich der Faktor weiter an. Der Schalter verändert die
Identität der Vergleichsserie und bewahrt die bisherigen Lernwerte.

## Folgen und Nachweise

Ein gepaarter historischer Versuch ergab über 28 vollständig belegte Tage
rund 6,9 % weniger absoluten Stundenfehler gegenüber der simulierten
Referenz. Das 95-%-Intervall der Verbesserung schließt null ein. Beide
Varianten verwenden rekonstruierte Zustände. Die tatsächliche archivierte
Prognose war im Mittel genauer als beide Simulationen. Eine allgemeine
Umstellung ist damit nicht belegt. Bei einem dauerhaften Wechsel kann die
Begrenzung die Anpassung verzögern. Sie bleibt standardmäßig aus.

- [RLS-Schritt und Tageslernen](../../custom_components/balcony_solar_forecast/core/bias.py) und [Nachtlauf](../../custom_components/balcony_solar_forecast/_nightly.py).
- [Grenzwerte](../../tests/core/test_bias.py), [Konfiguration](../../tests/test_config_flow_options_switches.py) und [Vergleichsidentität](../../tests/test_coordinator_learning.py).
