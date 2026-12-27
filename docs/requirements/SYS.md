# SYS · System und Ablauf

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-sys-0001"></a>
### REQ-SYS-0001 · Eigenständige Integration

Die Integration muss ihre Prognose über Standard-Schnittstellen von Home Assistant bereitstellen.

**Abnahme** Ein aufgesetzter Config-Entry stellt seine Prognosesensoren und Aktionen ohne geladenes Konsumentenprojekt bereit.

**Bezug** §2 · UC-0007

<a id="req-sys-0002"></a>
### REQ-SYS-0002 · HA-freier Rechenkern

Der Rechenkern muss ohne Home-Assistant-Importe auskommen.

**Abnahme** Die Importprüfung beanstandet einen Home-Assistant-Import in einer Datei unter core.

**Bezug** §2 · UC-0007

<a id="req-sys-0003"></a>
### REQ-SYS-0003 · Rechentakt

Der Coordinator muss standardmäßig alle 15 Minuten eine Neuberechnung anstoßen.

**Abnahme** Ein Entry mit Standardwerten plant zwei aufeinanderfolgende Neuberechnungstermine im Abstand von 900 Sekunden.

**Bezug** §2 · UC-0007

<a id="req-sys-0004"></a>
### REQ-SYS-0004 · Asynchrone Berechnung

Der Coordinator muss den Engine-Durchlauf an den HA-Executor delegieren.

**Abnahme** Ein kontrolliert blockierter Engine-Durchlauf lässt eine zwischenzeitlich geplante Event-Loop-Aufgabe durchlaufen.

**Bezug** §2 · UC-0007

<a id="req-sys-0005"></a>
### REQ-SYS-0005 · Atomare Veröffentlichung

Der Coordinator muss neue Prognose und zugehörigen Intraday-Stand gemeinsam nach erfolgreichem Rechenlauf veröffentlichen.

**Abnahme** Wird der Rechenlauf abgebrochen, bleiben sowohl veröffentlichte Prognose als auch Intraday-Ring und Skalar auf dem vorherigen Stand.

**Bezug** §2 · UC-0007

<a id="req-sys-0006"></a>
### REQ-SYS-0006 · Zeitzonenwechsel

Der Coordinator muss eine bei Wechsel der HA-Zeitzone laufende Berechnung verwerfen.

**Abnahme** Wechselt die HA-Zeitzone während des Engine-Aufrufs, wird dessen Ergebnis nicht veröffentlicht.

**Bezug** §2 · UC-0007

<a id="req-sys-0007"></a>
### REQ-SYS-0007 · Unabhängige Nachtwertung

Die Veröffentlichung einer Prognose muss eine während der Berechnung neu veröffentlichte Nachtwertung erhalten.

**Abnahme** Wird im pausierten Engine-Lauf eine neuere Wertung veröffentlicht, ist sie auch nach der anschließenden Prognoseübernahme sichtbar.

**Bezug** §2 · UC-0007

<a id="req-sys-0008"></a>
### REQ-SYS-0008 · Standorttrennung

Jeder Config-Entry muss eigenen Coordinator, Store und Lernzustand verwenden.

**Abnahme** Zwei verschieden benannte Entries können denselben Messkanal binden und behalten unterschiedliche Entitäts- und Repair-Kennungen.

**Bezug** §2 · UC-0007
