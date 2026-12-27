# UX · Bedienbarkeit

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-ux-0001"></a>
### REQ-UX-0001 · Geführter Abschluss

Die geführte Einrichtung darf einen Entry erst beim Absenden der Übersichtsseite anlegen.

**Abnahme** Das Hinzufügen mehrerer Module samt Gruppen lässt den Entry bis zur Bestätigung unverändert und die Übersicht zeigt alle Quellen und Gruppenzuordnungen.

**Bezug** §7.1 · UC-0001

<a id="req-ux-0002"></a>
### REQ-UX-0002 · Geführte Modulbearbeitung

Der geführte Entwurf muss einzelne Module unabhängig von den übrigen bearbeiten und entfernen lassen.

**Abnahme** Das Bearbeiten des dritten von acht Modulen lässt die sieben anderen Module unverändert.

**Bezug** §7.1 · UC-0001

<a id="req-ux-0003"></a>
### REQ-UX-0003 · Gemeinsame Gruppenfelder

Der geführte Entwurf muss AC-Grenze und Wirkungsgrad gruppenweit aus einer gemeinsamen Eingabe übernehmen.

**Abnahme** Zwei derselben Gruppe zugeordnete Module verwenden denselben Grenzwert und ohne Wirkungsgradeingabe gilt für beide 0,965.

**Bezug** §7.1 · UC-0001

<a id="req-ux-0004"></a>
### REQ-UX-0004 · Wechsel zum Standorteditor

Die geführte Übersicht muss den Übergang in den erweiterten Editor mit dem vollständigen Entwurf ermöglichen.

**Abnahme** Nach dem Wechsel bleiben Anlagenname, Standort, Messbindungen, Module und Gruppen für die Bearbeitung erhalten.

**Bezug** §7.1 · UC-0001

<a id="req-ux-0005"></a>
### REQ-UX-0005 · Intervallvorschau

Geänderte Abruf- und Neuberechnungsintervalle müssen als Alt- und Neuwert in Sekunden angezeigt werden.

**Abnahme** Ein reiner Intervallwechsel zeigt beide Sekundenwerte und meldet keinen Wechsel der Lernbasis.

**Bezug** §7.1 · UC-0001

<a id="req-ux-0006"></a>
### REQ-UX-0006 · Lernfolgen in der Vorschau

Der Rekonfigurationsdialog muss vor dem Speichern die betroffenen Modulidentitäten, Anlagenfelder und Lernfolgen anzeigen.

**Abnahme** Beim Wechsel der Modellgeometrie erscheint die geänderte Identität in der Vorschau, während der Entry bis zur Bestätigung unverändert bleibt.

**Bezug** §7.7 · UC-0002

<a id="req-ux-0007"></a>
### REQ-UX-0007 · Vorrang der Präsenzkarte

Das Präsenz-Issue muss während einer Messkanallücke die Anzeige einer zusätzlichen Strähnenkarte unterdrücken.

**Abnahme** Eine gezählte Verwurfsnacht entfernt eine bereits stehende Strähnenkarte bei fehlender Quelle und lässt den Strähnenzähler weiterlaufen.

**Bezug** §10 · UC-0014

<a id="req-ux-0008"></a>
### REQ-UX-0008 · Zugängliche dynamische Diagramme

Die Diagramme müssen beschriftete Bedienelemente, eine zugängliche Wertetabelle und bei Zustandsupdates erhaltenen Tastaturfokus bieten.

**Abnahme** Nach Tastaturbedienung und einem Zustandsupdate bleiben Fokus, geöffnete Tabelle und Scrollposition erhalten und Achsentexte sind mindestens 12 CSS-Pixel groß.

**Bezug** §18.3 · UC-0016

<a id="req-ux-0009"></a>
### REQ-UX-0009 · Bestätigte gemeinsame Profilauswahl

Die Karte muss Modul- und Hauptdatum erst nach bestätigter HA-Antwort dauerhaft als gemeinsame Auswahl anzeigen.

**Abnahme** Eine verzögerte ältere Antwort überschreibt keine neu bestätigte Auswahl und ein zurückgewiesener Abruf zeigt einen Hinweis beim betreffenden Feld.

**Bezug** §18.3 · UC-0016

<a id="req-ux-0010"></a>
### REQ-UX-0010 · Getrennte Abrufzustände

Die Verlaufskarte muss Zugriffsverweigerung, technische Fehler und erfolgreiche leere Antworten soweit unterscheidbar anzeigen und Fehler erneut abrufen können.

**Abnahme** Nach einer fehlgeschlagenen Wochenanfrage erscheint ein Fehlerhinweis und ein nachfolgender erfolgreicher Abruf stellt die Ansicht ohne Neuerstellung der Karte wieder her.

**Bezug** §18.4 · UC-0016

<a id="req-ux-0011"></a>
### REQ-UX-0011 · Navigation über den Tageswechsel

Die Verlaufskarte muss beim Tageswechsel dem aktuellen Ortstag nur in der Live-Ansicht folgen und einen manuell ausgewählten Alt-Tag erhalten.

**Abnahme** In einer am Tageswechsel offenen Live-Ansicht wird das alte Fenster geleert auch wenn ein Abruf läuft und eine offene historische Ansicht behält ihr Bezugsdatum.

**Bezug** §18.4 · UC-0016

<a id="req-ux-0012"></a>
### REQ-UX-0012 · Fehler der Dashboard-Installation

Die Dashboard-Aktion muss fehlende Ziel-Dashboards und Fehler beim Speichern als verständliche Aktionsfehler zurückgeben.

**Abnahme** Ein unbekanntes Ziel liefert einen Hinweis auf vorhandene Dashboards und ein fehlgeschlagenes Speichern meldet keinen Erfolg.

**Bezug** §18.2 · UC-0016

<a id="req-ux-0013"></a>
### REQ-UX-0013 · Lokalisierte Aktionen

Die ausgelieferten Aktionsbeschreibungen müssen konsistente deutsche und englische Schlüssel und gültige Symbole für deklarierte Aktionen verwenden.

**Abnahme** Die Übersetzungen enthalten get_forecast und die verwendeten Aktionssymbole gehören zu bekannten Aktionen und verwenden das MDI-Präfix.

**Bezug** §19 · UC-0007
