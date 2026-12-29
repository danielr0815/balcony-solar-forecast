# ADR-0038: Vorlaufvergleich auf archivierten DC-Viertelstunden

**Anforderungen** REQ-EVA-0062 REQ-EVA-0063 REQ-EVA-0064 REQ-STO-0047 REQ-DIA-0042

Status: Akzeptiert am 29.12.2026.

## Kontext

Eine Stunde Messwerte verrät weder die damalige Wettervorhersage noch die
kurzfristig verfügbare Messung. Eine nachträgliche Rechnung mit heutigem
Lernstand würde künftiges Wissen in den Vergleich tragen. Umgekehrt können
vorhandene, zeitlich belegte Originalausgaben sofort genutzt werden.

## Entscheidung

Bei aktivem Scoreboard protokolliert die Integration für sechs festgelegte
Vorläufe die letzte frische Ausgabe im jeweiligen Zeitfenster. Sie bindet
die drei DC-Kurven an dieselbe Zielviertelstunde, Wetterlage und Messbasis.
Zu den Eingaben zählen die damals verfügbaren Panelverhältnisse, sofern
frisch und zeitlich belegt. Nur gemeinsame gültige Messintervalle zählen.
Fehlstellen bleiben sichtbar. Die Nachtverarbeitung nutzt die vorhandene
Messung. Sie löst keine zusätzliche Recorder-Abfrage aus (SPEC §15.2).

Die Detaildaten bleiben in einem lokalen Ring mit 45 Zieltagen. Der Ring
nutzt die vorhandene Speicherroutine. Alte Speicherstände bleiben lesbar.
Für längere Versuche exportieren Administratoren die Tage getrennt und
bewahren sie privat auf. Die Diagnose enthält nur zusammengefasste Werte.
Die Offline-Auswertung gruppiert nach Software, Modell, Konfiguration,
DC-Quellen und Zeitzone. Eine Prüfsumme erkennt eine Beschädigung, belegt
aber weder Urheberschaft noch Vollständigkeit des Archivs.

## Folgen

Ein Jahresvergleich ist ohne erneute Wartefrist möglich, soweit geeignete
Ausgaben und Messungen vorliegen. Kurze Zeitfenster und gemischte Versionen
können Hypothesen liefern. Eine Modellentscheidung verlangt den getrennten
Testzeitraum und sämtliche Kriterien aus SPEC §21. Der Vergleich beeinflusst
weder Prognosen noch Lernzustände. Kandidaten werden nie automatisch aktiviert.
