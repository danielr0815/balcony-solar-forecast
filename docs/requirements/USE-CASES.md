# Anwendungsfälle

[Zum Register](README.md) · Die verknüpften Anforderungen präzisieren Grenzwerte und Abnahmekriterien. Jede Beschreibung nennt Ausgangslage, Handlung, Ergebnis und Ausnahme.

## UC-0001 · Anlage einrichten
Der Betreiber legt in Home Assistant eine Anlage mit Standort, Modulen und Wechselrichtern an. Der Assistent prüft die Eingaben und speichert eine gültige Konfiguration. Bei widersprüchlicher Zuordnung muss der Betreiber die betroffenen Felder korrigieren können.

## UC-0002 · Anlage ändern
Der Betreiber ändert eine vorhandene Konfiguration. Die Integration unterscheidet Anzeigeänderungen und prognoserelevante Eingriffe. Unverträgliches Lernwissen darf die neue Geometrie nicht unbemerkt verzerren.

## UC-0003 · Wetter aktualisieren
Der Coordinator fordert Wetter für die konfigurierte Anlage an und wählt verwertbare Intervalle. Bei einem Ausfall verwendet er den noch zulässigen Bestand oder meldet die fehlende Grundlage.

## UC-0004 · Leistung berechnen
Der Rechenkern berechnet für verwertbare Wetterintervalle Strahlung und Modulleistung. Er berücksichtigt die konkrete Anlage und begrenzt die Ausgabe je Wechselrichter. Nachtwerte bleiben physikalisch plausibel.

## UC-0005 · Schatten beurteilen
Der Betreiber prüft bei hinterlegtem Horizont den Sonnenpfad und die Verschattung eines Moduls. Das Profil folgt der Prognoserechnung. Ein ungültiges Profil darf die gültige Konfiguration nicht ersetzen.

## UC-0006 · Heute planen
Der Betreiber liest die erwartete Tagesenergie und Restprognose. Die Integration berücksichtigt aktuelle Messungen, kennzeichnet Lücken und unterscheidet DC und AC.

## UC-0007 · Prognose weiterverwenden
Eine Automation oder das Energy-Dashboard ruft die veröffentlichte Prognose ab. Zeitbezug und Einheit bleiben eindeutig. Fehlende Daten werden gemäß Schnittstellenvertrag behandelt.

## UC-0008 · Messungen prüfen
Der Betreiber verbindet Messkanäle. Die Integration prüft Messgröße, Zeitbezug und Abdeckung. Bei fehlender belastbarer Messung unterbleibt die betroffene Auswertung.

## UC-0009 · Tagesverlauf korrigieren
Die Integration vergleicht bei Tageslicht aktuelle Messungen mit dem Modell. Fehlt im laufenden Betrieb oder nach einem Neustart genügend Evidenz, bleibt die Korrektur neutral.

## UC-0010 · Über Nacht lernen
Bei der nächtlichen Auswertung ordnet die Integration archivierte Prognosen und Messungen einander zu. Sie aktualisiert geeignete Lernschichten und verwirft ungeeignete Belege.

## UC-0011 · Unsicherheit einschätzen
Der Verbraucher fragt das Prognoseband ab. Die Integration liefert verfügbare Grenzen und deren Herkunft. Fehlende Reife bleibt erkennbar.

## UC-0012 · Lernstand rekonstruieren
Ein Administrator wertet vorhandene Historie aus oder importiert eine Datei. Er prüft das Ergebnis und übernimmt geeignete Daten. Bei einer Ablehnung bleibt der bisherige Lernstand erhalten.

## UC-0013 · Qualität vergleichen
Der Betreiber vergleicht ausgegebene Kurven mit Messungen und prüft Modellvarianten. Fehlende oder zeitlich unpassende Belege begrenzen die Aussagekraft.

## UC-0014 · Fehler eingrenzen
Der Betreiber untersucht auffällige Werte mit Status, Reparaturmeldungen und Diagnosedownload. Fehlende Messungen und unwirksame Lernschichten sollen erkennbar sein. Vertrauliche Angaben bleiben geschützt.

## UC-0015 · Zustand wiederherstellen
Nach einem Neustart lädt die Integration den gespeicherten Zustand. Sie migriert unterstützte Altstände und grenzt beschädigte Teilbereiche ein. Der Administrator kann vorgesehene Sicherungen wiederherstellen.

## UC-0016 · Dashboard bedienen
Der Betreiber installiert oder öffnet das Dashboard, wechselt Modul und Datum und vergleicht Kurven. Die Karten kennzeichnen fehlende Vergleichsdaten und unterstützen kleine Bildschirme.

## UC-0017 · Anlage entfernen
Der Administrator entfernt einen vorhandenen Eintrag. Die Integration räumt zugehörige Ressourcen gemäß Speichervertrag auf. Andere Anlagen bleiben erhalten.

## UC-0018 · Änderung prüfen und ausliefern
Ein Entwickler ändert einen Vertrag oder dessen Umsetzung, aktualisiert Dokumentation und Nachweise und prüft den Stand. Bei widersprüchlichen Versionen oder defekten Verweisen scheitert die zugehörige Prüfung.

## UC-0019 · Anlage in Betrieb prüfen
Der Betreiber vergleicht an einem klaren Tag Ausrichtung, Zeitverlauf und Messung vor Ort. Bei unklarer Wetterlage bleibt die Abnahme offen.
