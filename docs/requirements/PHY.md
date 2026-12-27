# PHY · Physik

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-phy-0001"></a>
### REQ-PHY-0001 · Lokale Physikkette

Die Engine muss die lokale Physikkette für jede Modulebene und jeden Viertelstundenslot ausführen.

**Abnahme** Zwei unterschiedlich ausgerichtete Ebenen liefern bei denselben Morgenwetterdaten unterschiedliche berechnete Direktstrahlanteile.

**Bezug** §4 · UC-0004

<a id="req-phy-0002"></a>
### REQ-PHY-0002 · NOAA-Sonnenstand

Der berechnete Sonnenstand muss die PVGIS-verifizierten Referenzwerte mit weniger als 0,3 Grad Abweichung treffen.

**Abnahme** Für die Referenzzeitpunkte am Teststandort liegt die Winkelabweichung unter 0,3 Grad.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0003"></a>
### REQ-PHY-0003 · Negative Nachtelevation

Die Sonnenstandsberechnung muss auch nachts eine definierte negative Elevation liefern.

**Abnahme** Ein Standort mit Sonne unter dem Horizont erhält eine endliche Elevation kleiner als null.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0004"></a>
### REQ-PHY-0004 · Scheinbarer Mittag

Die scheinbare Sonnenzeit muss aus Standortlänge und Sonnenstand bestimmt werden.

**Abnahme** Für denselben UTC-Zeitpunkt ergeben unterschiedliche Darstellungen der Ortsuhr denselben Wert in Stunden relativ zum wahren Mittag.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0005"></a>
### REQ-PHY-0005 · Haurwitz-Klarhimmel

Der Klarhimmelindex muss auf dem Quotienten aus GHI und Haurwitz-Klarhimmel-GHI basieren.

**Abnahme** Bei 30 Grad Elevation und gemessener GHI in Höhe des halben unabhängigen Haurwitz-Referenzwerts beträgt der Index 0,5.

**Bezug** §4.2 · UC-0004

<a id="req-phy-0006"></a>
### REQ-PHY-0006 · Index als Lernsignal

Die physikalische Leistungsprognose muss die gelieferten Strahlungswerte verwenden und den Klarhimmelindex auf Klassifikation, Lern-Gates und Normierung beschränken.

**Abnahme** Bei unveränderten Wetterstrahlungswerten ändert ein veränderter Gate-Klarhimmelindex die RAW-Leistung nicht.

**Bezug** §4.2 · UC-0004

<a id="req-phy-0007"></a>
### REQ-PHY-0007 · Ebenentransposition

Die Transposition muss die Einstrahlung je Ebene nach Hay-Davies bestimmen.

**Abnahme** Für die Referenzvektoren stimmen Direktanteil, Diffusanteile und Reflexion im spezifizierten Toleranzbereich mit pvlib überein.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0008"></a>
### REQ-PHY-0008 · Exzentrizität

Kosmische Normalstrahlung muss bei vorhandenem Jahrestag den jahreszeitlichen Faktor in Ai berücksichtigen.

**Abnahme** Bei gleichem DNI unterscheiden sich die berechneten Anisotropieindizes für einen Tag nahe Jahresanfang und Jahresmitte gemäß dem Cosinusfaktor.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0009"></a>
### REQ-PHY-0009 · Tiefstand

Unter drei Grad Sonnenhöhe muss der zirkumsolare Diffusanteil in den isotropen Rest übergehen.

**Abnahme** Bei 2,9 Grad und positivem DHI ist der zirkumsolare Anteil null und die Aufteilung verliert dadurch keinen DHI-Anteil.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0010"></a>
### REQ-PHY-0010 · Projektionsdeckel

Der Verhältnisfaktor R_b muss auf zehn begrenzt werden.

**Abnahme** Ein rechnerisch über zehn liegender Projektionsfaktor liefert denselben zirkumsolaren Anteil wie ein Faktor zehn.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0011"></a>
### REQ-PHY-0011 · ASHRAE-Winkelkorrektur

Die Engine muss den ASHRAE-IAM auf Beam und zirkumsolaren Diffus vor Bildung der ungegateten Lernreferenz anwenden.

**Abnahme** Bei 60 Grad Einfallswinkel skaliert (1-IAM_B0) die beiden Strahlanteile der Lernreferenz, während der isotrope Diffus unverändert bleibt.

**Bezug** §4.4 · UC-0004

<a id="req-phy-0012"></a>
### REQ-PHY-0012 · Bifazialer Strahlgewinn

Der bifaziale Gain muss nur Beam und Zirkumsolar nach dem IAM und vor der ungegateten Lernreferenz skalieren.

**Abnahme** Bei Gain 1,2 steigt ein reiner Beam-Slot vor dem Horizontgate um 20 Prozent und ein vom isotropen Diffus dominierter Slot ohne Beam oder Zirkumsolar behält seinen Wert.

**Bezug** §4.5 · UC-0004

<a id="req-phy-0013"></a>
### REQ-PHY-0013 · Bodenreflex

Der Bodenreflex muss sich aus Albedo mal GHI mal halber Differenz zwischen eins und Cosinus der Ebenenneigung ergeben.

**Abnahme** Bei senkrechter Ebene, GHI 500 W/m² und Albedo 0,2 beträgt der Reflexterm 50 W/m².

**Bezug** §4.6 · UC-0004

<a id="req-phy-0014"></a>
### REQ-PHY-0014 · Schneealbedo

Bei gemeldeter Schneedecke muss die Engine für den Slot ALBEDO_SNOW verwenden.

**Abnahme** Bei identischer GHI erhöht eine Schneedecke oberhalb des Schwellenwerts den Bodenreflex gegenüber dem unverschneiten Slot.

**Bezug** §4.6 · UC-0004

<a id="req-phy-0015"></a>
### REQ-PHY-0015 · Viertelstundenmittel

Die Integration muss Viertelstundenwetter als Intervallmittel mit Sonnenstand zur Slotmitte verarbeiten.

**Abnahme** Ein bei 10 Uhr beginnender Slot verwendet den Sonnenstand für 10 Uhr 07 Minuten und 30 Sekunden und trägt bei 400 W mittlerer Leistung 100 Wh bei.

**Bezug** §4.7 · UC-0004

<a id="req-phy-0016"></a>
### REQ-PHY-0016 · Übereinstimmung mit der Engine

Das Profil muss die zur veröffentlichten Generation wirksame Transmission einschließlich Gruppenpooling und statischem Fallback wiedergeben.

**Abnahme** Ein Stichpunkt entspricht der tatsächlich wirksamen Engine-Transmission und nach Wechsel in den Fallback zeigt derselbe Punkt nur den statischen Prior.

**Bezug** §17.2 · UC-0005

<a id="req-phy-0017"></a>
### REQ-PHY-0017 · Lokaler Sonnenpfad

Der Profilkern muss Tageslichtpunkte des lokalen Tages berechnen und den wirksamen Verschattungshorizont je Azimut bestimmen.

**Abnahme** In der Polarnacht bleibt die Bahn leer und die Knoten eines regulären Tages liegen mit steigender Zeitfolge in Tageslicht.

**Bezug** §17.3 · UC-0005

<a id="req-phy-0018"></a>
### REQ-PHY-0018 · Stabile Azimutachse

Die Profilberechnung muss einen jahresstabilen Azimutbereich anbieten, der jahreszeitliche Sonnenbahnen einschließt.

**Abnahme** Die ermittelte Achse deckt sowohl die Sonnenbahn zur Tagundnachtgleiche als auch deren Winterspanne ab.

**Bezug** §17.3 · UC-0005

<a id="req-phy-0029"></a>
### REQ-PHY-0029 · Haurwitz-Klarhimmelstrahlung

Die Haurwitz-Referenzstrahlung muss am und unter dem Horizont null sein und bei steigender positiver Elevation bis zum Zenit endlich und streng ansteigen.

**Abnahme** Die Nachtfälle und der Zenitwert gemäß 1098 mal exp(−0,059) sowie die monotonen Zwischenwerte stimmen überein.

**Bezug** §4.2 · UC-0004

<a id="req-phy-0030"></a>
### REQ-PHY-0030 · Definierter Klarheitsindex

Der Klarheitsindex muss bei nicht positiver Haurwitz-Referenz null liefern und bei ungültigen Eingaben endlich und nicht negativ bleiben.

**Abnahme** Positive GHI bei Sonne am Horizont liefert null und numerische Randfälle liefern einen endlichen nicht negativen Index.

**Bezug** §4.2 · UC-0004

<a id="req-phy-0031"></a>
### REQ-PHY-0031 · Albedo-Standard

Ohne konfigurierte Bodenalbedo muss die Engine die Standardalbedo verwenden.

**Abnahme** Die Kurve ohne Site-Albedo gleicht der Kurve mit expliziter Standardalbedo für dasselbe Wetter.

**Bezug** §4.6 · UC-0004

<a id="req-phy-0032"></a>
### REQ-PHY-0032 · Sonnenstand für zeitzonenbewusste Zeitpunkte

Der Sonnenstand muss zeitzonenbewusste Darstellungen desselben absoluten Zeitpunkts identisch auswerten und zeitzonenlose Zeitpunkte ablehnen.

**Abnahme** Naive Datumswerte erzeugen einen ValueError und Berlin, UTC sowie ein fester Offset liefern beim gleichen Zeitpunkt dieselben Winkel.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0033"></a>
### REQ-PHY-0033 · Stetige scheinbare Sonnenwinkel

Der Sonnenstand muss in der Nähe des Horizonts endliche und bei lokaler Mittagsquerung stetige Winkel liefern.

**Abnahme** Eine Folge nahe Sonnenaufgang hat endliche Elevationen und ein kurzes Raster um Sonnenmittag keinen Azimutsprung.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0034"></a>
### REQ-PHY-0034 · Elevationswinkel zum Äquinoktium

Die Sonnenstandsberechnung muss um das Äquinoktium den aus der Standortbreite folgenden Mittagswinkel annähern.

**Abnahme** Die Elevation bei Sonnenmittag stimmt mit 90 Grad minus geographischer Breite auf ein Grad überein.

**Bezug** §4.1 · UC-0004

<a id="req-phy-0035"></a>
### REQ-PHY-0035 · Direkter Projektionsanteil

Hay-Davies muss den direkten Anteil auf die Vorderseite durch den nicht negativen Kosinus des Einfallswinkels projizieren.

**Abnahme** Die Rückseite erhält keinen Direktanteil, der Vorderseitenwert entspricht DNI mal Einfallskosinus und überschreitet DNI nicht.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0036"></a>
### REQ-PHY-0036 · Gültige POA-Komponenten

Die Transposition muss für endliche Wetterwerte nicht negative und endliche POA-Komponenten berechnen.

**Abnahme** Nullstrahlung liefert vier Nullanteile, negative Eingangswetterwerte ergeben keine negativen Komponenten, und Grenzwinkel liefern endliche Werte.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0037"></a>
### REQ-PHY-0037 · Isotroper Diffusanteil

Die isotrope Diffusstrahlung muss nach dem isotropen Sichtfaktor der Modulebene begrenzt bleiben.

**Abnahme** Unter dem Horizont entspricht der isotrope Anteil dem gesamten DHI mal Sichtfaktor und bleibt bei positiver Sonne stets höchstens DHI.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0038"></a>
### REQ-PHY-0038 · Horizontale POA-Energiebilanz

Die POA einer freien horizontalen Ebene muss bei konsistenten Wetterstrahlungswerten ungefähr der globalen Horizontalstrahlung entsprechen.

**Abnahme** Bei einer üblichen Sonnenhöhe bleibt die Abweichung zur GHI innerhalb von zwei Prozent und der Bodenanteil ist null.

**Bezug** §4.3 · UC-0004

<a id="req-phy-0039"></a>
### REQ-PHY-0039 · Nächtliche Stundenrekonstruktion

Die historische Rekonstruktion muss bei Sonne unter dem Horizont Direktstrahlung ausschließen und vorhandenes diffuses Licht berücksichtigen.

**Abnahme** Ohne Einstrahlung ergeben sich nachts 0 Wh für beide Anteile. Bei Dämmerung mit positiver Diffusstrahlung bleibt der Direktanteil null und der diffuse Beitrag einer freien horizontalen Ebene positiv.

**Bezug** §4.2 · UC-0006
