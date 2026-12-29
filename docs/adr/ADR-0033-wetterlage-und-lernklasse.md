# ADR-0033: Wetterlage und Lernklasse getrennt führen

**Anforderungen** REQ-WTH-0044 REQ-WTH-0045 REQ-LRN-0040 REQ-DIA-0016 REQ-EVA-0020 REQ-EVA-0057

Status: Akzeptiert am 29.12.2026.

## Kontext

Tiefe Winterwolken und kurze Sicht teilen eine historische Lernklasse. Eine
neue Aufteilung würde Faktoren und Prognosebänder auf kleinere Stichproben
verteilen. Den alten Archiven fehlen die Belege für eine verlässliche
rückwirkende Trennung. Gemeinsame Leistungseinbrüche allein zeigen keine
Sichtweite an.

## Entscheidung

Der Klassifikator behält seine vier Zellnamen. Die Ausgabe trägt ergänzend
die Wetterlage nach SPEC §8. Stündliche Übergänge zwischen unterschiedlichen
Lagen sperren die Stunde für Bias und Quantile (§9.5). Die archivierte
Prognose und die für die Statistik maßgebliche Klasse bleiben erhalten.
Der beobachtende Panelindikator meldet Nebelverdacht nur bei anhaltender
Abschwächung und vorhergesagter Sicht unter 1000 Metern (§14.6).

Der passive Vergleich M4/M8 schließt Wechselstunden auch innerhalb derselben
Klasse aus `shadow_trial.hourly_by_weather` aus. Die gemeinsame Wertung
beider Modelle über alle gepaarten Stunden bleibt erhalten. Der Vergleich
der Korrekturschichten in `correction_by_weather` verwendet weiterhin die
dominante Ausgabeklasse (§15.2).

## Folgen und Nachweise

Veränderliche Stunden liefern weniger Lernproben. Alte Ausgaben bleiben
ohne nachträglich geschätzte Detailklasse lesbar. Die neue Unterscheidung
ermöglicht eine spätere getrennte Auswertung.

- [Wetterlage](../../custom_components/balcony_solar_forecast/core/bias.py) und [Stundenbildung](../../custom_components/balcony_solar_forecast/core/learning_inputs.py).
- [Winterwechsel](../../tests/core/test_winter_regimes.py), [Nebelverdacht](../../tests/test_panel_weather_observer.py) und [Archiv](../../tests/test_forecast_history.py).
