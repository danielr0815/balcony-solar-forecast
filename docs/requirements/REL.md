# REL · Auslieferung

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-rel-0001"></a>
### REQ-REL-0001 · Kopfversion

Der Kopfstempel der SPEC muss der ausgelieferten Integrationsversion entsprechen.

**Abnahme** Bei abweichendem Stempel gegenüber INTEGRATION_VERSION schlägt der Versionsvergleich fehl.

**Bezug** §1.1 · UC-0018

<a id="req-rel-0002"></a>
### REQ-REL-0002 · Ensembleausfall und Opt-in

Die standardmäßig ausgeschaltete Ensemblefunktion muss bei Abruffehler ohne Verlust der gelernten Ausgabe fortfahren.

**Abnahme** Bei ausgeschalteter Option ist die Ausgabe bitidentisch zum gelernten Pfad und ein fehlgeschlagener Abruf hinterlässt keinen Ensemblezustand.

**Bezug** §11.3 · UC-0011

<a id="req-rel-0003"></a>
### REQ-REL-0003 · Exklusive Bootstrap-Arbeit

Der Bootstrap muss Anlagenoperationen serialisieren und vor Abschluss bei Unload oder unverträglichem Zonenwechsel abbrechen.

**Abnahme** Ein zweiter Bootstrap unter besetztem Lock wird abgewiesen und ein vor der Übernahme gestoppter oder in eine andere Zeitzone verschobener Lauf schreibt keinen Lernstand.

**Bezug** §12.2 · UC-0012

<a id="req-rel-0004"></a>
### REQ-REL-0004 · Sichtbare Degradation

Die Ausgabe muss abhängig vom Wetteralter zwischen frischem Stand, Cache, Physik und nicht verfügbar unterscheiden.

**Abnahme** Ein simuliertes fortschreitendes Cachealter erzeugt in Reihenfolge alle Altersstufen und nach Überschreiten der letzten Grenze keine verfügbare Kurve.

**Bezug** §13 · UC-0014

<a id="req-rel-0005"></a>
### REQ-REL-0005 · Physik ohne gelernte Korrektur

Die reine Physikstufe muss die Lernkorrekturen trotz vorhandener gelernter Parameter deaktivieren.

**Abnahme** Gelernte servierreife Bias-Zellen ändern die ausgegebene Kurve in der Physikstufe nicht.

**Bezug** §13 · UC-0014

<a id="req-rel-0006"></a>
### REQ-REL-0006 · Versionierte Ressourcen

Die Integration muss beide lokalen Karten im Storage-Modus als versionierte Lovelace-Modulressourcen registrieren.

**Abnahme** Eine leere Ressourcenliste erhält genau die beiden Karten mit Versionsparameter und eine bereits passende Ressource wird nicht erneut geschrieben.

**Bezug** §18.5 · UC-0016

<a id="req-rel-0007"></a>
### REQ-REL-0007 · Finaler Flush nach laufender Arbeit

Bei Unload oder Stop muss der Store vor dem finalen Flush alle erfassten Arbeiten und begonnenen Schreibvorgänge abwarten.

**Abnahme** Ein mehrfach abgebrochener Aufruf kann nach Beendigung keinen älteren Stand schreiben und die Abschlussdaten bleiben nach Neustart erhalten.

**Bezug** §16.3 · UC-0015

<a id="req-rel-0008"></a>
### REQ-REL-0008 · Wiederholbarkeit gescheiterter Sicherungen

Ein gescheiterter Schreibvorgang muss Änderungen für Wiederholung in einer laufenden, aber niemals in einer bereits geschlossenen Instanz offenhalten.

**Abnahme** Ein Hintergrundfehler bleibt wiederholbar und eine fehlgeschlagene Migration einer aufgegebenen Instanz startet nach dem Retry keinen verwaisten Schreiber.

**Bezug** §16.3 · UC-0015

<a id="req-rel-0009"></a>
### REQ-REL-0009 · Fehlertolerante Auslieferung

Die Kartenregistrierung muss im YAML-Modus einen manuellen Hinweis melden und Fehler beim Registrieren ohne Setup-Abbruch protokollieren.

**Abnahme** Im YAML-Modus wird die Ressourcenliste nicht verändert und eine erzwungene Ausnahme bei der Registrierung verhindert das Setup nicht.

**Bezug** §18.5 · UC-0016

<a id="req-rel-0010"></a>
### REQ-REL-0010 · Validierter Freigabestand

Die Freigabeprüfung muss Versionsgleichheit, passende SPEC und Changelog sowie den erfolgreichen aktuellen Validate-Push-Lauf des exakt freizugebenden Main-Commits verlangen.

**Abnahme** Ein grüner Lauf eines anderen Commits oder ein veralteter erfolgreicher Lauf bei neuerem Fehler berechtigt nicht zur Freigabe.

**Bezug** §21 · UC-0018

<a id="req-rel-0012"></a>
### REQ-REL-0012 · Abschluss nach Plattformfreigabe

Das Entladen muss bei verweigerter Plattformfreigabe die aktive Koordinatorregistrierung erhalten und beim erfolgreichen Entladen die Nachtarbeit deregistrieren und den Store abschließen.

**Abnahme** Ein abgebrochener Unload behält den Koordinator, ein erfolgreicher Unload entfernt Registrierung und Nachtlistener und schreibt genau einmal unmittelbar.

**Bezug** §16.3 · UC-0015

<a id="req-rel-0013"></a>
### REQ-REL-0013 · Aufrufbare Kartenmethoden

Die lokal ausgelieferten Karten müssen ihre Methoden beim Anlegen einer Instanz aufrufbar lassen.

**Abnahme** Kein gleichnamiges Datenfeld verdeckt eine Klassenmethode.

**Bezug** §18.5 · UC-0016
