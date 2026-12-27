# ADR-0027: Zusammenhängende Veröffentlichung und bestätigte Speicherung

**Anforderungen** REQ-REL-0004 REQ-STO-0008 REQ-SYS-0004 REQ-SYS-0005 REQ-SYS-0008 REQ-REL-0007 REQ-REL-0008 REQ-PER-0002

Status: Accepted, umgesetzt und am 27.12.2026 dokumentiert.

## Ausgangslage

Ein Wetterabruf kann gelingen, während die anschließende Berechnung abbricht.
Parallel können Nachtwertung und Speicherauftrag fortschreiten. Ein Abbruch
des wartenden Aufrufers beendet einen bereits laufenden Schreibzugriff nicht
zuverlässig.

## Entscheidung

Die Integration veröffentlicht eine zusammenhängende Rechengeneration
(SPEC §2 und §13). Kurven, verwendetes Wetter, Intraday-Zustand und
Revisionen werden gemeinsam übernommen, sobald die abschließende Zeitprüfung
gelingt. Bis dahin darf der Wettercache bereits einen neueren Abruf enthalten.
Der Diagnosebericht unterscheidet dessen Alter vom Alter der veröffentlichten
Quelle. Bei Ausfall greift die gestufte Degradation bis zur Nichtverfügbarkeit.

Für SPEC §16.3 bündelt der Store Routineänderungen je Anlage. Migration,
Nachtabschluss, Import, Rollback, Rücksetzung und Abschluss der Instanz haben
eigene Sicherungspunkte. Auch nach Abbruch muss ein begonnener Schreibvorgang
enden, bevor ein weiterer übernehmen kann. Eine geschlossene Instanz plant
keine Wiederholung ein.

Beim Laden prüft der Store die Abschnitte einzeln (SPEC §16.4). Ein defekter
Cachezeitpunkt verwirft den Cache. Beschädigte DC-Tagessummen verlieren die
Bestätigung für den betroffenen Tag. Unabhängige gültige Daten bleiben erhalten.

## Alternativen und Folgen

Eine sofortige Übernahme jedes Teilergebnisses könnte einer alten Kurve eine
neue Quelle zuschreiben. Speichern bei jedem Abruf erzeugte zusätzliche
Schreiblast. Ausschließlich verzögertes Speichern würde auch kritische
Zustandswechsel unbestätigt lassen. Mit der gewählten Trennung kann ein harter
Absturz die letzten Routineänderungen kosten. Ein Unload kann auf laufende
Schreibarbeit warten. Eine veröffentlichte Prognose garantiert noch keinen
dauerhaft abgeschlossenen Schreibvorgang.

## Implementierung und Nachweise

- `coordinator.py` mit `_async_update_data` und `_status_for_age`,
  `_generation.py` mit `ForecastGeneration`, `_forecast_payload.py` mit
  `ForecastWindow`, `dc_payload` und `ac_payload` sowie
  `tests/test_review_generation_atomicity.py` mit
  `test_cancelled_publication_leaves_intraday_state_and_previous_result`.
- `_store_migration.py` mit `validate_state`, `store.py` mit
  `ForecastStore._schedule_save` und
  `ForecastStore.async_flush`, `tests/test_store_v2.py` mit
  `test_cancelling_checkpoint_joins_the_inflight_store_write` und
  `tests/integration/test_store_write_budget.py` mit
  `test_twice_cancelled_import_joins_executor_before_entry_close`.
