# ADR-0034: Messdauer für die DC-Verlaufskarte

**Anforderungen** REQ-UI-0030 REQ-UI-0032 REQ-SEC-0007

Status: Akzeptiert am 29.12.2026.

## Kontext

Der Mittelwert einer Stunde kann von einem einzigen Messintervall stammen.
Seine Verwendung als volle Stundenenergie überschätzt die Produktion an
den Einschalträndern. Aus dem Mittelwert ist die Messdauer nicht ablesbar.

## Entscheidung

Die vorhandene WebSocket-Antwort ergänzt für dieselben berechtigten Quellen
die Energie und die Zahl abgeschlossener eindeutiger Fünfminutenintervalle
(SPEC §18.4). Ein Wert von 120 W trägt 10 Wh bei. Zwölf gültige Werte
belegen eine Stunde. Wenn keine Feindaten vorliegen, darf ein plausibles
Mittel einer abgeschlossenen Stunde als gekennzeichnete Schätzung erscheinen.
Defekte Feindaten erhalten keinen Ersatz. Der Abfragezeitpunkt begrenzt beide
Ansichten auch bei verspäteter Antwort.

## Folgen und Nachweise

Eine zusätzliche Statistikauflösung benötigt mehr Leseaufwand. Die gemeinsame
Reduktion begrenzt die Datenmenge. Ältere Clients können weiterhin Wattwerte
lesen. Teilmessungen bleiben im Verlauf erkennbar. Die strengeren Vorgaben
für Bewertung und Training gelten unabhängig von der Anzeige.

- [Reduktion](../../custom_components/balcony_solar_forecast/core/history_energy.py) und [Karte](../../custom_components/balcony_solar_forecast/frontend/power_history_card.js).
- [Recorder-Vertrag](../../tests/integration/test_measurement_history.py), [Berechtigungen](../../tests/test_nov19_review_authorization.py) und [Tages- und Wochenansichten](../../tests/harness/cards_production_coverage.mjs).
