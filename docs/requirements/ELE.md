# ELE · Elektrik

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-ele-0001"></a>
### REQ-ELE-0001 · Elektrische Leistungsberechnung

Die Engine muss aus der Einstrahlung zunächst DC-Modulleistung und daraus begrenzte AC-Gruppenleistung berechnen.

**Abnahme** Zwei Module mit zusammen 1000 W DC an einer 800-W-Gruppe mit η 0,95 ergeben 800 W AC.

**Bezug** §6 · UC-0004

<a id="req-ele-0002"></a>
### REQ-ELE-0002 · Ross-Zelltemperatur

Die Leistung muss über eine Zelltemperatur aus Umgebungstemperatur plus Ross-Koeffizient mal POA mit einem Temperaturkoeffizienten von minus 0,34 Prozent pro Kelvin korrigiert werden.

**Abnahme** Bei 15 Grad Umgebungstemperatur, 500 W/m² POA und Ross-Koeffizient 0,04 beträgt die Zelltemperatur 35 Grad und der Temperaturfaktor gegenüber 25 Grad 0,966.

**Bezug** §6.1 · UC-0004

<a id="req-ele-0003"></a>
### REQ-ELE-0003 · DC-Systemwirkungsgrad

Die DC-Leistung muss linear mit dem konfigurierten ebeneneigenen Wirkungsgrad skaliert werden.

**Abnahme** Sinkt efficiency bei ansonsten gleichen Eingaben von 1 auf 0,8, beträgt die DC-Leistung 80 Prozent des Ausgangswerts.

**Bezug** §6.2 · UC-0004

<a id="req-ele-0004"></a>
### REQ-ELE-0004 · Gruppenwirkungsgrad

Die AC-Gruppenleistung muss sich aus dem Gruppenwirkungsgrad mal korrigierter DC-Gruppensumme begrenzt durch ac_limit_w ergeben.

**Abnahme** Eine Gruppe mit 500 W korrigiertem DC, η 0,96 und 800 W Grenze meldet 480 W AC.

**Bezug** §6.3 · UC-0004

<a id="req-ele-0005"></a>
### REQ-ELE-0005 · Physikalischer DC-Clip-Punkt

Die DC-Gruppengrenze muss bei ac_limit_w geteilt durch den Wechselrichterwirkungsgrad liegen.

**Abnahme** Eine überlastete Gruppe mit 800 W AC-Limit und η 0,95 bleibt DC bei 800 geteilt durch 0,95 W.

**Bezug** §6.3 · UC-0004

<a id="req-ele-0006"></a>
### REQ-ELE-0006 · Proportionale Clamp-Verteilung

Die auf das Gruppenlimit gekappte Leistung muss proportional zu den unkorrigierten Anteilen am jeweiligen Clamp-Eingang auf die beteiligten Ebenen entfallen.

**Abnahme** Bei 430 W je Eingang erhält jeder Ausgang die Hälfte der DC-Grenze. Bei 600 W und 300 W bleibt das Verhältnis zwei zu eins erhalten.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0007"></a>
### REQ-ELE-0007 · Letzter DC-Clamp

Die korrigierte DC-Leistung muss nach Day-ahead-Bias und Intraday-Skalar erneut gegen den physischen Clip-Punkt geprüft werden.

**Abnahme** Ein Hochkorrekturfaktor erzeugt oberhalb einer ausgelasteten Gruppengrenze weder zusätzlichen DC-Ausgang noch AC-Ausgang.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0008"></a>
### REQ-ELE-0008 · Freie Module

Ebenen ohne Wechselrichtergruppe müssen beide DC-Clamps ohne Deckel passieren.

**Abnahme** Ein freies Modul behält seine korrigierten Watt auch neben einer bereits voll ausgelasteten Gruppe.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0009"></a>
### REQ-ELE-0009 · DC-Lernbasis

Die Lernschichten und die Bewertungsgrundlage müssen DC-Prognose und gemessene DC-Leistung vergleichen.

**Abnahme** Eine reine AC-Wirkungsgradänderung bei ungeclippter DC-Leistung ändert das DC-Lernsignal nicht.

**Bezug** §6.5 · UC-0004

<a id="req-ele-0016"></a>
### REQ-ELE-0016 · Begrenzter Wechselrichterwirkungsgrad

Die AC-Umrechnung muss einen Gruppenwirkungsgrad außerhalb des zulässigen Intervalls an der jeweiligen Intervallgrenze einsetzen.

**Abnahme** Bei einem zu hohen beziehungsweise zu niedrigen Wirkungsgrad ergibt sich unterhalb des Clippings die DC-Leistung multipliziert mit der oberen beziehungsweise unteren Wirkungsgradgrenze.

**Bezug** §6.3 · UC-0004

<a id="req-ele-0017"></a>
### REQ-ELE-0017 · Konfigurierter Wechselrichterwirkungsgrad

Die AC-Umrechnung muss explizite Gruppenwirkungsgrade verwenden und für nicht konfigurierte Gruppen und freie Module den Standardwirkungsgrad nutzen.

**Abnahme** Gleiche DC-Leistungen in Gruppen mit unterschiedlichen Wirkungsgraden führen zu passenden getrennten AC-Werten und ein freies Modul nutzt den Standardwirkungsgrad.

**Bezug** §6.3 · UC-0004

<a id="req-ele-0018"></a>
### REQ-ELE-0018 · Clamp nur bei Überschreitung

Der Gruppen-Clamp muss Gruppen an oder unter der DC-Grenze unverändert lassen.

**Abnahme** Eine Gruppe unter oder genau auf ihrem DC-Clip-Punkt behält jeden Modulwert einschließlich null.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0019"></a>
### REQ-ELE-0019 · Unvollständige Clamp-Gruppen

Der Gruppen-Clamp muss fehlende Modulmitglieder überspringen und darf keine zusätzlichen Moduleinträge erzeugen.

**Abnahme** Eine leere Gruppe ändert die Kurve nicht und ein fehlendes Mitglied wird nicht als Ausgangswert erfunden.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0020"></a>
### REQ-ELE-0020 · Robuste isolierte Gruppenbegrenzung

Die Gruppenbegrenzung muss bei gültiger Eingabe endliche Werte zurückgeben und unabhängige Ausgangswerte berechnen.

**Abnahme** Ein überlastetes Watt-Mapping mit endlichen Eingaben ergibt endliche Ausgaben, und der Clamp lässt die übergebenen Werte unverändert.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0021"></a>
### REQ-ELE-0021 · Leistungszuwachs mit Einstrahlung

Die DC-Leistung muss bei konstanter Zelltemperatur mit zunehmender Einstrahlung zunehmen.

**Abnahme** Bei gleichen elektrischen Parametern steigt die positive DC-Leistung zwischen zwei positiven POA-Werten.

**Bezug** §6.2 · UC-0004

<a id="req-ele-0022"></a>
### REQ-ELE-0022 · AC-Leistung vor letzter Begrenzung

Die Engine muss korrigierte AC-Leistung vor und nach der letzten Gruppenbegrenzung auf derselben Slotachse ausgeben.

**Abnahme** Ohne Clipping sind beide Werte gleich, beim Clipping ist der Vorkappungswert größer als die ausgegebene Gruppenleistung.

**Bezug** §6.4 · UC-0004

<a id="req-ele-0023"></a>
### REQ-ELE-0023 · Gelernter Wirkungsgrad im AC-Pfad

Die Engine muss einen übergebenen gültigen gelernten Wirkungsgrad anstelle des Konfigurationswerts in der AC-Umrechnung für Gruppen und freie Module verwenden.

**Abnahme** Ein gelernter Wirkungsgrad skaliert ohne Clipping sowohl die korrigierte AC-Leistung als auch deren Vorkappungsdiagnose.

**Bezug** §6.3 · UC-0004

<a id="req-ele-0024"></a>
### REQ-ELE-0024 · Korrektur auf begrenzter Basis

Die Leistungskorrektur muss ihren Slotfaktor auf die bereits erstmals gruppenbegrenzte DC-Kurve anwenden.

**Abnahme** Ein Faktor 0,8 reduziert eine zuvor gekappte DC-Leistung auf 80 Prozent des physischen Clip-Punkts.

**Bezug** §6.4 · UC-0004
