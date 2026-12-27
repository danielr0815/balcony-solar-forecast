# CFG · Konfiguration

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-cfg-0001"></a>
### REQ-CFG-0001 · Bifazialer Ladebereich

Der Loader muss den bifazialen Gain auf 1,0 bis 1,3 klemmen und bei fehlendem Feld 1,0 verwenden.

**Abnahme** Ein gespeicherter Altwert 1,6 lädt als 1,3 und eine Konfiguration ohne Gain liefert dieselbe Kurve wie mit explizit 1,0.

**Bezug** §4.5 · UC-0004

<a id="req-cfg-0002"></a>
### REQ-CFG-0002 · Saisonpflichtfelder

Eine saisonale Horizontzeile muss Tau für belaubten und kahlen Zustand angeben.

**Abnahme** Eine Zeile mit seasonal und nur einem der beiden Werte ergibt seasonal_missing_tau.

**Bezug** §5.1 · UC-0005

<a id="req-cfg-0003"></a>
### REQ-CFG-0003 · Profilknoten

Das Höhenprofil muss aus höchstens zwölf streng ansteigenden Höhenstützpunkten an oder unter der Kante bestehen.

**Abnahme** Gleiche aufeinanderfolgende Höhen werden als bad_tau_points und ein Punkt über der Kante als tau_points_above_edge zurückgewiesen.

**Bezug** §5.1 · UC-0005

<a id="req-cfg-0004"></a>
### REQ-CFG-0004 · Kahles Höhenprofil

Ein kahles Höhenprofil muss mit dem belaubten Profil und dessen identischem Höhenraster in einer saisonalen Zeile stehen.

**Abnahme** Eine Änderung nur eines Höhenwerts der kahlen Paare liefert seasonal_points_mismatch.

**Bezug** §5.1 · UC-0005

<a id="req-cfg-0005"></a>
### REQ-CFG-0005 · Effektive Diffusradianz

Die optionale effektive Diffusradianz muss zwischen null und HZ_DIFFUSE_TAU_MAX liegen.

**Abnahme** Der obere Grenzwert 0,8 ist gültig und 0,81 löst bad_diffuse_tau aus.

**Bezug** §5.1 · UC-0005

<a id="req-cfg-0006"></a>
### REQ-CFG-0006 · Stabile Horizontserialisierung

Ungesetzte optionale Horizontfelder müssen beim Serialisieren ausgelassen werden.

**Abnahme** Ein Roundtrip einer Altzeile ohne tau_points oder diffuse_tau reproduziert das ursprüngliche Dict ohne diese Schlüssel.

**Bezug** §5.1 · UC-0005

<a id="req-cfg-0007"></a>
### REQ-CFG-0007 · Modulspezifischer Ross-Wert

Der Ross-Koeffizient muss pro Ebene im endlichen Bereich 0,005 bis 0,12 konfigurierbar sein.

**Abnahme** Ein höherer gültiger Koeffizient senkt bei gleichem POA die DC-Leistung und ein Wert über 0,12 erzeugt bad_ross_coeff.

**Bezug** §6.1 · UC-0004

<a id="req-cfg-0008"></a>
### REQ-CFG-0008 · Öffentliches Site-Schema

Der öffentliche Standorteditor muss ein strukturiertes Site-Objekt mit Ebenen und Wechselrichtergruppen prüfen.

**Abnahme** Ein im Editor unbekannter Ebenenschlüssel wird verworfen und die Anzeige nennt seinen verschachtelten Feldpfad.

**Bezug** §7 · UC-0001

<a id="req-cfg-0009"></a>
### REQ-CFG-0009 · Einheitlicher Konfigurationsentwurf

Prüfung und Übernahme müssen denselben Standortentwurf verwenden.

**Abnahme** Nach einem korrigierbaren Fehler sind zuvor eingegebene und absichtlich geleerte optionale Werte weiterhin im Formular vorhanden.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0010"></a>
### REQ-CFG-0010 · Typprüfung vor Konvertierung

Der Editor muss Rohwerte vor der Konvertierung mit ihrem verschachtelten Pfad prüfen.

**Abnahme** Ein Wahrheitswert im Zahlenfeld des ersten Moduls wird unter Pfad planes[0].wp beanstandet.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0011"></a>
### REQ-CFG-0011 · Eindeutiger Anlagenname

Ein Anlagenname muss nach Entfernen äußerer Leerzeichen und casefold eindeutig sein.

**Abnahme** Eine Eingabe mit unterschiedlicher Großschreibung und zusätzlichen Randabständen wird bereits im geführten Einstieg als Konflikt erkannt.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0012"></a>
### REQ-CFG-0012 · Koordinaten im Site-Objekt

Der Config-Flow muss Entry-Koordinaten in das Site-Objekt spiegeln.

**Abnahme** Nach Eingabe neuer Entry-Koordinaten besitzen Entry und Site dieselben Werte.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0013"></a>
### REQ-CFG-0013 · Neuvorgaben

Neue Installationen müssen eine offene ungemessene 400-Wp-Ebene bei 180 Grad Azimut und 30 Grad Neigung mit einer 800-W-Gruppe und HA-Koordinaten anbieten.

**Abnahme** Die erweiterte Ersteinrichtung erhält diese Vorbelegung und ein bestehender Entry behält seine eigenen Werte.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0014"></a>
### REQ-CFG-0014 · Strukturelle Speicherung

Der Rekonfigurationsdialog muss zusammengeführte strukturelle Daten in entry.data schreiben und veraltete strukturelle Kopien im selben Update aus den Optionen entfernen.

**Abnahme** Nach Rekonfiguration bleiben alter Name und ein unbekannter Entry-Schlüssel erhalten, während ein durch options bisher verschattetes Site-Objekt allein in data steht.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0015"></a>
### REQ-CFG-0015 · Laufzeitoptionen

Die Entry-Optionen müssen auf die vorgesehenen Laufzeitschalter beschränkt bleiben.

**Abnahme** Ein über den Options-Dialog gespeicherter Lernschalter landet in options und Menüfelder für Standort oder Modulgeometrie fehlen.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0016"></a>
### REQ-CFG-0016 · Site-Ebenenzahl

Das Site-Schema muss eine bis acht Modulebenen zulassen.

**Abnahme** Ein Site-Objekt mit acht Ebenen wird angenommen und Objekte mit null beziehungsweise neun Ebenen erhalten no_planes beziehungsweise too_many_planes.

**Bezug** §7.2 · UC-0001

<a id="req-cfg-0017"></a>
### REQ-CFG-0017 · AC-Messquelle

Die Site darf einen optionalen Gesamt-AC-Sensor mit einmaliger Vorzeichenumkehr an der Lesegrenze konfigurieren.

**Abnahme** Ein mit Umkehr konfigurierter Sensorwert minus 400 W wird als plus 400 W gelesen und eine leere Sensor-ID bleibt unkonfiguriert.

**Bezug** §7.2 · UC-0001

<a id="req-cfg-0018"></a>
### REQ-CFG-0018 · Leistungsquellen-Metadaten

Der Config-Flow muss explizite Sensor-Metadaten für Leistung in W oder kW mit Geräteklasse power und Zustandsklasse measurement prüfen.

**Abnahme** Eine explizit mit Wh ausgezeichnete Quelle wird abgelehnt und eine Quelle ohne Angabe bleibt hinsichtlich der Metadaten unbekannt.

**Bezug** §7.2 · UC-0001

<a id="req-cfg-0019"></a>
### REQ-CFG-0019 · Optionale Bodenalbedo

Die optionale Site-Albedo muss beim Laden auf ihren konfigurierten Wertebereich geklemmt werden.

**Abnahme** Ein gespeicherter Wert oberhalb SITE_ALBEDO_MAX lädt als SITE_ALBEDO_MAX und ein fehlender Wert verwendet ALBEDO_DEFAULT.

**Bezug** §7.2 · UC-0001

<a id="req-cfg-0020"></a>
### REQ-CFG-0020 · Optionale Beam-Skalierung

Der optionale bifaziale Site-Faktor muss beim Laden auf den Bereich 1,0 bis 1,3 geklemmt werden.

**Abnahme** Ein alter gespeicherter Wert 1,6 lädt als 1,3 und ohne Feld wird Beam mit eins skaliert.

**Bezug** §7.2 · UC-0001

<a id="req-cfg-0021"></a>
### REQ-CFG-0021 · Stabile Modulidentität

Die Modul-ID name muss als dauerhaft eindeutiger Schlüssel für Lernkanäle, Gruppen, Archive und Modulparameter dienen.

**Abnahme** Die Änderung von name erscheint in der Vorschau als Entfernen der alten und Hinzufügen einer neuen Identität.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0022"></a>
### REQ-CFG-0022 · Anzeigename

Der effektive Modulname muss eindeutig sein und aus 1 bis 100 Zeichen ohne Unicode-Steuerzeichen der Kategorie Cc bestehen.

**Abnahme** Ein Anzeigename, der mit dem Namensrückfall eines anderen Moduls kollidiert, führt zu duplicate_display_name.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0023"></a>
### REQ-CFG-0023 · Eindeutige DC-Messbindung

Eine normalisierte DC-Sensor-ID darf innerhalb einer Anlage nur einer Ebene und keinem Gesamt-AC-Zähler zugeordnet sein.

**Abnahme** Zwei Einträge derselben ID mit unterschiedlichen Randabständen oder Großschreibung lösen einen Bindungskonflikt aus.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0024"></a>
### REQ-CFG-0024 · Modulgeometrie

Der Editor muss Azimut von null bis 360 Grad und Neigung von null bis 90 Grad zulassen.

**Abnahme** Ein negativer Azimut erzeugt bad_azimuth und eine Neigung von 91 Grad erzeugt bad_tilt.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0025"></a>
### REQ-CFG-0025 · Modulnennleistung

Die STC-Nennleistung muss endlich und größer als null sein.

**Abnahme** Ein Modul mit null Watt wird mit bad_wp abgelehnt.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0026"></a>
### REQ-CFG-0026 · Modulwirkungsgrad

Der DC-Wirkungsgrad muss zwischen null und eins liegen.

**Abnahme** Ein Wert 1,01 führt im Editor zu bad_efficiency.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0027"></a>
### REQ-CFG-0027 · Verschattungspool-Feld

Der Editor muss die Anzahl unterschiedlicher Verschattungspools einer Anlage begrenzen.

**Abnahme** Sind mehr als SITE_MAX_SHADE_GROUPS konfiguriert, liefert die Mengenprüfung too_many_shade_groups.

**Bezug** §7.3 · UC-0001

<a id="req-cfg-0028"></a>
### REQ-CFG-0028 · Horizontzeilenlimit

Die Site-Prüfung muss die Zahl der Horizontzeilen je Modul auf 64 begrenzen.

**Abnahme** Eine Ebene mit 64 geometrisch gültigen Zeilen ist zulässig und eine mit 65 ergibt too_many_horizon_points.

**Bezug** §7.4 · UC-0001

<a id="req-cfg-0029"></a>
### REQ-CFG-0029 · Sortierte Horizontstützstellen

Die Horizontstützstellen müssen beim Laden stabil nach Azimut sortiert werden.

**Abnahme** Der Loader nimmt eine in falscher Reihenfolge eingereichte gültige Liste an und liefert die Azimute aufsteigend.

**Bezug** §7.4 · UC-0001

<a id="req-cfg-0030"></a>
### REQ-CFG-0030 · Gültige Horizontprofile

Die Site-Prüfung muss Tau-Höhenprofile auf endliche, streng steigende Höhen an oder unter der Horizontkante prüfen.

**Abnahme** Ein Profil mit dreizehn Paaren oder einem Knoten oberhalb der Kante wird abgewiesen.

**Bezug** §7.4 · UC-0001

<a id="req-cfg-0031"></a>
### REQ-CFG-0031 · Kahles Profilraster

Die Site-Prüfung muss für ein optionales kahles Profil dasselbe Höhenraster wie für das belaubte Profil verlangen.

**Abnahme** Zwei saisonale Profile mit je zwei Paaren und einer unterschiedlichen Höhe liefern seasonal_points_mismatch.

**Bezug** §7.4 · UC-0001

<a id="req-cfg-0032"></a>
### REQ-CFG-0032 · Begrenzte Diffusradianz

Die Site-Prüfung muss diffuse_tau auf null bis HZ_DIFFUSE_TAU_MAX begrenzen.

**Abnahme** Ein Wert unter null wird mit bad_diffuse_tau abgewiesen und ein gültiger Wert bleibt beim Roundtrip erhalten.

**Bezug** §7.4 · UC-0001

<a id="req-cfg-0033"></a>
### REQ-CFG-0033 · Gültige Gruppenmitglieder

Eine Wechselrichtergruppe muss mindestens ein konfiguriertes Modul enthalten, das in keiner anderen Gruppe vorkommt.

**Abnahme** Fehlende, unbekannte und mehrfach gruppierte Mitglieder führen jeweils zum zugehörigen Gruppenfehler.

**Bezug** §7.5 · UC-0001

<a id="req-cfg-0034"></a>
### REQ-CFG-0034 · Eindeutiger Gruppenname

Jede Wechselrichtergruppe muss einen eindeutigen Namen besitzen.

**Abnahme** Zwei Gruppen mit gleichem Namen werden als group_dup_name abgelehnt.

**Bezug** §7.5 · UC-0001

<a id="req-cfg-0035"></a>
### REQ-CFG-0035 · Gruppenleistungsgrenze

Die konfigurierte AC-Grenze muss größer als null und höchstens AC_LIMIT_MAX_W sein.

**Abnahme** Null Watt und ein Wert oberhalb AC_LIMIT_MAX_W erzeugen bad_ac_limit.

**Bezug** §7.5 · UC-0001

<a id="req-cfg-0036"></a>
### REQ-CFG-0036 · Gruppenwirkungsgrad speichern

Der Loader muss den optionalen Gruppenwirkungsgrad auf seinen zulässigen Bereich klemmen und bei fehlender Angabe den Default verwenden.

**Abnahme** Ein gültiger expliziter Wirkungsgrad übersteht den Roundtrip und ein Wert oberhalb des Maximums lädt am Maximum.

**Bezug** §7.5 · UC-0001

<a id="req-cfg-0037"></a>
### REQ-CFG-0037 · Optionale Schlüssel auslassen

Die Serialisierung muss ungesetzte optionale Schlüssel auslassen.

**Abnahme** Eine Alt-Config ohne neuere optionale Schlüssel übersteht Laden und Speichern byte-identisch.

**Bezug** §7.6 · UC-0018

<a id="req-cfg-0038"></a>
### REQ-CFG-0038 · Relevante Fingerprintfelder

Der Modellfingerprint muss gesetzte Änderungen an RAW, Slow-only oder der physischen Clip-Grenze erfassen.

**Abnahme** Ein gesetzter neuer Horizontknoten ändert den Hash und eine Änderung des Gruppennamens bei gleicher Mitgliedschaft lässt ihn unverändert.

**Bezug** §7.6 · UC-0018

<a id="req-cfg-0039"></a>
### REQ-CFG-0039 · Modellfingerprint

Der Coordinator muss Standort, Modulphysik, Horizont, Pooling, Gruppenclipping und Klassifikatorversion im Modellfingerprint berücksichtigen.

**Abnahme** Eine relevante Standortverschiebung über die Rundungsgrenze ändert den Hash, ein bloßer Gruppenlabelwechsel dagegen nicht.

**Bezug** §7.7 · UC-0002

<a id="req-cfg-0040"></a>
### REQ-CFG-0040 · Veraltete Vorschau

Der Rekonfigurationsdialog muss eine Vorschau bei zwischenzeitlich geändertem Entry verwerfen.

**Abnahme** Ändert ein zweiter Vorgang den Entry, führt die erste Bestätigung zurück zur Bearbeitung und überschreibt die neue Änderung nicht.

**Bezug** §7.7 · UC-0002

<a id="req-cfg-0041"></a>
### REQ-CFG-0041 · Auslieferungsbeispiel

DEFAULT_SITE muss als Strukturbeispiel acht Modulebenen und vier Gruppen zu je 800 VA am generischen Standort enthalten.

**Abnahme** Die exportierte Beispielkonfiguration enthält acht Ebenen und vier AC-Grenzen zu 800 W an 51,1 Grad Nord und 10,4 Grad Ost.

**Bezug** §7.8 · UC-0001

<a id="req-cfg-0042"></a>
### REQ-CFG-0042 · Beispielhorizont

Das Auslieferungsbeispiel muss die spezifizierten Fernfeld-, Baum- und Wandzeilen enthalten.

**Abnahme** Die Fernfeldzeilen decken 60 bis 100 Grad mit 13 Grad Höhe und 100 bis 150 Grad mit 16 Grad Höhe bei Tau null ab und die Südmodule enthalten saisonale und Wandzeilen.

**Bezug** §7.8 · UC-0001

<a id="req-cfg-0043"></a>
### REQ-CFG-0043 · Reale Neuanlage

Der Config-Flow muss für neue Anlagen die offene ungemessene Standardebene am HA-Standort anbieten.

**Abnahme** Die Vorbelegung eines neuen Entries enthält genau eine ungemessene 400-Wp-Ebene und keine Module des Auslieferungsbeispiels.

**Bezug** §7.8 · UC-0001

<a id="req-cfg-0044"></a>
### REQ-CFG-0044 · Gruppenalias

Ein Gruppenname darf nur dann mit einem Modulnamen identisch sein, wenn dieses Modul der Gruppe angehört.

**Abnahme** Die Validierung verwirft den Alias eines Nichtmitglieds und akzeptiert den eines Mitglieds, das beim Pooling einmal zählt.

**Bezug** §9.2 · UC-0010

<a id="req-cfg-0045"></a>
### REQ-CFG-0045 · Einheitliche Winkel für die Inbetriebnahme

Die Anlagengeometrie muss Azimut ab Nord im Uhrzeigersinn und Neigung ab der Horizontalen ausdrücken.

**Abnahme** Ein senkrechtes Südmodul ist mit Azimut 180° und Neigung 90° eindeutig konfiguriert.

**Bezug** §20 · UC-0019

<a id="req-cfg-0056"></a>
### REQ-CFG-0056 · Entfernte Optionsschlüssel

Das Speichern aktueller Optionen muss den veralteten Schlüssel comparison_sensors entfernen.

**Abnahme** Ein Altwert für comparison_sensors wird im Options-Editor nicht fortgeschrieben.

**Bezug** §7.1 · UC-0001

<a id="req-cfg-0057"></a>
### REQ-CFG-0057 · Optionale Wechselrichtergruppen

Die Site-Validierung muss eine Anlage ohne Wechselrichtergruppen akzeptieren.

**Abnahme** Eine gültige Site mit leerer Gruppenliste lässt sich speichern.

**Bezug** §7.5 · UC-0001
