# Wiederverwendbarer Projektauftrag

Den folgenden Text in einer neuen Sitzung im Zielprojekt verwenden. Projektspezifische Vorgaben können am Anfang ergänzt werden.

---

Übernimm die Analyse, Umsetzung und unabhängige Prüfung einer wartbaren Anforderungsdokumentation für das aktuelle Projekt. Arbeite im Repository. Liefere die tatsächlichen Dateien, die Migration und die ausführbaren Prüfungen. Beachte lokale Regeln, bestehende Formate, Sprachen und Build-Werkzeuge. Erhalte fremde Änderungen. Veröffentliche nichts und ändere kein Produktverhalten ohne gesonderten Auftrag.

## 1. Bestand und Geltung klären

- Ermittle Nutzergruppen, Anwendungsfälle, Systemgrenzen, fachliche Regeln, Qualitätsziele und Betriebsbedingungen. Prüfe Spezifikationen, Architekturentscheidungen, Anleitungen, öffentlich zugesicherte Schnittstellen, Konfiguration, Quellcode, Tests und CI.
- Dokumentiere je Quelle Geltungsbereich und Verbindlichkeit. Trenne vereinbarte Anforderungen, beobachtetes Verhalten, historische Begründungen und Vorschläge. Kennzeichne Widersprüche, fehlende Nachweise und offene Entscheidungen mit Fundstelle und Auswirkung. Leite aus einem Implementierungsdetail allein keine verbindliche Anforderung ab.
- Sichere den Ausgangsstand. Ermittle vor der Migration die Mengen an Dokumenten, Regeln, Entscheidungen, Tests und vorhandenen Verweisen. Schütze private Daten und lokale Werkzeuge vor öffentlichen Exporten.

## 2. Einen lesbaren Vertrag aufbauen

- Erhalte vorhandene stabile IDs, Abschnittsnummern und externe Links. Wähle wenige, zum Projekt passende, dauerhafte Fachkategorien mit einem kurzen Präfix und erkläre deren Grenzen. Verwende beispielsweise REQ-AUTH-0001 für eine Anforderung, UC-0001 für einen Anwendungsfall, ADR-0001 für eine Architekturentscheidung und TEST-00001 für einen Test. Nummeriere fortlaufend, unabhängig von Dateipfad, Priorität und Version. Erhalte IDs bei Umbenennungen. Reserviere entfallene IDs dauerhaft und verweise bei Teilung oder Ablösung auf Nachfolger.
- Schaffe einen zentralen Einstieg mit Systemgrenzen, Begriffen, Kategorien, Inhaltsverzeichnis und Links. Pflege jede verbindliche Regel an genau einer Stelle. Teile große Spezifikationen in thematische Quelldokumente auf und erzeuge daraus eine gut lesbare Gesamtansicht mit stabilen Sprungzielen. Trenne Bedienungsanleitung, Historie, Planung und Architekturbegründungen.
- Beschreibe je Anwendungsfall Akteur, Ziel, Voraussetzungen, Auslöser, Normalablauf, Fehlerpfade und beobachtbares Ergebnis. Erfasse auch Inbetriebnahme, Änderung, Wiederherstellung und Außerbetriebnahme, soweit relevant.
- Formuliere je Anforderung eine einzeln prüfbare Verpflichtung mit eindeutiger ID, Titel, Kontext, Geltungsbereich und messbarem Abnahmekriterium. Berücksichtige Grenzwerte, Einheiten, Zeitbezug und Fehlerfälle. Belege Sicherheits-, Datenschutz-, Leistungs-, Bedienbarkeits- und Zuverlässigkeitsziele. Erfinde keine Schwellenwerte oder Freigaben.
- Dokumentiere je ADR Status, Kontext, Alternativen, Beschluss, Folgen und betroffene Anforderungen. Unterscheide historische und gültige Teile. Dokumentiere fehlende Entscheidungsgrundlagen als offen.

## 3. Verknüpfungen und Prüfung automatisieren

- Verbinde Anwendungsfälle mit Anforderungen, ADRs mit Anforderungen, Anforderungen und ADRs mit konkreten Implementierungssymbolen und Tests. Verwende Pfad und qualifizierten Symbolnamen. Ergänze navigierbare Rückverweise. Verlinke zusammengehörige Tests, etwa Mutation und zugehörigen Regressionstest. Nutze explizite Annotationen oder ein zentrales maschinenlesbares Register. Erzeuge abgeleitete Ansichten automatisch.
- Gleiche das Register gegen den tatsächlichen Bestand aller Testarten ab. Prüfe für jeden Test die konkrete Erwartung. Dateinamen und Suchtreffer liefern Kandidaten. Unterscheide direkt belegte Kriterien, thematische Zuordnungen, manuelle Prüfungen, externe Zuständigkeiten und echte Lücken. Dokumentiere bei manuellen Prüfungen Verfahren und erwartetes Ergebnis.
- Erzeuge eine durchsuchbare, in beide Richtungen nutzbare Übersicht und maschinenlesbare Exporte mit reproduzierbarer Sortierung. Halte die Werkzeuge einfach und nutze bestehende Projektabhängigkeiten.
- Integriere einen schreibfreien CI-Check gegen doppelte, ungültige, wiederverwendete und verwaiste IDs, fehlende Links, unbekannte Symbole, unzugeordnete Tests und veraltete Ausgaben. Ergänze gezielte Negativtests. Dokumentiere Befehle für Bearbeitung, Generierung und Prüfung sowie ein vollständiges Änderungsbeispiel.

## 4. Ergebnis nachweisen

Vergleiche vor und nach der Migration Inventar, Verweise und Verhalten. Prüfe saubere Neuerzeugung, wiederholte Generierung ohne Diff und die regulären Projektprüfungen. Lass die Zuordnung unabhängig anhand fachlicher Stichproben und kritischer Grenzfälle überprüfen. Behebe bestätigte Fehler und wiederhole betroffene Prüfungen. Melde fehlende Prüfmöglichkeiten ausdrücklich. Liefere Links zum Einstieg und den Ergebnissen, Zählungen je Nachweisart, verbleibende Lücken mit Priorität sowie einen kurzen Pflegeablauf. Behaupte vollständige fachliche Abdeckung nur bei entsprechendem Beleg.
