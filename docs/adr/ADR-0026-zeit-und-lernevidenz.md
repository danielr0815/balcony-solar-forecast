# ADR-0026: Zeitbezug und Nachweise für Lernen und Wertung

**Anforderungen** REQ-STO-0007 REQ-WTH-0004 REQ-WTH-0006 REQ-WTH-0007 REQ-API-0016 REQ-LRN-0058 REQ-LRN-0059 REQ-LRN-0062 REQ-LRN-0063 REQ-LRN-0064 REQ-EVA-0009 REQ-EVA-0010 REQ-EVA-0011 REQ-EVA-0012 REQ-EVA-0013 REQ-EVA-0025 REQ-BST-0009 REQ-BST-0010 REQ-BST-0011

Status: Accepted, umgesetzt und am 27.12.2026 dokumentiert.

## Ausgangslage

Die Prognose wird vor der Messung veröffentlicht. Wetter, Zählerstände und
Lernzustand können sich bis zur nächtlichen Auswertung ändern. Eine lokale
Datumsangabe allein identifiziert weder die Ausgabe noch die Messintervalle.

## Entscheidung

- Für SPEC §3 und §16.2 bleiben Wetterherkunft und archivierte Ausgabe getrennt.
  Der Vergleich verwendet die damals veröffentlichten Kurven und Messbindungen.
  Stunden werden über ihre UTC-Intervalle zugeordnet. Die Ausgabezeitzone bestimmt
  den Ortstag, auch bei 23 oder 25 Stunden. Bei belegtem Zonenwechsel pausiert
  die Nachholung für diesen Tag.
- Für SPEC §9.7 und §15.2 muss die Veröffentlichung belegt sein. Ein späterer
  Rechenzeitpunkt verschiebt die Verfügbarkeit nach hinten. Ein Archivzeitpunkt
  ersetzt die Veröffentlichung nicht. Ein bestätigtes Verspätungsveto entzieht
  derselben Ausgabe die DC- und AC-Wertung.
- Für SPEC §12.4 und §9.7 gelten gemeinsame Regeln für die Stundenbelege.
  Doppelte Recorder-Mittel sperren die Stunde. Ein Wechsel des solaren
  Tagesabschnitts innerhalb der Stunde verbietet die eindeutige Zuordnung
  zu einer Bias-Zelle. Eine neue Messrevision darf die Wertung korrigieren.
  Das Training bleibt durch seine Tagesmarker vor Wiederholung geschützt.
- Die historische Einzelprüfung über `review_dc_day` benötigt wegen des
  Zugriffs auf einzelne Zähler den HA-Adminvertrag und genau eine Anlage
  (SPEC §19). Sie verändert keine gespeicherten Wertungen.

## Alternativen und Folgen

Eine Neuberechnung mit heutigen Gewichten ließe spätere Beobachtungen in die
Referenz einfließen. Die erste vollständige Messung dauerhaft festzuschreiben
würde spätere Korrekturen ignorieren. Stattdessen unterscheidet die Nachholung
fehlende Historie von konkreten Gegenbelegen, einschließlich einer gemessenen
Null. Dadurch können Wertungen entfallen und die letzten 14 gewerteten Tage
einen längeren Zeitraum umfassen. Für eine andere Zeitzone entstehen keine
künstlich verkürzten Vergleichstage.

## Implementierung und Nachweise

- `_nightly.py` mit `snapshot_issued`, `async_nightly_job` und
  `_withdraw_if_confirmed_late`, `_dc_review.py` mit `nightly` und
  `_lost_history`, `core/learning_inputs.py` mit `solar_hour_part`.
- `_nightly_measurements.py` mit `archived_day_matches_time_zone`,
  `_nightly_quality.py` mit `learning_basis_digest` und
  `_nightly_inputs.py` mit `day_ahead_training_samples`.
- `tests/test_archive_learning_generation.py` mit
  `test_archive_never_substitutes_computation_or_write_time` und
  `tests/test_ha_review_revisions.py` mit `test_full_day_recorder_revision`,
  `test_numeric_zero_replaces_bad_night_energy` und
  `test_ac_veto_during_scoreboard_pause`.
- `_services.py` mit `_handle_get_issued_forecast` und
  `_issued_response.py` mit `issued_forecast_response`.
- `_services.py` mit `async_register_services` und
  `tests/test_spec_integrity.py` mit `test_admin_actions_match_spec`.
