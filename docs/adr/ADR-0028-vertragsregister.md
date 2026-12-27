# ADR-0028: Stabile Fachkennungen und reproduzierbare Verweise

**Anforderungen** REQ-QUA-0021 REQ-QUA-0025 REQ-QUA-0005 REQ-QUA-0006

Status: Akzeptiert

## Kontext

Eine Abschnittsnummer kann gleichzeitig mehrere unabhängig prüfbare Regeln
bezeichnen. Testnamen ändern sich bei Refactorings. Ein bloßer Dateiverweis
erlaubt dann keine zuverlässige Suche nach der betroffenen Regel.

## Entscheidung

Wir führen dauerhafte Identitäten für Anforderungen, Anwendungsfälle,
Entscheidungen und Testdefinitionen. §1.3 regelt die Pflege, §1.4 und §21
die Prüfung. Das Präfix benennt das ursprüngliche Fachgebiet. Eine
Umbenennung oder Verschiebung ändert keine Identität.

Markdown bleibt redaktionelle Quelle. Explizite Tabellen ordnen qualifizierte
Symbole und Testfälle zu. Register und Gesamtfassung werden reproduzierbar
erzeugt. Jede öffentliche Testdefinition braucht mindestens einen direkten
Bezug zu einer Einzelregel. Weitere Abschnittsverweise dienen der Einordnung.
Der Prüfer erkennt auch automatisierbare Einzelregeln ohne Test.
Ein Testanker bezieht sich auf einen Abschnitt. Seine Zuordnung zu
einer Regel allein sagt nichts über die Wirksamkeit seiner Assertions aus.

## Alternativen und Folgen

Laufende Kapitelnummern als Kennung würden Umgliederungen erschweren.
Ein externer Dienst würde eine zusätzliche Voraussetzung für lokale Prüfungen
schaffen. Die gewählten Dateien lassen sich offline prüfen und gemeinsam
reviewen. Änderungen an Symbolnamen erfordern Pflege der Tabellen. Inhaltliche
Passung und die Vollständigkeit des Vertrags bleiben Gegenstand des Reviews.
