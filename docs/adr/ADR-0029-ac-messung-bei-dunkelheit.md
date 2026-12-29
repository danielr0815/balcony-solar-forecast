# ADR-0029: AC-Messung bei Dunkelheit

**Anforderungen** REQ-EVA-0056 REQ-FCT-0006

Status: Akzeptiert, umgesetzt in v0.38.0.

## Kontext

Ein gemeinsamer AC-Messpunkt zeigte beim Beginn der Batterieladung über
längere Zeit rund 30 W scheinbare Erzeugung. Sie begann vor der ersten
Hoymiles-Meldung und war auch bei belegter Dunkelheit messbar. Die genaue
physikalische Ursache blieb offen. Ein unplausibler Tageswert kann Projektion,
AC-Bewertung und Wirkungsgradtraining verfälschen.

## Entscheidung

Nach Vorzeichenkorrektur sperren drei aufeinanderfolgende vollständige
Fünfminutenmittel mit jeweils mindestens 15 W Erzeugung bei höchstens
−7° Sonnenhöhe am jeweiligen Intervallmittelpunkt die Tagesprojektion
(SPEC §14.1), die neue AC-Tageswertung und die Wirkungsgradkalibrierung
dieses Ortstags (SPEC §15.2). Die Mindestfolge entspricht 3,75 Wh und
liegt damit über dem bestehenden Rauschbudget von 3 Wh. Die Prüffolge
beginnt an der lokalen Mitternacht, auch wenn dort eine UTC-Stunde
angeschnitten wird. Eindeutige, abgeschlossene Intervalle sind Voraussetzung.

## Alternativen und Folgen

Ein fester Offset wäre nur mit einer kalibrierten, reproduzierbaren
Abweichung vertretbar. Fehlende Hoymiles-Meldungen eignen sich allein
kaum als Gegenbeleg, weil die Wechselrichter erwartungsgemäß abschalten.
Die Sperre behandelt den gesamten Ortstag als ungeeignet für die genannten
AC-Verwendungen. Rohmessung, reine Prognose, DC-Lernen und bereits
gespeicherte Bewertungen bleiben erhalten. Fehler, die ausschließlich
bei Tageslicht auftreten, liegen außerhalb der Erkennung.

## Implementierung und Nachweise

- [Recorder-Prüfung](../../custom_components/balcony_solar_forecast/_actuals.py) mit
  `async_read_ac_actuals` und der [HA-freien Dunkelheitssperre](../../custom_components/balcony_solar_forecast/core/measurement_quality.py)
  `unexpected_dark_ac`.
- [Tagesprojektion](../../custom_components/balcony_solar_forecast/_day_projection.py)
  mit `prefix` und dem Status `unexpected_dark_ac`.
- [AC-Wertung](../../custom_components/balcony_solar_forecast/_ac_score.py) mit
  `assess_ac_day` und [η-Kalibrierung](../../custom_components/balcony_solar_forecast/_nightly.py)
  mit `train_inverter_cal` verwenden den geprüften Recorder-Abruf.
- [Regressionstests](../../tests/test_dark_ac.py) für beide Vorzeichen,
  Grenzwerte, Lücken, Duplikate und lokale Mitternacht bei gebrochenem UTC-Versatz.
