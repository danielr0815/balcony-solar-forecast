# UI · Oberfläche

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-ui-0001"></a>
### REQ-UI-0001 · AC-Hauptsensoren

Die Hauptsensoren für Leistungs- und Energieprognose müssen AC-Werte melden.

**Abnahme** Korrigierte 500 W DC bei η 0,96 ergeben 480 W im Haupt-Leistungssensor.

**Bezug** §6.5 · UC-0004

<a id="req-ui-0002"></a>
### REQ-UI-0002 · Auswahl nach Identität

Die Modulwahl muss den Anzeigenamen zeigen und die stabile Modul-ID für die Wiederherstellung speichern.

**Abnahme** Nach Umbenennen der Anzeige und Reload bleibt dasselbe Modul ausgewählt.

**Bezug** §7.3 · UC-0001

<a id="req-ui-0003"></a>
### REQ-UI-0003 · Verschattungsdiagramm je Modul

Die Integration muss ein Verschattungsprofil für ein gewähltes Modul und lokales Datum aus Sonnenbahn und wirksamer Transmission bereitstellen.

**Abnahme** Die Profilwerte einer bekannten Modulgeometrie enthalten Sonne und Hindernis an den erwarteten Azimuten des gewünschten Tags.

**Bezug** §17 · UC-0005

<a id="req-ui-0004"></a>
### REQ-UI-0004 · Stabile Profilselektion

Die Profil-Auswahl muss die stabile Modul-ID wiederherstellen und die Datumsauswahl mit dem aktuellen Ortstag beginnen.

**Abnahme** Nach einer Modul-Umbenennung bleibt die wiederhergestellte Auswahl dieselbe Modul-ID und ein Neustart stellt kein altes Profil-Datum wieder her.

**Bezug** §17.1 · UC-0005

<a id="req-ui-0005"></a>
### REQ-UI-0005 · Dashboard und Karten

Die Integration muss eine Referenzvorlage und ein anlagenspezifisches Dashboard mit eigenen Profil- und Verlaufskarten bereitstellen.

**Abnahme** Die Vorlage ist als Dashboard nutzbar und der Generator bindet jede erzeugte Spezialkarte dauerhaft an den gewählten Entry.

**Bezug** §18 · UC-0016

<a id="req-ui-0006"></a>
### REQ-UI-0006 · Referenzvorlage mit Bordmitteln

Die mitgelieferte YAML-Ansicht muss ausschließlich Home-Assistant-Bordmittel verwenden und DC-Prognose mit DC-Messung vergleichen.

**Abnahme** Die Karteninventur findet nur integrierte Kartentypen und beide Serien des Leistungsvergleichs verwenden DC.

**Bezug** §18.1 · UC-0016

<a id="req-ui-0007"></a>
### REQ-UI-0007 · Lokalisierte Installation

Die Dashboard-Aktion muss vier lokalisierte Ansichten mit den tatsächlich vorhandenen Anlagenentitäten erzeugen.

**Abnahme** Ein deutsch eingestelltes HA erzeugt Heute, Verlauf, Module und Diagnose mit den tatsächlich aufgelösten Entity-IDs.

**Bezug** §18.2 · UC-0016

<a id="req-ui-0008"></a>
### REQ-UI-0008 · Verschattungsprofil-Karte

Die Profilkarte muss den wirksamen Verschattungsverlauf mit Sonnenbahn und nach Evidenz erkennbaren Gruppen- oder Einzelwerten darstellen.

**Abnahme** Bei n gleich null erscheint ein hohler Ring und nach Umschalten einer gruppierten Ebene zeigen Verlauf und Tabelle die entsprechenden Einzelwerte.

**Bezug** §18.3 · UC-0016

<a id="req-ui-0009"></a>
### REQ-UI-0009 · Modulmessung neben ausgegebener Prognose

Die Verlaufskarte muss verfügbare Modulstunden als gestapelte Messenergie und passende Live- oder Archivprognose als getrennte Linie darstellen.

**Abnahme** Ein historischer Tag mit passenden Messreihen und archivierter Ausgabe zeigt die unverändert archivierte Linie mit Herkunft und ein Fehltreffer lässt die Linie mit Datums-Hinweis aus.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0010"></a>
### REQ-UI-0010 · Passende Vergleichsbasis

Der generierte Leistungsvergleich muss bevorzugt ein AC-Paar und ersatzweise ein DC-Paar mit vollständiger Modulzuordnung verwenden.

**Abnahme** Mit unvollständiger DC-Zuordnung bleibt die DC-Messreihe im Gesamtvergleich aus und bei vollständiger Zuordnung ohne AC erscheint ein DC-Paar.

**Bezug** §18.1 · UC-0016

<a id="req-ui-0011"></a>
### REQ-UI-0011 · Aktuelle gebundene Messrollen

Neue Zusammenfassungskarten müssen eindeutig konfigurierte Messrollen erhalten und nur diese Rollen bei der Registry-Auflösung berücksichtigen.

**Abnahme** Nach Entfernen der AC-Bindung fehlen AC-Messung und Tagesprojektion auch nach Registry-Umbenennung, ein vorübergehender Ausfall einer bestehenden Bindung ändert die Rollenauswahl nicht.

**Bezug** §18.2 · UC-0016

<a id="req-ui-0012"></a>
### REQ-UI-0012 · Lokales Vergleichsdatum

Die Karte muss das Vergleichsdatum als eigenen lesenden Abruf derselben Anlage und desselben Profilbezugs behandeln.

**Abnahme** Eine Vergleichsabfrage für ein anderes Datum ändert weder die geteilte Datumsentität noch den aktuellen Memo und benutzt bei Einzelansicht die Einzelkurve.

**Bezug** §18.3 · UC-0016

<a id="req-ui-0013"></a>
### REQ-UI-0013 · Modellkorrektur bei Transmission über eins

Ablesezeile und Tabelle müssen bei Transmission über eins die positive Modellkorrektur mit dem wirksamen τ darstellen.

**Abnahme** Bei τ gleich 1,2 zeigt der sichtbare Wert 20 % Modellaufschlag auch im Einzel- und Vergleichsprofil.

**Bezug** §18.3 · UC-0016

<a id="req-ui-0014"></a>
### REQ-UI-0014 · Lokaler Kalender und UTC-Stunden

Die Verlaufskarte muss Datum und Stunden anhand der HA-Zeitzone bestimmen und nur vollständige UTC-Stunden innerhalb des gewählten Ortstags vergleichen.

**Abnahme** In der Herbstumstellung sind beide gleich beschrifteten Ortsstunden über UTC unterscheidbar und eine von Ortsmitternacht geschnittene Stunde erscheint nicht als volle Vergleichsstunde.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0015"></a>
### REQ-UI-0015 · Wochenwerte nur aus gültigen Modulstunden

Die Wochenansicht muss Tagesbalken aus denselben gültigen DC-Energiewerten wie die Tagesansicht bilden und unvollständige Messabdeckung als Teilsumme kennzeichnen.

**Abnahme** Eine Stunde mit Wert oberhalb der jeweiligen Modulgrenze wird vor Summierung entfernt und der aktuelle Teiltag wird nicht auf 24 Stunden extrapoliert.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0023"></a>
### REQ-UI-0023 · Statusdarstellungen in der Übersicht

Die Zusammenfassungskarte muss Messung, Projektion und Bewertungsbeleg nach Typ und Sprache darstellen und fehlende oder überholte Angaben kenntlich machen.

**Abnahme** Im Browser erscheinen die drei Energieanteile und Uhrzeiten, Fehler und Umfang der letzten DC-Bewertung sowie das Alter der AC-Messung, während alte Projektionsdaten entfallen.

**Bezug** §18.2 · UC-0016

<a id="req-ui-0024"></a>
### REQ-UI-0024 · Wochenkurve aus belegtem Archiv

Die Wochenkarte muss archivierte Tagesenergie nur bei belegter Tagesabdeckung anzeigen.

**Abnahme** Ein vollständig nachweisbarer Alttag erscheint, ein unvollständiges Archiv mit positiven Stundenwerten bleibt als Tageswert unbekannt.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0025"></a>
### REQ-UI-0025 · Standardmodul des Profils

Das Profil muss ohne gespeicherte Wahl eine Ebene der häufigsten Ausrichtung auswählen.

**Abnahme** Bei mehreren Ebenen derselben Frontausrichtung wird die erste passende Ebene gewählt. Eine leere Anlage liefert keine Modul-ID.

**Bezug** §17.1 · UC-0005

<a id="req-ui-0026"></a>
### REQ-UI-0026 · Leeres und fehlerhaftes Profil

Das Profil muss ohne brauchbare Stichproben einen unbekannten Prozentwert liefern und von der Verfügbarkeit einer Wetteraktualisierung unabhängig bleiben.

**Abnahme** Ein unbekanntes Modul oder ein ausgefallener Profilaufbau zeigt keine alten Kurven. Ohne Stichproben erscheint kein Null-Prozent-Messwert.

**Bezug** §17.1 · UC-0005

<a id="req-ui-0027"></a>
### REQ-UI-0027 · Farbgrenzen der Verschattung

Die Karte muss die fachlichen Schwellen der Verschattung übernehmen und die zugrunde liegende Evidenz sichtbar machen.

**Abnahme** An den Farbgrenzen entspricht die angezeigte Stufe der Referenz und die Belegstärke ist ablesbar.

**Bezug** §18.3 · UC-0005

<a id="req-ui-0028"></a>
### REQ-UI-0028 · Nulldaten im Verlauf

Die Verlaufskarte muss einen bestätigten Nullwert von einer Messlücke und einem nicht verfügbaren Prognosesensor unterscheiden.

**Abnahme** Bei 0 Wh bleibt die Stunde sichtbar. Eine fehlende Nachbarstunde und alte Attribute eines nicht verfügbaren Sensors liefern keinen Zahlenwert.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0029"></a>
### REQ-UI-0029 · Sprachunabhängige Sensorerkennung

Die Verlaufskarte muss übersetzte Sensor-IDs über die eindeutige Kennung der Integration im Entitätsregister auflösen.

**Abnahme** Bei deutschen Entitätsnamen werden Gesamtleistung und Energie erkannt. Gleichartige Kennungen fremder Plattformen bleiben ausgeschlossen.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0030"></a>
### REQ-UI-0030 · Tagesabdeckung im Produktionsfenster

Die Tageskarte muss abgeschlossene Stunden im belegten Produktionsfenster zählen und darin fehlende oder unvollständige Modulstunden sichtbar machen.

**Abnahme** 8 Module melden alle 7 Produktionsstunden trotz fehlender Nachtstunden. Eine fehlende Innenstunde oder vollständig fehlende Messung bei erwarteter Produktion erzeugt weiterhin einen Hinweis.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0031"></a>
### REQ-UI-0031 · Zeit der aktuellen Prognose

Die aktuelle Linie muss die Berechnungszeit der angezeigten Kurve in Anlagenzeit verwenden.

**Abnahme** Bei unterschiedlichen Berechnungs- und HA-Änderungszeiten wird die Berechnungszeit gezeigt. Bei fehlendem Attribut wird die Quellenangabe ohne Zeit angezeigt.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0032"></a>
### REQ-UI-0032 · DC-Energie und belegte Messdauer im Verlauf

Die Verlaufskarte muss die DC-Energie aus eindeutigen, gültigen, abgeschlossenen Fünfminutenwerten integrieren und gemeldete von vollständig belegten Stunden unterscheiden. Tages- und Wochenansicht müssen Teilwerte und Schätzungen aus älteren Stundenmitteln kennzeichnen.

**Abnahme** Bei acht Modulen mit neun gemeldeten und sieben vollständigen Produktionsstunden zeigt die Karte sieben vollständig belegte Stunden. Ein einzelner Wert von 120 W ergibt 10 Wh. Zwölf echte Nullwerte belegen 0 Wh. Lücken, Duplikate, unplausible oder offene Intervalle liefern keine Energie. Einzelne Stundenmittel ohne Feindaten bleiben als Schätzung mit unbekannter Abdeckung erkennbar. An Zeitumstellungstagen bleiben 23 bzw. 25 Stunden unterscheidbar. Ein Teilwert erlaubt keinen vollständigen Anlagenvergleich.

**Bezug** §18.4 · UC-0016

<a id="req-ui-0033"></a>
### REQ-UI-0033 · Verlauf der Tagesprognose in der Karte

Die Tagesansicht muss bei vergleichbarer Anlage den Verlauf auf Anforderung in Anlagenzeit mit UTC-Versatz, getrennten AC- und DC-Werten, Differenzen und verständlichen Eingabehinweisen zeigen. Die gewählte DC-Kurve muss dabei erhalten bleiben.

**Abnahme** Beim Aufklappen laden die Werte für den gewählten Tag. Die beiden 02:15-Uhr-Ausgaben am Herbstzeitwechsel sind unterscheidbar. Deutsch und Englisch, Tastaturfokus und eine schmale Ansicht bleiben nutzbar. Fehlende Werte und Abruffehler sind unterscheidbar. Nach Mitternacht, Rechte- und Ansichtswechsel kann eine alte Antwort keine fremden Werte einblenden.

**Bezug** §18.4 · UC-0016
