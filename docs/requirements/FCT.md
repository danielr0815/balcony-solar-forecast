# FCT · Prognose

[Register](README.md) · [Anwendungsfälle](USE-CASES.md) · [Gesamtfassung](../SPEC.md)

<a id="req-fct-0001"></a>
### REQ-FCT-0001 · Solarer Tagesabschnitt

Der gelernte Tagesabschnitt muss nach dem Abstand zum wahren Mittag bestimmt werden.

**Abnahme** Gleich große vor- und nachmittägliche Abstände unter MIDDAY_SOLAR_HALFWIDTH_H ergeben midday und Abstände außerhalb die ihrem Vorzeichen entsprechende Außenklasse.

**Bezug** §8 · UC-0010

<a id="req-fct-0002"></a>
### REQ-FCT-0002 · Stetige Überblendung

Die Bias-Anwendung muss benachbarte solare Abschnittsfaktoren linear über ihre gemeinsame Grenze überblenden.

**Abnahme** Bei unterschiedlichen Faktoren ergibt der Grenzzeitpunkt das arithmetische Mittel und zwei beiderseits angrenzende Zeitpunkte ergeben keinen Sprung.

**Bezug** §8 · UC-0010

<a id="req-fct-0003"></a>
### REQ-FCT-0003 · Abklingende Anwendung

Die Intraday-Korrektur muss über den Prognosehorizont zur Neutralität abklingen.

**Abnahme** Ein anfangs über eins liegender Faktor nähert sich mit größerem Vorhersageabstand eins und ist am Ende des Intraday-Horizonts neutral.

**Bezug** §9.4 · UC-0009

<a id="req-fct-0004"></a>
### REQ-FCT-0004 · Vollständige AC-Kalendertage

Die AC-Tagesenergie muss alle Viertelstunden zwischen den beiden Ortsmitternachten umfassen und bei einer Lücke unbekannt bleiben.

**Abnahme** An einem Zeitumstellungstag entsprechen die Viertelstunden dem tatsächlichen Ortstag und eine entfernte Viertelstunde macht die Tagessumme unbekannt.

**Bezug** §14.1 · UC-0006

<a id="req-fct-0005"></a>
### REQ-FCT-0005 · Skalarfreie Heute-Headline

Die Heute-Headline muss die Korrekturen von Shademap und Day-ahead-Bias mit separaten Gruppendeckeln ohne Intraday-Skalar aggregieren.

**Abnahme** Eine Änderung des Intraday-Faktors allein ändert bei gleicher Geometrie die Momentanleistung und lässt die Heute-Headline auf beiden Basen unverändert.

**Bezug** §14.1 · UC-0006

<a id="req-fct-0006"></a>
### REQ-FCT-0006 · Zeitanteilige Tagesprojektion

Bei anhaltender Erzeugung im Dunkeln gemäß §15.2 muss die Projektion mit dem Status `unexpected_dark_ac` aussetzen. Die optionale Tagesprojektion muss sonst vollständige vorzeichenrichtige AC-Messung, überbrückte Recorder-Lücke und den geschätzten Rest des lokalen Tags lückenfrei verbinden.

**Abnahme** Eine Berechnung mit bekannten Fünfminutenwerten und Ausgabe in einer Viertelstunde weist bekannte Teilwerte ohne Doppelzählung aus und ein Messrückstand über 15 Minuten macht sie unbekannt.

**Bezug** §14.1 · UC-0006
