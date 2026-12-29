# Balcony Solar Forecast

Selbstlernende Mehrebenen-PV-Prognose für Home Assistant — gebaut für
Balkonkraftwerke mit mehreren Modulausrichtungen, starker
Standortverschattung (Gelände, Bäume, Gebäude) und Mikrowechselrichtern
mit Port-genauen Messwerten.

Versionshistorie in [CHANGELOG.md](CHANGELOG.md), vollständige
Spezifikation in [docs/SPEC.md](docs/SPEC.md).

**English:** [Quickstart](docs/QUICKSTART.en.md) · [Contributing](CONTRIBUTING.md)

## Installation

### HACS (empfohlen)

1. In Home Assistant **HACS → Integrationen** öffnen.
2. Über das Drei-Punkte-Menü **Benutzerdefinierte Repositories** wählen.
3. URL `https://github.com/danielr0815/balcony-solar-forecast` eintragen,
   Kategorie **Integration**, dann **Hinzufügen**.
4. Das neue Repository in der Liste öffnen und **installieren**.
5. Home Assistant **neu starten**.
6. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach
   *Balcony Solar Forecast* suchen und einrichten.

### Manuell (Fallback)

Den Ordner `custom_components/balcony_solar_forecast` aus diesem Repository in
das `custom_components/`-Verzeichnis der Home-Assistant-Konfiguration kopieren,
Home Assistant neu starten und die Integration wie oben hinzufügen.

## Schnellstart mit einem Modul

1. Wähle die geführte Einrichtung und kontrolliere den Standort. Trage zum
   Beispiel für ein senkrechtes Südmodul 400 Wp, 180° Azimut und 90° Neigung
   ein. Verwende die tatsächlichen Werte von Modul und Wechselrichter.
2. Ohne Messung erhältst du nach dem ersten Wetterabruf eine Prognose.
   Für den Vergleich wählst du je Modul eine eigene DC-Leistung in W oder kW.
   Erste Stundenwerte erscheinen erst nach einer abgeschlossenen Recorder-Stunde.
3. Bei einem AC-Leistungssensor mit **−350 W für 350 W Erzeugung** aktiviere
   die Vorzeichenumkehr im Assistenten (`ac_actual_invert`). Bei **+350 W** bleibt es aus.
   Ein Energiezähler in kWh ist eine eigene Quelle.
4. Prüfe Module und Wechselrichter in der Übersicht. Korrigiere einzelne
   Angaben direkt dort. Für den Nachtvergleich brauchst du die erste
   archivierte Ausgabe. Die Prognosebänder lernen über mehrere geeignete Tage.

Das [Dashboard](docs/DASHBOARD.md) führt von **Heute** über **Verlauf** und
**Module** zur **Diagnose**. Wähle ein leeres Ziel für die Installation.

## Konfiguration

Für einfache Anlagen reicht der Assistent. Der erweiterte Editor in der
Oberfläche bietet Zugriff auf die gesamte Konfiguration.

- **Name** der Instanz,
- **Koordinaten** (Breite/Länge des Standorts),
- **Intervalle** für Datenabruf und Neuberechnung,
- das **Site-Objekt**: die Modul-**Ebenen** (Azimut, Neigung, Wp), die
  **Horizont**-Profile je Ebene und die **Wechselrichter-Gruppen** mit ihren
  Mess-Entitäten. Neue Anlagen starten mit einem offenen 400-Wp-Panel ohne
  fremde Messsensoren am HA-Standort. Die Referenz-Site bleibt ein ausdrücklich
  gewähltes Struktur-/Testbeispiel.
- optional ein **Gesamt-AC-Zähler** (hinter allen Wechselrichtern) plus ein
  Vorzeichen-Invert-Flag: das Kalibrierungsziel für den gelernten
  Wechselrichter-Wirkungsgrad η und der gleichwertige AC-gegen-AC-Vergleich im
  Dashboard.

Optional lässt sich je Ebene beim Anlegen eine **`shade_group`** setzen — Module
mit gleicher Verschattung (Gebäudekante, Baumreihe) bilden dann einen
**Verschattungs-Pool**. Jede Ebene lernt weiterhin einzeln (Speicherung je
Modul-Kanal); gepoolt wird nur **beim Lesen** (n-gewichtet), sodass Gruppieren
und Auflösen jederzeit **verlustfrei reversibel** sind. Die Schattenprofil-Karte
zeigt Gruppen- und Einzelsicht zum direkten Vergleich. Der Service
**`suggest_shade_groups`** vergleicht die einzeln gelernten Kanäle bin-weise und
schlägt datengetrieben Gruppen vor, statt sie am Diagramm abzuschätzen. Ebenfalls
optional je Ebene: **`ross_coeff`**, der montageabhängige Ross-Zelltemperatur-
Koeffizient (freistehend/gut hinterlüftet kühler, fassadenparallel wärmer), sonst
der globale Default.

Nachträglich lassen sich über **Konfigurieren** (Optionen) anpassen:

- die **Lernschalter** (schneller Bias-Lerner, langsamer Shademap-Lerner,
  Day-ahead-Bias),
- **Nächtliche Lernschritte begrenzen** (Testbetrieb, standardmäßig aus).
  Bei bereits aktiven Wetterzellen ändert sich der Faktor dann je Lerntag
  um höchstens 0,15. Das dämpft einzelne Ausreißer und kann die Anpassung
  an eine anhaltende Änderung verlangsamen. Die bisherigen Lernwerte bleiben erhalten,
- die **Quantilbänder** (P10/P50/P90) an- oder abschalten,
- die **Ensemble-Wetter-Unsicherheitsbänder** (Opt-in, Standard AUS) — weiten die
  P10/P90-Bänder per Envelope-Max mit der heutigen Open-Meteo-Ensemble-Streuung,
  ohne P50, Headline oder Scoreboard je zu berühren,
- die **Vergleichssensoren** für das Skill-Scoreboard.

**Strukturelle** Änderungen am Site-Objekt (Ebenen, Horizonte, WR-Gruppen,
`shade_group`/`ross_coeff`) laufen dagegen über **Neu konfigurieren** im
Drei-Punkte-Menü der Integration.

Das Observability-Dashboard lässt sich mit einem Aufruf einrichten: ein leeres
Dashboard über **Einstellungen → Dashboards** anlegen (URL `balcony-solar`) und
danach die Aktion `balcony_solar_forecast.install_dashboard` ausführen — siehe
[docs/DASHBOARD.md](docs/DASHBOARD.md).

Ergänzende Anleitungen:

- **[docs/DASHBOARD.md](docs/DASHBOARD.md)** — fertiges Observability-Dashboard
  aus Bordmitteln, inklusive Verschattungsprofil-Diagramm.
- **[docs/BACKFILL.md](docs/BACKFILL.md)** — Bootstrap von Day-ahead-Bias,
  Shademap und Quantilen aus historischen Daten. Standardweg ist die Aktion
  `run_bootstrap` direkt in Home Assistant; zusätzlich gibt es eine Offline-CLI.

## Kernidee

- **Rohstrahlung statt Fertigprognose:** GHI/DNI/DHI von Open-Meteo
  (frei, 1 API-Call), lokale Hay-Davies-Transposition je Modulebene —
  statt isotroper Server-GTI, die auf steilen Ebenen 6–12 % daneben liegt.
- **Horizont richtig:** je Ebene ein Profil (Azimut, Elevation,
  Transmittanz) — Fernfeld aus PVGIS, Nahfeld vom Betreiber; Direktstrahl
  UND Diffusanteil (Sky-View-Faktor) werden korrigiert — der Himmel unter
  der Horizontlinie ist auch fürs Diffus halbtransparent (saisonal), eine
  Baumreihe verdunkelt es also nicht wie eine Wand. Optional je Zeile:
  **`tau_points`**, die Transmittanz als Profil über der Sonnen-Elevation
  (Kronen sind elevationsabhängig), und **`diffuse_tau`**, die effektive
  Diffus-Radianz eines blockierten Sektors (helle Putzwand) — hebt nur den
  Diffus-Floor, nie den Direktstrahl.
- **Bifazial-Zugewinn in der Rohphysik:** der optionale Faktor
  **`bifacial_beam_gain`** (1,0–1,3) hebt einen ehrlich unterschätzten
  Direktstrahl (bifaziale Rückseite, steile Geometrie) in der Modellkurve,
  statt ihn den gedeckelten Lernern als >1-Korrektur zu überlassen.
- **Selbstlernend:** mehrere Zeitskalen — ein geometrisches
  Transmissionsfeld je Messkanal × Sonnenstand (lernt Hang, Bäume,
  Gebäudekante), ein nächtlich trainierter Day-ahead-Bias je Wetterzelle
  und ein Intraday-Korrektor (rettet Nebelmorgen). Alles geclamped,
  driftüberwacht, abschaltbar.
- **Warmer Start aus der eigenen Historie:** die Aktion **`run_bootstrap`**
  (Entwicklerwerkzeuge, `dry_run` standardmäßig an) rekonstruiert Bias,
  Shademap und Quantilbänder aus den vorhandenen Recorder-Daten und
  Open-Meteo-Previous-Runs — in-process, ohne Token, immer mit der
  Live-Config; der Offline-Weg `scripts/backfill.py` bleibt für Dev- und
  CI-Läufe ([docs/BACKFILL.md](docs/BACKFILL.md)).
- **Lernen ist sichtbar:** fehlt ein konfigurierter Messkanal in dieser
  Instanz oder verwirft das nächtliche Training mehrere Tage in Folge,
  meldet die Integration einen persistenten **Repair-Issue** mit Ursache
  und Handgriff (Ebene, Entity-ID) — statt still `cold_start` zu zeigen.
- **AC-Standard (v0.17):** die Haupt-Sensoren (`energy_production_*`,
  `power_production_now`, Bänder) melden die **AC**-Leistung hinter den
  Wechselrichtern — der betreiberseitige Standard. Das DC-Modell rechnet und
  lernt weiterhin intern (Grundwahrheit für Lerner und Scoreboard) und bleibt
  auf den `*_dc`-Diagnose-Sensoren sichtbar. Ist ein **Gesamt-AC-Zähler**
  konfiguriert, kalibriert die Integration den DC→AC-Wirkungsgrad η daran
  (nie load-bearing) und das Dashboard vergleicht AC gegen AC.
  **Kurven-Attribute:** `watts` / `wh_period` / `wh_period_p10` /
  `wh_period_p90` sind die 15-min-**DC**-Modellkurve; die servierte
  15-min-**AC**-Kurve liegt als `wh_period_ac` / `wh_period_ac_p10` /
  `wh_period_ac_p90` bei (für `_tomorrow`/`_d2` gilt Σ == Sensor-State).
  Ein Diagnose-Sensor `curve_audit` zeichnet kompakt auf, wie stabil die
  publizierten Tageswerte sind (Revisionen > 0,5 kWh, Tages-Kurvensummen,
  angewandtes η).
- **Verschattung sichtbar:** für ein wählbares Modul und Datum zeigt ein
  Diagramm die Sonnenbahn (Elevation über Azimut) mit der aktuell gelernten
  Verschattung (Transmission τ, eingefärbt) und den Horizontlinien — die
  **Karte bringt die Integration selbst mit** (im Kartenwähler als „Balcony
  Shade Profile", keine HACS-/Zusatzinstallation, die Lovelace-Ressource wird
  automatisch registriert); alternativ weiterhin als ApexCharts-Karte
  (siehe [docs/DASHBOARD.md](docs/DASHBOARD.md)). Ebenso mitgeliefert ist eine
  **zweite** abhängigkeitsfreie Karte „Balcony Power History" — gestapelte
  stündliche Produktionsbalken je Modul mit gestrichelter Prognoselinie.
- **Keine schweren Abhängigkeiten:** stdlib-only zur Laufzeit
  (kein numpy/pandas/pvlib), HA-freier Kern mit Golden-Tests.
- **Standard-Schnittstellen:** kWh-Sensoren (kompatibel zu bestehenden
  Konsumenten), 15-min-Kurve als Service-with-Response und
  Energy-Dashboard-Hook.

## Prognosen und Messungen prüfen

Die Power-History-Karte zeigt, wann sich der erwartete Tagesertrag geändert
hat. Administratoren können einen AC-Tag mit den Wechselrichterausgängen
vergleichen und die Genauigkeit der DC-Prognose nach Vorlauf untersuchen.
[Anleitung zu Messwegen, Tagesprognosen und historischen Vergleichen](docs/DASHBOARD.md#wie-gut-war-die-prognose)

## Entwicklung

Beiträge willkommen. Konventionen, Test-Architektur und Release-Prozess stehen
in **[CONTRIBUTING.md](CONTRIBUTING.md)** — insbesondere: der Code ist bewusst
handformatiert (`ruff format` wird **nicht** genutzt) und [docs/SPEC.md](docs/SPEC.md)
ist der verbindliche Vertrag. Dev-Umgebung aufsetzen: `uv sync --group dev`
(oder `make install` — dünne Hülle um uv; auch als Devcontainer verfügbar);
Tests: `make test` (Kern-Tests: `make test-core`).

## Lizenz

MIT — siehe [LICENSE](LICENSE).
