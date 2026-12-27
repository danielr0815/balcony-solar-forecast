# SEC · Schutz und Berechtigungen

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-sec-0001"></a>
### REQ-SEC-0001 · Redigierte Abruffehler

Fehler des historischen Wetterabrufs müssen ohne Standortdaten, Anfrage-URL und Anbieterinhalte bis zu Meldung, Log und verketteter Ausnahme weitergegeben werden.

**Abnahme** Ein fehlerhafter Anbieter liefert eine Antwort mit Koordinaten und Testinhalt und keines dieser Merkmale erscheint im ausgegebenen Fehler oder Log.

**Bezug** §12.1 · UC-0012

<a id="req-sec-0002"></a>
### REQ-SEC-0002 · Stabile Import-Zielbindung

Der direkte Dateiimport muss durchgehend an dieselbe registrierte Coordinator-Instanz gebunden bleiben.

**Abnahme** Ein Reload während des Dateilesens führt beim Import zu einem Validierungsfehler ohne Übernahme in die neu geladene Anlage.

**Bezug** §12.5 · UC-0012

<a id="req-sec-0003"></a>
### REQ-SEC-0003 · Redigierter Download

Der Diagnose-Export muss Standortkoordinaten auf oberster Ebene und in verschachtelten Daten redigieren.

**Abnahme** Ein Download mit Koordinaten auf beiden Ebenen enthält weder die Rohkoordinate noch eine verschachtelte Kopie.

**Bezug** §14.6 · UC-0014

<a id="req-sec-0004"></a>
### REQ-SEC-0004 · Privater Zugriff auf Messzustände

Die generierten Zusammenfassungen müssen die für den Benutzer verfügbaren Frontend-Zustände verwenden und private Modulbindungen aus den gemeinsamen Konfigurationsdaten heraushalten.

**Abnahme** Eine erzeugte Zusammenfassung enthält weder serverseitige Messwertvorlagen noch private Modul-Entity-IDs.

**Bezug** §18.2 · UC-0016

<a id="req-sec-0005"></a>
### REQ-SEC-0005 · Adminberechtigung des Installers

Die Dashboard-Installation muss Benutzeraufrufe vor Auflösung und Schreiben des Dashboards auf HA-Adminrechte prüfen.

**Abnahme** Ein Benutzer ohne Adminrecht erzeugt keinen Dashboard-Schreibzugriff, während ein berechtigter Aufruf die vorhandene Storage-Schnittstelle verwenden kann.

**Bezug** §18.2 · UC-0016

<a id="req-sec-0006"></a>
### REQ-SEC-0006 · Eindeutige Anlagenwahl

Die Karten müssen ihre Aktionsaufrufe an die ausgewählte Anlage binden und bei mehrdeutiger Anlagenwahl einen Hinweis ausgeben.

**Abnahme** Bei zwei Anlagen und expliziter Entry-ID gehen Profilabfragen nur an diese ID und ohne eindeutige Wahl erscheint der Auswahlhinweis.

**Bezug** §18.3 · UC-0016

<a id="req-sec-0007"></a>
### REQ-SEC-0007 · Einzelrechte beim Messhistorienabruf

Der Messhistorienabruf muss die Leserechte auf den Summensensor und jede konfigurierte Modulquelle getrennt prüfen und das Fenster auf acht Tage begrenzen.

**Abnahme** Eine verweigerte Einzelquelle erscheint weder in der Historie noch mit Namen oder Anzahl in der Antwort und eine geänderte Berechtigung wird beim folgenden Abruf wirksam.

**Bezug** §18.4 · UC-0016

<a id="req-sec-0008"></a>
### REQ-SEC-0008 · Sofortiges Entfernen alter Messdaten

Die Verlaufskarte muss beim Anlagen-, Datums- oder Zugriffswechsel bisherige Messdaten samt Legende und Tabelle bis zur erneuten Bestätigung entfernen.

**Abnahme** Nach einer Verweigerung am Tageswechsel bleibt die vorherige Messquelle unsichtbar und eine verspätete Ablehnung einer älteren Anfrage löscht keine inzwischen bestätigten Quellen.

**Bezug** §18.4 · UC-0016

<a id="req-sec-0009"></a>
### REQ-SEC-0009 · Optionale Module ohne Messbindung

Die optionale Modulantwort darf nur die tatsächlich archivierten Modulkurven und öffentliche Metadaten ohne interne Messbindungen ausgeben.

**Abnahme** Ohne include_planes fehlt der Modulblock und nach Aktivierung sind vorhandene Kurven sichtbar, aber keine privaten Bindungshashes oder Recorder-Reihen.

**Bezug** §18.4 · UC-0016

<a id="req-sec-0010"></a>
### REQ-SEC-0010 · Adminprüfung vor Ressourcenzugriff

Die sechs administrativen Aktionen müssen Benutzer ohne HA-Adminrecht vor Datei-, Recorder- oder Netzwerkzugriff abweisen.

**Abnahme** Ein expliziter Benutzer ohne Adminrechte erreicht weder den jeweiligen Handler noch einen Resourcezugriff und die Adminliste der SPEC stimmt mit der Registrierung überein.

**Bezug** §19 · UC-0007

<a id="req-sec-0011"></a>
### REQ-SEC-0011 · Berechtigte Quellenauskunft für DC-Summe

Die Messquellenauskunft muss eine für den Benutzer lesbare passende und aktivierte DC-Summenentität der angeforderten Anlage voraussetzen.

**Abnahme** Berechtigter Zugriff auf die aktuelle Summe liefert nur erlaubte Quellen, fehlende Berechtigung und falsche oder deaktivierte Summe liefern unterschiedliche Fehlercodes.

**Bezug** §18.4 · UC-0016

<a id="req-sec-0012"></a>
### REQ-SEC-0012 · Redigierter Live-Wetterabruf

Der Live-Wetterabruf muss fehlerhaften Anbieterinhalt ohne Koordinaten und Anfrageparameter melden.

**Abnahme** Eine fehlerhafte Antwort mit Standortparametern erzeugt eine FetchError ohne diese Parameter in Fehlertext oder sichtbarer Kette.

**Bezug** §3 · UC-0003

<a id="req-sec-0013"></a>
### REQ-SEC-0013 · Private Einzelmessquellen der DC-Summe

Die Attribute der DC-Summe dürfen nur öffentliche Kanalzahlen und keine Identitäten oder modulbezogenen Grenzwerte enthalten.

**Abnahme** Selbst beim Ausschluss eines unplausiblen Messwerts sind nur Gesamt-, Melde- und Verwurfzahl sichtbar.

**Bezug** §14.3 · UC-0008

<a id="req-sec-0014"></a>
### REQ-SEC-0014 · Freigegebene Importdatei

Der Dateiimport muss die HA-Pfadfreigabe beachten und Lesefehler melden.

**Abnahme** Ein verweigerter Pfad wird vor dem Lesen abgelehnt. Eine nicht lesbare Datei löst keinen Import aus.

**Bezug** §19 · UC-0012

<a id="req-sec-0015"></a>
### REQ-SEC-0015 · Herkunftsbindung der Datenerfassung

Der REST-Client der Auswertung darf die Autorisierung nur bei einer Weiterleitung innerhalb desselben Ursprungs weiterreichen.

**Abnahme** Ein Wechsel von Host, Schema oder effektivem Port wird abgelehnt. Ein expliziter HTTPS-Standardport bleibt zulässig.

**Bezug** §21 · UC-0018

<a id="req-sec-0016"></a>
### REQ-SEC-0016 · Zielbindung der DC-Tagesprüfung

Die DC-Tagesprüfung muss nach einem Anlagenwechsel während des Abrufs das Ergebnis verwerfen und interne Fehlerdetails zurückhalten.

**Abnahme** Ein ausgetauschter Coordinator löst einen Validierungsfehler aus. Bei einem internen Fehler enthält die Antwort keine vertraulichen Ausnahmetexte.

**Bezug** §19 · UC-0007
