# PER · Effizienz

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-per-0001"></a>
### REQ-PER-0001 · SVF-Cache

Identische Horizontgeometrie und identische Belaubung müssen denselben SVF-Cacheeintrag verwenden.

**Abnahme** Zwei Tage auf demselben Sommerplateau treffen denselben Eintrag und ein Tag mit anderer Transmission auf der Laubrampe nicht.

**Bezug** §5.3 · UC-0005

<a id="req-per-0002"></a>
### REQ-PER-0002 · Gebündelte Routinen

Die Speicherlogik muss reguläre Änderungen je Anlage mit mindestens sechs Stunden Abstand der Routineausführung bündeln.

**Abnahme** Mehrere Änderungen innerhalb des Fensters verschieben den geplanten Termin nicht und bei Neustart bleibt der letzte Routinetermin wirksam.

**Bezug** §16.3 · UC-0015

<a id="req-per-0003"></a>
### REQ-PER-0003 · Gemeinsamer Registry-Cache

Beide Karten müssen pro Websocket-Verbindung einen Registry-Cache und ein gemeinsames Registry-Abonnement verwenden.

**Abnahme** Zwei Karten lösen unveränderte IDs ohne wiederholte Vollabfrage auf und nach Entfernen der letzten Karte endet das Registry-Abonnement.

**Bezug** §18.3 · UC-0016

<a id="req-per-0005"></a>
### REQ-PER-0005 · Lokale SVF-Integrationsbänder

Die SVF-Integration muss je Azimutspalte nur die wirksamen Höhenknoten ihrer Nachbarzeilen verarbeiten.

**Abnahme** Ein maximal dichtes Testprofil bleibt innerhalb des aus den lokalen Knoten abgeleiteten Operationsbudgets und stimmt mit unabhängiger Quadratur überein.

**Bezug** §5.3 · UC-0005

<a id="req-per-0006"></a>
### REQ-PER-0006 · Store-Rückmeldung über Lernerpersistenz

Erforderliche Learner-Store-Aufrufe müssen ihre Werte bis in den Schreibsnapshot übertragen und synchrone Setterfehler an die aufrufende Operation melden.

**Abnahme** Bias, Shademap und Drift erscheinen nach Persistenz im Store-Snapshot und ein erzwungener Setterfehler erreicht als Ausnahme den Aufrufer.

**Bezug** §16.3 · UC-0015

<a id="req-per-0007"></a>
### REQ-PER-0007 · Wiederholung einer Prüfentscheidung

Nach einem Fehler beim Schreiben einer Scoreboard-Prüfung muss die identische Prüfentscheidung erneut gespeichert werden können.

**Abnahme** Ein fehlgeschlagener Setter lässt den Store unverändert, ein zweiter identischer Aufruf übernimmt die vermerkte Entscheidung.

**Bezug** §16.3 · UC-0015

<a id="req-per-0008"></a>
### REQ-PER-0008 · Kurzrevisionen im regulären Store-Flush

Kurzrevisionen müssen beim regulären oder finalen Flush erhalten bleiben und dürfen keine zusätzliche Routinepersistenz einplanen.

**Abnahme** Zwei Revisionen starten keinen weiteren Routine-Save und sind nach dem Abschluss-Flush und Neustart im Archiv verfügbar.

**Bezug** §16.3 · UC-0015
