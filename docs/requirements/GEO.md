# GEO · Geometrie und Schatten

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-geo-0001"></a>
### REQ-GEO-0001 · Ebenenbezogener Horizont

Die Engine muss den für die jeweilige Ebene modellierten Horizont auf ihren Beam- und Diffuspfad anwenden.

**Abnahme** Zwei gleiche Ebenen mit freiem beziehungsweise vollständig opakem Sichtsektor liefern unterhalb der Kante unterschiedliche Direktleistung.

**Bezug** §5 · UC-0005

<a id="req-geo-0002"></a>
### REQ-GEO-0002 · Horizontstützpunkt

Eine Horizontzeile muss einen Azimutstützpunkt mit Kante und einer auf den Bereich null bis eins begrenzten Transmittanz definieren.

**Abnahme** Im Editor werden Azimut außerhalb 0 bis 360 Grad, Höhe außerhalb 0 bis 90 Grad und Tau außerhalb 0 bis 1 unter den jeweiligen Feldfehlern abgewiesen.

**Bezug** §5.1 · UC-0005

<a id="req-geo-0003"></a>
### REQ-GEO-0003 · Interpolierte Horizontkante

Der Horizont muss die Kantenhöhe zwischen benachbarten Azimutstützpunkten linear einschließlich des Übergangs über 360 Grad interpolieren.

**Abnahme** Zwischen 350 Grad mit 20 Grad Höhe und 10 Grad mit 40 Grad Höhe ergibt sich bei Nord eine Kante von 30 Grad.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0004"></a>
### REQ-GEO-0004 · Höhenprofil vor Azimutinterpolation

Die zeilenbezogene Transmission muss jeweils bei der konkreten Sonnenhöhe ausgewertet werden, bevor die Werte beider Azimutnachbarn gemischt werden.

**Abnahme** Bei gemischten Profil- und Skalarzeilen entspricht der Wert in der Azimutmitte dem Mittel ihrer einzeln bei derselben Höhe bestimmten Werte.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0005"></a>
### REQ-GEO-0005 · Saisonale Laubrampe

Saisonale Horizontzeilen müssen die kahlen und belaubten Werte über eine kalenderfeste Kosinusrampe überblenden.

**Abnahme** Der Wert bleibt auf den Sommer- und Winterplateaus konstant und am Rampenmittelpunkt liegt er mittig zwischen den beiden Endwerten.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0006"></a>
### REQ-GEO-0006 · Positive Himmelsintegration

Die SVF-Integration muss je Himmelsrichtung ausschließlich positive projizierte Einfallsgewichte verwenden.

**Abnahme** Erhöht man bei unveränderter Geometrie die Transmission im rückwärtigen Sektor, sinkt der SVF nicht.

**Bezug** §5.3 · UC-0005

<a id="req-geo-0007"></a>
### REQ-GEO-0007 · Profilintegration

Die SVF-Integration muss die abschnittsweise lineare Höhenprofiltransmission mit der positiv projizierten Himmelsfläche gewichten.

**Abnahme** Für ein asymmetrisches Profil über Nord stimmt der SVF mit einer unabhängig numerisch integrierten positiven Projektion überein.

**Bezug** §5.3 · UC-0005

<a id="req-geo-0008"></a>
### REQ-GEO-0008 · Diffuser Sektorwert

Ein gesetztes diffuse_tau muss das Beam-Profil der jeweiligen Horizontzeile bei der Diffusberechnung ersetzen.

**Abnahme** Eine bei diffuse_tau unveränderte Änderung des Beam-Profils derselben Zeile ändert ihren Diffusbeitrag nicht.

**Bezug** §5.3 · UC-0005

<a id="req-geo-0009"></a>
### REQ-GEO-0009 · Beam unter der Horizontkante

Die Engine muss Beam und Zirkumsolar unter der interpolierten Kante mit Tau gewichten und oberhalb ungedämpft führen.

**Abnahme** Bei tau 0 bleibt der direkte Anteil knapp unter der Kante null und ist knapp oberhalb positiv.

**Bezug** §5.4 · UC-0005

<a id="req-geo-0010"></a>
### REQ-GEO-0010 · Diffus getrennt vom Beam

Die Diffuswirkung einer Horizontzeile muss auf den ebeneneigenen SVF beschränkt sein.

**Abnahme** Ein höheres diffuse_tau hebt bei opaker Wand den Iso-Diffus an und ändert den weiterhin blockierten Beam nicht.

**Bezug** §5.4 · UC-0005

<a id="req-geo-0011"></a>
### REQ-GEO-0011 · Nordbezogener Azimut

Der Kern muss alle Azimute mit 0° im Norden und zunehmenden Werten im Uhrzeigersinn verarbeiten.

**Abnahme** Eine Interpolation zwischen 350° und 10° verläuft über Nord und der lokale südliche Sonnenmittag liegt bei ungefähr 180°.

**Bezug** §20.1 · UC-0019

<a id="req-geo-0012"></a>
### REQ-GEO-0012 · Neigung gegen die Horizontale

Die Modulneigung muss 0° als horizontal und 90° als senkrecht interpretieren.

**Abnahme** Bei Neigung null entspricht der Einfallswinkel-Kosinus dem Sinus der Sonnenhöhe und 90° modelliert eine senkrechte Fassade.

**Bezug** §20.2 · UC-0019

<a id="req-geo-0013"></a>
### REQ-GEO-0013 · Geometrische Azimutkonsistenz

Der Transpositionskern muss Sonnen- und Ebenenazimut im gemeinsamen Nord-System geometrisch vergleichen.

**Abnahme** Eine Ebene mit 25° Azimut erhält bei einer passenden nordöstlichen Morgensonne Direktlicht und bei gegenüberliegender Sonne keinen Direktstrahlungsanteil.

**Bezug** §20.1 · UC-0019

<a id="req-geo-0021"></a>
### REQ-GEO-0021 · Grenzen der Horizontinterpolation

Die Horizontauswertung muss eine leere Tabelle als offene Nullgrad-Kante und einen einzigen Stützpunkt als konstante Kante behandeln.

**Abnahme** Eine leere Tabelle liefert Kante null und Tau eins, ein Stützpunkt liefert seine Höhe bei verschiedenen Azimuten.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0022"></a>
### REQ-GEO-0022 · Lineare Höheninterpolation des Profils

Das Horizonthöhenprofil muss zwischen Knoten linear interpolieren, außerhalb den nächsten Randwert halten und ohne Sonnenhöhe den obersten Knoten verwenden.

**Abnahme** Werte unter, auf, zwischen und über Knoten sowie ohne Angabe einer Sonnenhöhe ergeben die jeweiligen Knoten- oder interpolierten Werte.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0023"></a>
### REQ-GEO-0023 · Skalartransmission ohne Höhenprofil

Eine Horizontzeile ohne Höhenprofil muss ihren skalaren saisonabhängigen Tau-Wert verwenden, der beim Mischen benachbarter Zeilen auf null bis eins begrenzt wird.

**Abnahme** Die Mitte zwischen 0,2 und 0,8 ergibt 0,5 und unterschiedliche Sonnenhöhen ändern die Skalarauswertung nicht.

**Bezug** §5.2 · UC-0005

<a id="req-geo-0024"></a>
### REQ-GEO-0024 · SVF bei offenen und teiltransparenten Horizonten

Der SVF muss bei vollständiger Durchsicht eins ergeben, bei Abschattung mit der sichtbaren Himmelsfläche sinken und positiv begrenzt bleiben.

**Abnahme** Ein halbtransparenter Horizont ergibt einen Wert zwischen dem opaken und dem offenen Horizont, und ein vollständig opaker Dom liefert einen kleinen positiven Wert.

**Bezug** §5.3 · UC-0005

<a id="req-geo-0025"></a>
### REQ-GEO-0025 · Laubwirkung auf diffuses Licht

Der SVF muss bei saisonalem Horizont die jahreszeitliche Transmission anwenden und ohne Datum die statische Zeilentransmission nutzen.

**Abnahme** Ein kahler Horizont ergibt bei höherer Transmission einen höheren SVF und fehlendes Datum ergibt denselben SVF wie die statische Zeile.

**Bezug** §5.3 · UC-0005

<a id="req-geo-0026"></a>
### REQ-GEO-0026 · Grenze des Schattenhorizonts

Die abgeleitete Schattengrenze darf bei einer höheren geforderten Transmission nicht sinken.

**Abnahme** Eine höhere Schwelle liefert am selben Azimut eine mindestens gleich hohe Grenze.

**Bezug** §17.3 · UC-0005
