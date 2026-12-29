# Spezifikation: Balcony Solar Forecast — Mehrebenen-PV-Prognose mit Selbstlernen

> **Gilt für Version: 0.41.0** · Zuletzt aktualisiert: 2026-12-30
>
> Diese Spezifikation beschreibt **ausschließlich den Ist-Stand dieser Version**:
> was die Integration `balcony_solar_forecast` heute tut und tun muss. Sie
> enthält keine Historie, keine Entscheidungsprotokolle, keinen Lieferplan und
> keine Herkunftsvermerke. Die Herleitung — Gründungskontext, Messdatenanalysen,
> Entscheidungspunkte, Phasenplan, abgelöste Regeln und die Zuordnung der alten
> Abschnittsnummern auf diese Gliederung — liegt in `docs/HISTORIE.md`
> (nicht normativ). Veröffentlichte Änderungen je Release stehen in
> `CHANGELOG.md`, architektonische Einzelentscheidungen unter `docs/adr/`.

<!-- generated: requirements -->

[Anforderungsregister](requirements/README.md) · [Anwendungsfälle](requirements/USE-CASES.md) · [Pflege](traceability/README.md)

[API](requirements/API.md) · [BST](requirements/BST.md) · [CFG](requirements/CFG.md) · [DIA](requirements/DIA.md) · [ELE](requirements/ELE.md) · [EVA](requirements/EVA.md) · [FCT](requirements/FCT.md) · [GEO](requirements/GEO.md) · [LRN](requirements/LRN.md) · [MSR](requirements/MSR.md) · [PER](requirements/PER.md) · [PHY](requirements/PHY.md) · [QUA](requirements/QUA.md) · [REL](requirements/REL.md) · [SEC](requirements/SEC.md) · [STO](requirements/STO.md) · [SYS](requirements/SYS.md) · [UI](requirements/UI.md) · [UNC](requirements/UNC.md) · [UX](requirements/UX.md) · [WTH](requirements/WTH.md)

## §1 Vertrag, Geltung und Änderungsregeln

<a id="req-qua-0026"></a>
**REQ-QUA-0026** · Die SPEC hält das geltende Verhalten mit dauerhaft zitierbaren Abschnitten und passender Versionsangabe fest.

[REQ-QUA-0001](requirements/QUA.md#req-qua-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0001 · Geltender Vertrag**

Die SPEC muss das geltende Verhalten mit dauerhaft zitierbaren Abschnitten beschreiben.

**Abnahme** Ändert ein PR einen dokumentierten Grenzwert, stimmt die Aussage im weiterhin unter seiner bisherigen Nummer erreichbaren Abschnitt mit dem neuen Implementierungswert überein. (UC-0018)

</details>

### §1.1 Was dieses Dokument ist

<a id="req-qua-0027"></a>
**REQ-QUA-0027** · Der Vertragsstand entspricht der ausgelieferten Version und trennt heutiges Verhalten von der Historie.

[REQ-QUA-0002](requirements/QUA.md#req-qua-0002) [REQ-REL-0001](requirements/REL.md#req-rel-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0002 · Aktuelles Verhalten**

Die Ist-Spezifikation muss ausschließlich Aussagen zum geltenden Vertragsstand enthalten.

**Abnahme** Aus dem Vertrag entfallenes Verhalten steht nur noch in der Historie und die historische Übergangstabelle erhält seinen alten Verweis. (UC-0018)

**REQ-REL-0001 · Kopfversion**

Der Kopfstempel der SPEC muss der ausgelieferten Integrationsversion entsprechen.

**Abnahme** Bei abweichendem Stempel gegenüber INTEGRATION_VERSION schlägt der Versionsvergleich fehl. (UC-0018)

</details>

`docs/SPEC.md` ist der **Vertrag** dieses Projekts: es beschreibt normativ, was
die Integration tut — Physik, Lernschichten, Gates, Schnittstellen, Persistenz.
Es ist eine **Ist-Spezifikation**: jeder Satz darin behauptet, dass sich die
ausgelieferte Software heute so verhält. Überholtes Verhalten wird **ersetzt**,
nicht markiert.

Der **Versionsstempel** im Kopf nennt die Version, für die dieses Dokument
zuletzt durchgesehen wurde. Er ist maschinell gegen `const.INTEGRATION_VERSION`
(gleichlautend `manifest.json`) geprüft (§1.4): eine Release-Version, die den
Stempel nicht mitzieht, lässt die Testsuite rot laufen. Der Stempel ist damit
keine Kosmetik, sondern die Zusage „hier hat jemand hingesehen".

**Wahrheitsquelle bleibt der Code.** Widerspricht die SPEC dem implementierten
Verhalten, ist genau eines von beiden ein Bug, und der Widerspruch wird
aufgelöst statt stehengelassen.

**Zitierform.** Code, Tests, Dashboards und Doku verweisen als `SPEC §x.y` auf
die Abschnitte. Diese Verweise sind tragend: sie sind der Weg von einer Zeile
Physik zu dem Absatz, der sie begründet. Der Wächter prüft erkannte Zitate in ausgewählten
Dateien auf vorhandene Überschriften (§21). Die fachliche Zuordnung erfordert Review.

### §1.2 Wegweiser: Thema → maßgeblicher Abschnitt

<a id="req-qua-0028"></a>
**REQ-QUA-0028** · Der Wegweiser führt jeden nummerierten Hauptabschnitt auf.

[REQ-QUA-0003](requirements/QUA.md#req-qua-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0003 · Vollständiger Wegweiser**

Der Wegweiser muss jeden nummerierten Hauptabschnitt als maßgeblichen Abschnitt aufführen.

**Abnahme** Ein neuer Hauptabschnitt ohne Zeile im Wegweiser lässt dessen Vollständigkeitsprüfung fehlschlagen. (UC-0018)

</details>

| Thema | Maßgeblich | Ergänzend |
|---|---|---|
| Vertrag, Änderungsregeln, Wächter | **§1** | §21 |
| Architektur, Modulschnitt, Coordinator-Takte, Generik | **§2** | §7 (Konfiguration), §16 (Store) |
| Wetterbezug (Open-Meteo, Fetch-Kadenz, Cache, Budget) | **§3** | §11.3 (Ensemble-API), §13 |
| Physik: Sonnenstand, Clear-Sky, Transposition, IAM, Bifazial | **§4** | §5 (Horizont), §20.1 (Azimut) |
| Horizont, Verschattungsgeometrie, `tau_points`, `diffuse_tau`, SVF | **§5** | §7.4 (Feldtabelle), §9.1 (gelernte Karte) |
| Elektrik: Zelltemperatur, η, DC→AC-Kette, AC-Clamps, Re-Clamp | **§6** | §14.1 (AC-Sensorik), §9 |
| Konfiguration: `site`-Schema, Validierung, Fingerprint, Default | **§7** | §5.1 (Horizont-Semantik), §20 (Konventionen) |
| Wetterklassifikation und Zeitbinnung (gemeinsame Taxonomie) | **§8** | §9.5, §11.1, §15.2 |
| Lernschichten 1–4, Gates, Drift, Rollback | **§9** | §8 (Bins), §6.4 (Re-Clamp), §7.7 (Fingerprint) |
| Lern-Sichtbarkeit: Messkanäle, Verwurfssträhne, Repair-Issues | **§10** | §9.8 (die Gates selbst), §14.6 (Dump), §16.1 |
| Unsicherheit: Quantilbänder und Ensemble-Hüllkurve | **§11** | §8 (Bins), §12.6 (Seeding) |
| Bootstrap und Re-Bootstrap aus Historie | **§12** | §7.8 (Default-Site), §9.7 (Zeitstempel) |
| Degradationsleiter | **§13** | §14 (Sensorik), §3 (Last-Good-Cache) |
| Konsumenten-Schnittstellen, Entitäten, Attribute, Diagnostics | **§14** | §6.5 (DC/AC), §11.2 (Bänder) |
| Metriken, Skill-Scoreboard | **§15** | §8 (Strata), §16.2 (Issued-Ring) |
| Persistenz: Store-Schema, Ringe, Schreibsemantik | **§16** | §9.8 (Rollback-Ring), §12.5 (Import) |
| Verschattungsprofil-Diagramm | **§17** | §9.1/§9.2 (Datenquelle), §18.3 (Karte) |
| Dashboard und mitgelieferte Lovelace-Karten | **§18** | §14 (Entitäten), §17 (Diagramm) |
| Aktionen (Services): Inventar und Grenzen | **§19** | je definierender Fachabschnitt |
| Konventionen (Azimut, Neigung), Inbetriebnahme-Checkliste | **§20** | §7 (Schema) |
| Qualitätssicherung, Referenzvektoren, maschinelle Wächter | **§21** | §1.4 |

### §1.3 Änderungsregeln (verbindlich)

<a id="req-qua-0029"></a>
**REQ-QUA-0029** · Verhaltensänderungen aktualisieren im selben PR den passenden Abschnitt und erhalten bestehende Nummern.

[REQ-QUA-0004](requirements/QUA.md#req-qua-0004) [REQ-QUA-0005](requirements/QUA.md#req-qua-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0004 · Änderung im selben PR**

Jede Änderung des geltenden Verhaltens muss vor der Implementierung anhand der betroffenen Anforderungen und Abnahmekriterien beschrieben werden und den zuständigen SPEC-Abschnitt im selben PR aktualisieren. Eine neue oder geänderte fachlich relevante Architekturentscheidung braucht im selben PR eine verknüpfte ADR. Der PR begründet fehlenden Änderungsbedarf.

**Abnahme** Der Diff einer Grenzwertänderung aktualisiert den zuständigen SPEC-Abschnitt. Das Review findet bei einer neuen Mess- oder Lernentscheidung die verknüpfte ADR mit Alternativen und Folgen sowie die zugehörigen REQ- und TEST-IDs. (UC-0018)

**REQ-QUA-0005 · Stabile Abschnittsnummern**

Die SPEC muss bestehende Abschnittsnummern dauerhaft mit ihrem Thema belegt halten.

**Abnahme** Nach Ergänzung eines Unterabschnitts behalten alle bisherigen Abschnitte ihre Nummer und neue Nummern werden am Ende des zuständigen Themas vergeben. (UC-0018)

</details>

1. **Thematisch einsortieren, nicht chronologisch anhängen.** Neues Verhalten
   kommt als Unterabschnitt an das **Ende des thematisch zuständigen §** oder,
   wenn es kein passendes Thema gibt, als **neuer Top-Level-§ mit thematischem
   Titel**. Ein Unterpunkt unter einer fremden Versionsüberschrift ist verboten.
2. **Gleicher PR.** Jede Verhaltensänderung zieht die SPEC im **selben** PR nach;
   eine Konstante wird mit **Namen** genannt (nie mit Zeilennummer), damit die
   Aussage nicht mit dem nächsten Edit veraltet.
3. **Nummern sind ab dieser Fassung append-only.** Bestehende Abschnittsnummern
   werden nicht umnummeriert, nicht gelöscht und nicht neu belegt — der Code
   zitiert sie. Titel*text* darf präzisiert werden.
4. **Kein Versionsbezug im Text.** Ein „seit v0.x" gehört nicht in die
   Ist-Spec. Ausnahme sind **Kompatibilitätsregeln für Altzustände** (etwa:
   Legacy-Gruppenkanäle werden mitgelesen, ein Snapshot ohne Schattenkarten-
   Kurve fällt auf das gemeinsame Signal zurück) — die beschreiben laufendes
   Verhalten und sind normativ.
5. **Überholtes wird ersetzt, nicht markiert.** Was nicht mehr gilt, verlässt
   dieses Dokument. Ist die Herleitung erhaltenswert, wandert sie nach
   `docs/HISTORIE.md`; die dortige Übergangstabelle hält ältere Verweise aus
   Issues, PRs und `CHANGELOG.md` auflösbar.
6. **Versionsstempel mitziehen.** Ein Release, das den Vertrag berührt, aktualisiert
   den Kopfstempel auf die neue `INTEGRATION_VERSION`.

7. **Stabile Kennungen pflegen.** Jede Anforderung erhält eine fachliche
   REQ-ID und eine prüfbare Abnahme. Anwendungsfälle, Architekturentscheidungen
   und Testdefinitionen erhalten UC-, ADR- und TEST-IDs. Kennungen bleiben
   bei Umbenennungen erhalten. Entfallene Kennungen bleiben reserviert.

8. **Mit Vertrag und Entscheidung beginnen.** Vor einer Verhaltensänderung
   die betroffenen Einzelanforderungen und beobachtbaren Abnahmekriterien
   festlegen. Bei einer neuen oder geänderten Entscheidung über
   Architektur, Schnittstellen, das Prognosemodell oder die Behandlung
   von Mess- und Lerndaten im selben PR eine ADR anlegen oder aktualisieren.
   Sie hält Kontext, Alternativen, Entscheidung und Folgen fest.
   Implementierung und Tests im Register mit den REQ-IDs verknüpfen,
   die ADR mit denselben REQ-IDs und den betroffenen Abschnitten verbinden.
   Der PR nennt die betroffenen REQ- und ADR-IDs oder begründet, weshalb
   keine Vertragsänderung bzw. keine ADR erforderlich ist. Im Review
   werden diese Angaben fachlich geprüft.

### §1.4 Maschinelle Wächter

<a id="req-qua-0030"></a>
**REQ-QUA-0030** · Automatische Prüfungen erkennen fehlende Verweise, undokumentierte Aktionen, Felder und Reparaturmeldungen sowie Versionsdrift.

[REQ-QUA-0006](requirements/QUA.md#req-qua-0006) [REQ-QUA-0007](requirements/QUA.md#req-qua-0007) [REQ-QUA-0008](requirements/QUA.md#req-qua-0008) [REQ-QUA-0009](requirements/QUA.md#req-qua-0009) [REQ-QUA-0010](requirements/QUA.md#req-qua-0010) [REQ-QUA-0011](requirements/QUA.md#req-qua-0011) [REQ-QUA-0034](requirements/QUA.md#req-qua-0034)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0006 · Auflösbare SPEC-Zitate**

Die maschinelle SPEC-Prüfung muss jedes erkannte Abschnittszitat gegen eine bestehende Überschrift prüfen.

**Abnahme** Ein erkanntes Zitat einer fehlenden Abschnittsnummer erzeugt einen Prüffehler. (UC-0018)

**REQ-QUA-0007 · Dokumentierte Aktionen**

Jede Aktion aus services.yaml muss in der SPEC benannt sein.

**Abnahme** Eine neu deklarierte dort fehlende Aktion lässt die Inventarprüfung fehlschlagen. (UC-0018)

**REQ-QUA-0008 · Dokumentierte Felder**

Jedes öffentliche Site-Feld muss in der SPEC benannt sein.

**Abnahme** Fehlt ein öffentliches Site-Feld in der SPEC, scheitert die Feldprüfung. (UC-0018)

**REQ-QUA-0009 · Dokumentierte Reparaturmeldungen**

Jede ISSUE-ID muss in der SPEC benannt sein.

**Abnahme** Fehlt eine ISSUE-ID in der SPEC, scheitert die Inventarprüfung. (UC-0018)

**REQ-QUA-0010 · Auflösbare Dokumentpfade**

Jeder geprüfte docs-Pfad muss auf eine von Git erfasste Datei zeigen.

**Abnahme** Ein Verweis auf eine ungetrackte Datei lässt die Dokumentpfadprüfung fehlschlagen. (UC-0018)

**REQ-QUA-0011 · Aktionsinventar im Setup**

Der Setup-Docstring muss Zahl und Namen der registrierten Aktionen nennen.

**Abnahme** Entfernt man einen Aktionsnamen aus dem Docstring, scheitert sein Abgleich mit services.yaml. (UC-0018)

**REQ-QUA-0034 · Lokalisierte Reparaturgründe**

Die Reparaturmeldungen müssen in jeder unterstützten Sprache übersetzte Titel, Beschreibungen und deklarationsgetreue Platzhalter enthalten.

**Abnahme** Jeder deklarierte Reparaturgrund hat in de und en Titel und Beschreibung mit genau den Platzhaltern, die der Code bereitstellt. (UC-0018)

</details>

`tests/test_spec_integrity.py` prüft diesen Vertrag mechanisch; die Guards sind
in §21 im Detail beschrieben. Im Prüfumfang löst jedes erkannte `SPEC §x.y`-Zitat auf, jede
Aktion aus `services.yaml`, jedes öffentliche `site`-Feld und jede `ISSUE_*`-Id
ist hier benannt, jeder Top-Level-Abschnitt steht im Wegweiser (§1.2), jeder
`docs/…`-Pfad zeigt auf eine getrackte Datei, der `async_setup`-Docstring nennt
Zahl und Namen aller Aktionen, der Versionsstempel stimmt mit
`INTEGRATION_VERSION` überein, und die SPEC führt keine als historisch
markierten Abschnitte mehr.

## §2 Systemüberblick: Paketierung, Modulschnitt, Takte

<a id="req-sys-0009"></a>
**REQ-SYS-0009** · HA lädt je Anlage einen Coordinator, der Wetter und Lernstand bindet und nur vollständige Rechengenerationen veröffentlicht.

[REQ-SYS-0001](requirements/SYS.md#req-sys-0001) [REQ-SYS-0002](requirements/SYS.md#req-sys-0002) [REQ-SYS-0003](requirements/SYS.md#req-sys-0003) [REQ-SYS-0004](requirements/SYS.md#req-sys-0004) [REQ-SYS-0005](requirements/SYS.md#req-sys-0005) [REQ-SYS-0006](requirements/SYS.md#req-sys-0006) [REQ-SYS-0007](requirements/SYS.md#req-sys-0007) [REQ-SYS-0008](requirements/SYS.md#req-sys-0008)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-SYS-0001 · Eigenständige Integration**

Die Integration muss ihre Prognose über Standard-Schnittstellen von Home Assistant bereitstellen.

**Abnahme** Ein aufgesetzter Config-Entry stellt seine Prognosesensoren und Aktionen ohne geladenes Konsumentenprojekt bereit. (UC-0007)

**REQ-SYS-0002 · HA-freier Rechenkern**

Der Rechenkern muss ohne Home-Assistant-Importe auskommen.

**Abnahme** Die Importprüfung beanstandet einen Home-Assistant-Import in einer Datei unter core. (UC-0007)

**REQ-SYS-0003 · Rechentakt**

Der Coordinator muss standardmäßig alle 15 Minuten eine Neuberechnung anstoßen.

**Abnahme** Ein Entry mit Standardwerten plant zwei aufeinanderfolgende Neuberechnungstermine im Abstand von 900 Sekunden. (UC-0007)

**REQ-SYS-0004 · Asynchrone Berechnung**

Der Coordinator muss den Engine-Durchlauf an den HA-Executor delegieren.

**Abnahme** Ein kontrolliert blockierter Engine-Durchlauf lässt eine zwischenzeitlich geplante Event-Loop-Aufgabe durchlaufen. (UC-0007)

**REQ-SYS-0005 · Atomare Veröffentlichung**

Der Coordinator muss neue Prognose und zugehörigen Intraday-Stand gemeinsam nach erfolgreichem Rechenlauf veröffentlichen.

**Abnahme** Wird der Rechenlauf abgebrochen, bleiben sowohl veröffentlichte Prognose als auch Intraday-Ring und Skalar auf dem vorherigen Stand. (UC-0007)

**REQ-SYS-0006 · Zeitzonenwechsel**

Der Coordinator muss eine bei Wechsel der HA-Zeitzone laufende Berechnung verwerfen.

**Abnahme** Wechselt die HA-Zeitzone während des Engine-Aufrufs, wird dessen Ergebnis nicht veröffentlicht. (UC-0007)

**REQ-SYS-0007 · Unabhängige Nachtwertung**

Die Veröffentlichung einer Prognose muss eine während der Berechnung neu veröffentlichte Nachtwertung erhalten.

**Abnahme** Wird im pausierten Engine-Lauf eine neuere Wertung veröffentlicht, ist sie auch nach der anschließenden Prognoseübernahme sichtbar. (UC-0007)

**REQ-SYS-0008 · Standorttrennung**

Jeder Config-Entry muss eigenen Coordinator, Store und Lernzustand verwenden.

**Abnahme** Zwei verschieden benannte Entries können denselben Messkanal binden und behalten unterschiedliche Entitäts- und Repair-Kennungen. (UC-0007)

</details>

`balcony_solar_forecast` ist eine **eigenständige HA-Custom-Integration**
(HACS-Struktur). Konsumenten koppeln **ausschließlich über
Standard-HA-Schnittstellen** (§14) — Sensoren, Attribute, Service-with-Response,
Energy-Platform-Hook. Es gibt keine Code-Kopplung an ein Konsumentenprojekt.

**HA-freier Kern (harte Invariante).**
`custom_components/balcony_solar_forecast/core/` rechnet mit einfachen
Datentypen (`core/types.py`) und importiert **nichts**
aus Home Assistant. Er ist mit bare pytest testbar (`tests/core/`); der HA-Glue
(Coordinator, Config Flow, Plattformen, Services) liegt darüber. Diese Trennung
ist testbar formuliert und wird geprüft (§21).

**Rechenkern mit Standardbibliothek.** Das Manifest führt leere `requirements`.
Für die historische Wetterbeschaffung importiert `core/openmeteo_backfill.py`
bei Bedarf das von HA bereitgestellte `aiohttp` und nutzt eine übergebene
Session. Die numerische Berechnung braucht weder Netzwerk noch Fremdpakete.
pvlib und pandas dienen offline der Erzeugung der Referenzvektoren (§21).

**Generik statt Hardcoding.** Ebenen (Azimut/Neigung/Wp/η), Horizonttabellen,
Wechselrichter-Gruppen und Ist-Mess-Entitäten sind **Konfiguration** (§7).
Der allgemeine Rechenkern ist hersteller- und standortunabhängig.
`const.DEFAULT_SITE` ist ein Strukturbeispiel (§7.8). Die optionale Auswertung
von Hoymiles-Portzählern ist gerätespezifisch. Der passive Schattenversuch
für M4 und M8 (§15.2) setzt die passende Anlagenkonfiguration voraus.

**Marken-Icon lokal.** Die PNGs unter `custom_components/<domain>/brand/`
(`icon.png` / `icon@2x.png` / `logo.png` / `logo@2x.png`) werden vom lokalen
Brands-Proxy von HA ausgeliefert — **bewusst ohne** Einreichung ins
`home-assistant/brands`-Repo, sodass die Custom-Integration ihr Icon ohne
Upstream-PR mitbringt.

**Modulkarte.** `fetcher.py` (Wetterbezug, §3) → `core/solpos.py` (Sonnenstand,
§4.1) → `core/clearsky.py` (Haurwitz + k_c, §4.2) → `core/transpose.py`
(Hay-Davies, §4.3) → `core/horizon.py` (Horizont, SVF, §5) →
`core/shademap.py` (gelernte Verschattung, §9.1) → `core/electrical.py`
(Zelltemperatur, η, AC-Clamp, §6) → `core/bias.py` / `core/quantiles.py`
(Korrekturen und Bänder, §9/§11). `core/engine.py` orchestriert die Kette über
15-min-Slots × N Ebenen.

`_dayahead.py` ermittelt die Tagesprognosen ohne Intraday-Verstärkung
(§11.2, §14.1). `_forecast_payload.py` stellt die DC- und AC-Werte sowie
die Quantilkurven für den Coordinator zusammen.

Für die Driftprüfung berechnet `core/drift.py` aus den Tagesfehlern und
den bisherigen Verlusttagen die Entscheidung. `_nightly.py` wendet sie auf
den Lernzustand an (§9.8). Für `get_issued_forecast` liest `_services.py`
das Archiv und `_issued_response.py` baut die Antwort auf (§18.4).

Der Coordinator übernimmt den von `core/learner_config.py` geplanten Wechsel
der Lernkonfiguration. `_intraday.py` bildet Live- und Recorder-Samples (§9.4).
Für den Nachtlauf (§9.7) prüft `_nightly_measurements.py` den Messbezug,
`_nightly_inputs.py` bereitet Trainingsdaten auf und `_nightly_quality.py`
bewertet die Tagesqualität und die Vergleichbarkeit der Lernbasis.

`store.py` koordiniert das Speichern (§16). `_store_migration.py` führt die
Schemamigrationen aus, `_store_state.py` prüft den Zustand. Beim Bootstrap
(§12) erstellt `ForecastStore.plan_bootstrap` den Importplan.
`_store_bootstrap.py` prüft die Importdaten, `_store_provenance.py`
verarbeitet die Herkunftsnachweise.

`sensor.py` registriert die Sensoren (§14, §17). Sie teilen sich die Basis
in `_sensor_base.py`. Prognosen, Messungen, Diagnosen und Schattenprofil
liegen in `_sensor_forecast.py`, `_sensor_measurements.py`,
`_sensor_diagnostics.py` und `_sensor_shade.py`. Sensoren und Dashboard
(`_dashboard.py`) verwenden dieselben Schlüssel aus `const.py`.

**Takte.** Ein `DataUpdateCoordinator` je Config-Entry: Wetter-Fetch alle
**30 min** (`FETCH_INTERVAL_SECONDS`), Neuberechnung alle **15 min**
(`RECOMPUTE_INTERVAL_SECONDS`), nächtliches Training gegen **~01:30 lokal** im
Executor (§9.7). Ein Rechenlauf ist reine stdlib-Mathematik über
15-min-Slots × N Ebenen und muss **ohne spürbaren Einfluss auf die
Event-Loop** bleiben; der Engine-Pass läuft zusätzlich im Executor
(`hass.async_add_executor_job`), sodass selbst ein Ausreißer den Loop nicht
blockiert. Beide Intervalle sind je Entry konfigurierbar (§7.1).

**Veröffentlichung einer Rechengeneration.** Vor dem Engine-Aufruf bindet
der Coordinator Standort, Wetter, Zeitpunkt, Lernreferenzen, wirksame
Korrekturen und Herkunft. `_generation.ForecastGeneration` verbindet diese
Eingaben mit dem Rechenergebnis und den Angaben zu den Bändern (§11).
Die Energieangaben je Stunde und Tag sowie die internen Metadaten sind
schreibgeschützt.
HA erhält serialisierbare Kopien. Für die spätere Auswertung gilt genau die
Generation der ausgegebenen Prognose, auch wenn zwischenzeitlich neue
Lerndaten vorliegen (§9.7).

Ein Tick bereitet den Intraday-Ring samt Wiederanlauf, den Skalar und
die Kurvenrevisionen (§14.4) zunächst lokal vor. Bei der abschließenden
Zeitprüfung muss die verwendete Wetterreihe weiterhin ein offenes,
verwendbares Intervall im 24-Stunden-Fenster enthalten (§3). Erst dann
übernimmt der Coordinator diese Werte mit der Generation ohne weitere
asynchrone Unterbrechung. Bei Abbruch oder fehlgeschlagener Berechnung
bleibt der vorige veröffentlichte Stand erhalten. Der Wettercache kann
unabhängig davon einen erfolgreichen Abruf enthalten. Der Ausfall einer
optionalen Tagesprojektion wird getrennt ausgewiesen.

Wechselt die HA-Zeitzone während des Laufs, wird die Berechnung verworfen.
Die Nachtverarbeitung darf eine alte Ausgabe unter einer geänderten
Zeitzone nicht als neue Tagesprognose archivieren. Die Nachtwertung (§15)
läuft unabhängig von der Prognose. Veröffentlicht sie während der Berechnung
ein neueres Ergebnis, bleibt dieses bei Übernahme der Prognose erhalten.

**Eine Config-Entry je Standort**, eindeutig über den Anlagennamen. Mehrere
Anlagen sind zulässig; die Aktionen lösen ihr Ziel entsprechend auf (§19).
Eine **geteilte `actual_entity`** (zwei Entries verweisen auf denselben
Messkanal) ist nicht verboten und wird nicht validiert: jeder Entry hat
eigenen Coordinator, Store und Lernzustand und trainiert unabhängig gegen
dieselbe Grundwahrheit; Entitäten und Repair-Issues sind entry-gescoped
(`{entry_id}` im Unique-ID bzw. Issue-Suffix), sodass nichts kollidiert.
Praktisch ist das doppelter Fetch- und Lernaufwand ohne Erkenntnisgewinn.

## §3 Wetterbezug: Open-Meteo-Fetch, Validierung und Cache

<a id="req-wth-0024"></a>
**REQ-WTH-0024** · Nur gültige Zeitreihen mit nutzbarem Nahintervall ersetzen den Wettercache, begrenzte Wiederholungen erhalten den Altersanker.

[REQ-SEC-0012](requirements/SEC.md#req-sec-0012) [REQ-WTH-0001](requirements/WTH.md#req-wth-0001) [REQ-WTH-0002](requirements/WTH.md#req-wth-0002) [REQ-WTH-0003](requirements/WTH.md#req-wth-0003) [REQ-WTH-0004](requirements/WTH.md#req-wth-0004) [REQ-WTH-0005](requirements/WTH.md#req-wth-0005) [REQ-WTH-0006](requirements/WTH.md#req-wth-0006) [REQ-WTH-0007](requirements/WTH.md#req-wth-0007) [REQ-WTH-0008](requirements/WTH.md#req-wth-0008) [REQ-WTH-0009](requirements/WTH.md#req-wth-0009) [REQ-WTH-0010](requirements/WTH.md#req-wth-0010) [REQ-WTH-0011](requirements/WTH.md#req-wth-0011) [REQ-WTH-0012](requirements/WTH.md#req-wth-0012) [REQ-WTH-0013](requirements/WTH.md#req-wth-0013) [REQ-WTH-0014](requirements/WTH.md#req-wth-0014) [REQ-WTH-0028](requirements/WTH.md#req-wth-0028) [REQ-WTH-0029](requirements/WTH.md#req-wth-0029) [REQ-WTH-0030](requirements/WTH.md#req-wth-0030) [REQ-WTH-0031](requirements/WTH.md#req-wth-0031) [REQ-WTH-0032](requirements/WTH.md#req-wth-0032) [REQ-WTH-0033](requirements/WTH.md#req-wth-0033) [REQ-WTH-0034](requirements/WTH.md#req-wth-0034) [REQ-WTH-0035](requirements/WTH.md#req-wth-0035) [REQ-WTH-0042](requirements/WTH.md#req-wth-0042) [REQ-WTH-0043](requirements/WTH.md#req-wth-0043)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-SEC-0012 · Redigierter Live-Wetterabruf**

Der Live-Wetterabruf muss fehlerhaften Anbieterinhalt ohne Koordinaten und Anfrageparameter melden.

**Abnahme** Eine fehlerhafte Antwort mit Standortparametern erzeugt eine FetchError ohne diese Parameter in Fehlertext oder sichtbarer Kette. (UC-0003)

**REQ-WTH-0001 · Rohwetterabruf**

Der reguläre Wetterabruf muss Strahlungsrohkomponenten und Temperatur als Viertelstundenwerte sowie Bewölkung, Sicht und Schnee als Stundenkontext für ICON Seamless anfordern.

**Abnahme** Die Anfrage enthält die in §3 genannten minutely_15- und hourly-Felder sowie models=icon_seamless und enthält kein GTI. (UC-0003)

**REQ-WTH-0002 · UTC-Abfragefenster**

Die Wetteranfrage muss einen vergangenen und vier prognostizierte UTC-Kalendertage abdecken.

**Abnahme** Die Anfrageparameter lauten timezone=UTC, past_days=1 und forecast_days=4. (UC-0003)

**REQ-WTH-0003 · Leere Antworten**

Der Wetterabruf muss eine erfolgreiche HTTP-Antwort mit ausschließlich fehlenden Wetterwerten als Fehlschlag behandeln.

**Abnahme** Ein HTTP-200-Payload mit durchgehend null in den Viertelstundenfeldern wird verworfen. (UC-0003)

**REQ-WTH-0004 · Zeitachsenvalidierung**

Der Wetterabruf muss vor Cache-Übernahme beide Zeitachsen vollständig auf Parsebarkeit, Raster, Kontiguität und strikten Anstieg prüfen.

**Abnahme** Je eine Antwort mit unlesbarem Zeitstempel, Lücke oder Wiederholung wird abgelehnt und verändert den Last-Good-Payload und dessen Altersanker nicht. (UC-0003)

**REQ-WTH-0005 · Numerische Wetterwerte**

Die Wetterverarbeitung muss boolesche Strahlungs- oder Temperaturwerte als fehlend behandeln.

**Abnahme** Nach Abruf und nach Cache-Restore ist derselbe Slot mit einer Temperatur true unbekannt und ein Slot mit expliziter numerischer Nullstrahlung gültig. (UC-0003)

**REQ-WTH-0006 · Nutzbares Nahintervall**

Der Abruf muss mindestens ein noch offenes nutzbares Viertelstundenintervall im 24-Stunden-Fenster verlangen.

**Abnahme** Ein gültiges Nullstrahlungsintervall zählt kurz vor seinem Ende und zählt exakt an seinem Ende nicht mehr, während lediglich ferne Intervalle einen Retry auslösen. (UC-0003)

**REQ-WTH-0007 · Konstanter Abrufbezug**

Der Wetterabruf muss für alle Versuche desselben Abrufs denselben UTC-Bezugszeitpunkt verwenden.

**Abnahme** Ein ursprünglich offener Slot wird bei fortschreitender Uhr in einem Wiederholungsversuch gegen denselben Startbezug geprüft. (UC-0003)

**REQ-WTH-0008 · Cache-Kennung**

Der Wettercache muss einen gespeicherten Payload nur bei passender Anfragekennung wiederverwenden.

**Abnahme** Beim Neustart am selben Standort mit demselben Modell ist der Cache wieder nutzbar und nach Änderung des Modells oder der Koordinaten wird frisches Wetter angefordert. (UC-0003)

**REQ-WTH-0009 · Abdeckungsrangfolge**

Die Wetterauswahl muss Kandidaten zuerst nach Anzahl naher nutzbarer Intervalle, dann nach spätestem Nahintervallende und erst danach nach gesamter Zukunftsabdeckung ordnen.

**Abnahme** Bei gleicher Nahabdeckung gewinnt der Kandidat mit dem später endenden Nahintervall auch dann, wenn der andere mehr Fernintervalle besitzt. (UC-0003)

**REQ-WTH-0010 · Cache-Alter**

Der Cache darf einen Ersatz nach Ablauf von MAX_PAYLOAD_AGE_HOURS nicht zurückhalten.

**Abnahme** Ein alter abgelaufener Cache mit mehr historischen Intervallen wird durch eine kürzere verwendbare Vorhersage ersetzt und ein bei der Auswahl behaltener Cache behält seinen Altersanker. (UC-0003)

**REQ-WTH-0011 · Recheck bei Veröffentlichung**

Eine neue Prognose darf nur veröffentlicht und archiviert werden, solange mindestens ein verwendbares Wetterintervall im Nahfenster offen bleibt.

**Abnahme** Läuft das letzte nutzbare Intervall im Engine-Durchlauf ab, bleiben der veröffentlichte Stand und das Archiv unverändert. (UC-0003)

**REQ-WTH-0012 · Begrenzte Wiederholungen**

Der Wetterabruf muss die Zahl seiner Versuche durch MAX_TRIES begrenzen.

**Abnahme** Bei durchgängigem Abruffehler endet der Aufruf nach höchstens MAX_TRIES Versuchen mit einem Fehlschlag. (UC-0003)

**REQ-WTH-0013 · Langes Retry-After**

Der Wetterabruf darf einen Retry-After-Hinweis oberhalb der Inline-Grenze nicht im laufenden Tick abwarten.

**Abnahme** Ein Hinweis oberhalb _RETRY_AFTER_MAX_INLINE_SECONDS beendet den Versuch ohne Inline-Wartezeit. (UC-0003)

**REQ-WTH-0014 · Kadenz nach Fehlschlag**

Der Coordinator muss nach einem erfolglosen Wetterabruf mindestens bis zur kleineren Dauer aus Fetch-Intervall und FAILED_FETCH_MIN_INTERVAL_SECONDS auf den nächsten Abruf warten.

**Abnahme** Bei 30 Minuten Fetch- und fünf Minuten Recompute-Intervall führt der nächste Recompute-Tick zu keiner Wiederholung und lässt das Cache-Alter weiter steigen. (UC-0003)

**REQ-WTH-0028 · Wiederverwendete Wetterinterpretation**

Der Wettercache muss einen erfolgreich interpretierten Payload bis zur nächsten Übernahme wiederverwenden.

**Abnahme** Mehrere Recomputes parsen einmal, ein neuer Payload erzwingt erneutes Parsen, und eine fehlgeschlagene Interpretation wird nicht gespeichert. (UC-0003)

**REQ-WTH-0029 · Wiederholbarkeit von Abruffehlern**

Der reguläre Wetterabruf muss Server-, Transport- und JSON-Lesefehler als wiederholbar und dauerhafte Clientfehler als abschließend behandeln.

**Abnahme** HTTP 500, Timeout und ein nicht lesbarer JSON-Body sind wiederholbar, HTTP 404 bricht ohne anschließenden Versuch ab. (UC-0003)

**REQ-WTH-0030 · Wetter-Payload-Form**

Der Wetterabruf muss die zwei erwarteten Wetterblöcke einschließlich Pflichtarrays in passender Rasterlänge prüfen.

**Abnahme** Ein korrekter Körper wird gelesen, bei fehlendem Block, falscher Repräsentation oder abweichender Arraylänge wird ein FetchError ausgelöst. (UC-0003)

**REQ-WTH-0031 · Stundenkontext der Wetterdaten**

Die Wetterverarbeitung muss Sicht, Wolken und Schnee der UTC-Stunde des jeweiligen Slotbeginns übernehmen.

**Abnahme** Eine Stundenendmarke übernimmt Kontext der vorangehenden Stunde, bei Schneefall 2 cm und Schneedecke 0,15 m bleiben beide Werte in ihren ursprünglichen Einheiten. (UC-0003)

**REQ-WTH-0032 · Strahlungsplatzhalter bei Lücken**

Die Wetterverarbeitung muss negative Strahlung numerisch auf null begrenzen und fehlende Strahlung mit null sowie fehlender Strahlungsevidenz kennzeichnen.

**Abnahme** Negative Strahlung ergibt null, fehlende GHI wird als null ohne GHI-Evidenz geführt und numerische Null bleibt numerisch bekannter Wert. (UC-0003)

**REQ-WTH-0033 · Strahlungs-Rohabdeckungszählung**

Die Zählung der Strahlungsabdeckung darf nur Viertelstunden mit vorhandenen Strahlungswerten zählen.

**Abnahme** Bei vier ursprünglich vorhandenen GHI-Werten entstehen vier Zählungen, bei zwei fehlenden GHI-Werten bleiben zwei und ein leerer Payload liefert null. (UC-0003)

**REQ-WTH-0034 · Wetter-Restore ohne Frischebehauptung**

Der Wettercache muss bei Wiederanlauf den gespeicherten UTC-Abrufzeitpunkt erhalten und weiter einen ersten Live-Abruf zulassen.

**Abnahme** Nach Restore ist der alte Abrufzeitpunkt definiert, ein Live-Versuch ist fällig und der Status ist cached. (UC-0003)

**REQ-WTH-0035 · Unbekannte Temperatur im Wetterraster**

Die Wetterverarbeitung muss eine fehlende Temperatur als unbekannt erhalten und vorhandene Temperaturen numerisch übernehmen.

**Abnahme** Eine fehlende Temperatur bleibt None und der benachbarte Wert 1 bleibt 1 Grad Celsius. (UC-0003)

**REQ-WTH-0042 · Getrennte Wetter-Abrufzeitpunkte**

Der Wettercache muss den letzten Versuch getrennt vom Zeitpunkt des zuletzt übernommenen Payloads führen.

**Abnahme** Fehler und erfolgreiche schlechtere Payloads aktualisieren den Versuch, lassen das Payloadalter aber unverändert. Eine erfolgreiche Übernahme aktualisiert beide Zeitpunkte. (UC-0003)

**REQ-WTH-0043 · Erfolgreicher Wetterabruf**

Der Abruf muss die erste gültige Antwort ohne weitere Versuche zurückgeben.

**Abnahme** Nach einem erfolgreichen ersten Versuch erhält der Aufrufer die unveränderte Antwort ohne Wartezeit oder weiteren Netzaufruf. (UC-0003)

</details>

**Ein Call je Zyklus** gegen `OPEN_METEO_URL`:
`minutely_15=shortwave_radiation,direct_normal_irradiance,diffuse_radiation,temperature_2m`
plus `hourly=cloud_cover_low,cloud_cover_mid,cloud_cover_high,visibility,snowfall,snow_depth`,
`models=icon_seamless`, `past_days=1`, `forecast_days=4`. ICON-D2 liefert für Mitteleuropa
native 15-min-Werte; die stündlichen Felder tragen den Wolken-/Sicht-/Schnee-
Kontext für Klassifikation (§8) und Schnee-Albedo (§4.6).

**Warum vier Prognosetage für einen Drei-Tage-Horizont.** Der Fetch läuft mit
`timezone=UTC`, und `forecast_days` zählt **UTC-Tage ab dem aktuellen
UTC-Datum**. Am lokalen Abend (UTC+2) läge der lokale d2 sonst teilweise
jenseits eines Drei-UTC-Tage-Fensters — der Puffertag deckt den lokalen
Drei-Tage-Horizont immer ab. Der zusätzliche vergangene UTC-Tag deckt die bereits verstrichenen hellen Stunden des lokalen Heute westlich von UTC ab.

**Schema-Validierung statt HTTP-Status.** `fetcher.validate_payload` prüft die
**Form** der Antwort, nicht nur den Statuscode. Insbesondere die
HTTP-200-mit-Nulls-Falle: Open-Meteo antwortet unter Umständen mit 200 und
durchgehend `null`-Werten; ein solcher Payload wird verworfen wie ein
Fehlschlag, damit die Degradationsleiter (§13) greift statt still eine
Nullkurve auszuliefern. Vor der Übernahme wird die **gesamte Antwort geparst**:
beide Zeitachsen müssen parsebar, streng aufsteigend, lückenlos und auf ihrem
15-Minuten- bzw. Stundenraster liegen. Ein Parse-/Zeitachsenfehler verändert
weder den gespeicherten Last-Good-Payload noch seinen Altersanker.

**Last-Good-Cache im Store.** Der zuletzt gültige Payload liegt im `Store`
(§16.2) und **übersteht einen Neustart**. Beim Laden müssen die gespeicherten Anfrageparameter zum Standort und Wettermodell passen. Bei fehlender oder abweichender Kennung wird frisches Wetter angefordert. Sein Alter wird ehrlich fortgeschrieben
(§13) und nie auf ~0 zurückgesetzt, auch nicht, wenn ein ärmerer neuer Payload
zugunsten des reicheren alten verworfen wird. Zuerst zählt die Abdeckung der nächsten 24 Stunden. Bei gleicher Anzahl
entscheidet das spätere Ende des letzten nutzbaren Nahintervalls, danach
die Abdeckung der gesamten Zukunft. Es zählen ausschließlich
Intervalle mit numerisch gültigem GHI, DNI, DHI und Temperatur, deren Ende noch in der Zukunft liegt. Ein expliziter Strahlungswert von 0 ist gültig. Boolesche JSON-Werte gelten beim Abruf und beim erneuten Laden des Wettercaches als fehlend, auch bei der Temperatur. Fehlende Strahlung oder Temperatur kennzeichnet einen unbekannten Slot. Der zeitneutrale Parser akzeptiert Lücken. Die inhaltliche Prüfung
verlangt mindestens ein nutzbares Viertelstundenintervall, das die nächsten
24 Stunden ab dem UTC-Bezugszeitpunkt schneidet. Ein exakt jetzt endendes
Intervall zählt nicht. Beim Abruf bleibt der Zeitpunkt über alle Versuche
gleich. Fehlende Vergangenheit ist unkritisch, ausschließlich ferne Daten
lösen einen erneuten Versuch aus. Auch ein bevorzugter Altstand und die
endgültige Ausgabe brauchen noch ein solches Intervall. Läuft es während der Berechnung ab, wird keine neue Ausgabe veröffentlicht
oder archiviert. Ein alter Payload darf einen Ersatz nur bis `MAX_PAYLOAD_AGE_HOURS`
zurückhalten; abgelaufene historische Abdeckung blockiert die Erholung nicht.

**Retry.** Begrenzte Versuche (`MAX_TRIES`) mit **Backoff und Jitter**. Ein
Serverhinweis `Retry-After` über `_RETRY_AFTER_MAX_INLINE_SECONDS` wird **nicht**
inline abgewartet: der Coordinator serviert weiter aus dem Last-Good-Cache und
versucht es in seiner eigenen Kadenz erneut, statt den Tick zu blockieren. Nach
einem **Fehlversuch** plant der Coordinator den nächsten Versuch frühestens nach
`min(fetch_interval_seconds, FAILED_FETCH_MIN_INTERVAL_SECONDS)` (15 min) ein —
nie in jedem Recompute-Tick —; der Versuchsanker zählt auch den Fehlversuch,
während der Altersanker des servierten Payloads unberührt weiteraltert (§13).

**Budget.** Das Open-Meteo-Free-Tier erlaubt 10 000 Calls/Tag; ein Call je
30 min sind ~48/Tag und lassen Raum für Ensemble (§11.3) und Bootstrap (§12).

**Warum keine serverseitige GTI.** Open-Meteos GTI-Parameter rechnet
**isotrop**, mit **fixem Albedo 0,20** und **einer Ebene je Call**. Auf den
steilen Balkonebenen ist das nachweislich zu niedrig, Schnee-Albedo ist nicht
abbildbar, und N Ebenen kosteten N Calls. Deshalb holt die Integration die
Rohkomponenten und transponiert lokal (§4.3).

## §4 Physikkern: Sonnenstand, Clear-Sky, Transposition

<a id="req-phy-0019"></a>
**REQ-PHY-0019** · Die Engine transponiert die Rohstrahlung für jede Ebene mit dem Sonnenstand zur Intervallmitte.

[REQ-PHY-0001](requirements/PHY.md#req-phy-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0001 · Lokale Physikkette**

Die Engine muss die lokale Physikkette für jede Modulebene und jeden Viertelstundenslot ausführen.

**Abnahme** Zwei unterschiedlich ausgerichtete Ebenen liefern bei denselben Morgenwetterdaten unterschiedliche berechnete Direktstrahlanteile. (UC-0004)

</details>

### §4.1 Sonnenstand

<a id="req-phy-0020"></a>
**REQ-PHY-0020** · Der Sonnenstand bleibt nachts definiert und liefert zusammen mit der scheinbaren Sonnenzeit die astronomische Referenz.

[REQ-PHY-0002](requirements/PHY.md#req-phy-0002) [REQ-PHY-0003](requirements/PHY.md#req-phy-0003) [REQ-PHY-0004](requirements/PHY.md#req-phy-0004) [REQ-PHY-0032](requirements/PHY.md#req-phy-0032) [REQ-PHY-0033](requirements/PHY.md#req-phy-0033) [REQ-PHY-0034](requirements/PHY.md#req-phy-0034)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0002 · NOAA-Sonnenstand**

Der berechnete Sonnenstand muss die PVGIS-verifizierten Referenzwerte mit weniger als 0,3 Grad Abweichung treffen.

**Abnahme** Für die Referenzzeitpunkte am Teststandort liegt die Winkelabweichung unter 0,3 Grad. (UC-0004)

**REQ-PHY-0003 · Negative Nachtelevation**

Die Sonnenstandsberechnung muss auch nachts eine definierte negative Elevation liefern.

**Abnahme** Ein Standort mit Sonne unter dem Horizont erhält eine endliche Elevation kleiner als null. (UC-0004)

**REQ-PHY-0004 · Scheinbarer Mittag**

Die scheinbare Sonnenzeit muss aus Standortlänge und Sonnenstand bestimmt werden.

**Abnahme** Für denselben UTC-Zeitpunkt ergeben unterschiedliche Darstellungen der Ortsuhr denselben Wert in Stunden relativ zum wahren Mittag. (UC-0004)

**REQ-PHY-0032 · Sonnenstand für zeitzonenbewusste Zeitpunkte**

Der Sonnenstand muss zeitzonenbewusste Darstellungen desselben absoluten Zeitpunkts identisch auswerten und zeitzonenlose Zeitpunkte ablehnen.

**Abnahme** Naive Datumswerte erzeugen einen ValueError und Berlin, UTC sowie ein fester Offset liefern beim gleichen Zeitpunkt dieselben Winkel. (UC-0004)

**REQ-PHY-0033 · Stetige scheinbare Sonnenwinkel**

Der Sonnenstand muss in der Nähe des Horizonts endliche und bei lokaler Mittagsquerung stetige Winkel liefern.

**Abnahme** Eine Folge nahe Sonnenaufgang hat endliche Elevationen und ein kurzes Raster um Sonnenmittag keinen Azimutsprung. (UC-0004)

**REQ-PHY-0034 · Elevationswinkel zum Äquinoktium**

Die Sonnenstandsberechnung muss um das Äquinoktium den aus der Standortbreite folgenden Mittagswinkel annähern.

**Abnahme** Die Elevation bei Sonnenmittag stimmt mit 90 Grad minus geographischer Breite auf ein Grad überein. (UC-0004)

</details>

`core/solpos.py` rechnet den Sonnenstand in **geschlossener NOAA-Form** (stdlib
`math`). **Genauigkeitsziel < 0,3°** gegen PVGIS-verifizierte Referenzwerte;
die Prüfanker liegen in `tests/core/test_solpos.py` (§21). Unter dem Horizont
und nachts liefert die Funktion definierte Werte (negative Elevation), sodass
nachgelagerte Stufen ohne Sonderfälle auf „Sonne unten" prüfen können.
`solpos.hours_from_solar_noon` liefert die scheinbare Sonnenzeit für die
Tagesabschnitts-Binnung (§8).

### §4.2 Clear-Sky und Clear-Sky-Index

<a id="req-phy-0021"></a>
**REQ-PHY-0021** · Der Haurwitz-Klarhimmel normiert gemessene Strahlung für Klassifikation und Lernfreigabe.

[REQ-PHY-0005](requirements/PHY.md#req-phy-0005) [REQ-PHY-0006](requirements/PHY.md#req-phy-0006) [REQ-PHY-0029](requirements/PHY.md#req-phy-0029) [REQ-PHY-0030](requirements/PHY.md#req-phy-0030) [REQ-PHY-0039](requirements/PHY.md#req-phy-0039)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0005 · Haurwitz-Klarhimmel**

Der Klarhimmelindex muss auf dem Quotienten aus GHI und Haurwitz-Klarhimmel-GHI basieren.

**Abnahme** Bei 30 Grad Elevation und gemessener GHI in Höhe des halben unabhängigen Haurwitz-Referenzwerts beträgt der Index 0,5. (UC-0004)

**REQ-PHY-0006 · Index als Lernsignal**

Die physikalische Leistungsprognose muss die gelieferten Strahlungswerte verwenden und den Klarhimmelindex auf Klassifikation, Lern-Gates und Normierung beschränken.

**Abnahme** Bei unveränderten Wetterstrahlungswerten ändert ein veränderter Gate-Klarhimmelindex die RAW-Leistung nicht. (UC-0004)

**REQ-PHY-0029 · Haurwitz-Klarhimmelstrahlung**

Die Haurwitz-Referenzstrahlung muss am und unter dem Horizont null sein und bei steigender positiver Elevation bis zum Zenit endlich und streng ansteigen.

**Abnahme** Die Nachtfälle und der Zenitwert gemäß 1098 mal exp(−0,059) sowie die monotonen Zwischenwerte stimmen überein. (UC-0004)

**REQ-PHY-0030 · Definierter Klarheitsindex**

Der Klarheitsindex muss bei nicht positiver Haurwitz-Referenz null liefern und bei ungültigen Eingaben endlich und nicht negativ bleiben.

**Abnahme** Positive GHI bei Sonne am Horizont liefert null und numerische Randfälle liefern einen endlichen nicht negativen Index. (UC-0004)

**REQ-PHY-0039 · Nächtliche Stundenrekonstruktion**

Die historische Rekonstruktion muss bei Sonne unter dem Horizont Direktstrahlung ausschließen und vorhandenes diffuses Licht berücksichtigen.

**Abnahme** Ohne Einstrahlung ergeben sich nachts 0 Wh für beide Anteile. Bei Dämmerung mit positiver Diffusstrahlung bleibt der Direktanteil null und der diffuse Beitrag einer freien horizontalen Ebene positiv. (UC-0006)

</details>

`core/clearsky.py` liefert den **Haurwitz**-Klarhimmel-GHI und daraus den
**Clear-Sky-Index** `k_c = GHI / Haurwitz(Elevation)`. k_c ist **ausschließlich
Lern-Gate und Normierung** — nie Prognosequelle. Haurwitz ist bei Tiefstand
grob; Aufrufer gaten k_c deshalb **elevationsabhängig** (§9.1) bzw. fallen
unterhalb `CLOUD_KC_MIN_ELEVATION_DEG` auf eine andere Klassifikationsquelle
zurück (§8).

### §4.3 Transposition (Hay-Davies) je Ebene

<a id="req-phy-0022"></a>
**REQ-PHY-0022** · Hay-Davies berücksichtigt die Sonnendistanz, begrenzt R_b auf zehn und ordnet bei weniger als 3° den Diffusanteil der isotropen Komponente zu.

[REQ-PHY-0007](requirements/PHY.md#req-phy-0007) [REQ-PHY-0008](requirements/PHY.md#req-phy-0008) [REQ-PHY-0009](requirements/PHY.md#req-phy-0009) [REQ-PHY-0010](requirements/PHY.md#req-phy-0010) [REQ-PHY-0035](requirements/PHY.md#req-phy-0035) [REQ-PHY-0036](requirements/PHY.md#req-phy-0036) [REQ-PHY-0037](requirements/PHY.md#req-phy-0037) [REQ-PHY-0038](requirements/PHY.md#req-phy-0038)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0007 · Ebenentransposition**

Die Transposition muss die Einstrahlung je Ebene nach Hay-Davies bestimmen.

**Abnahme** Für die Referenzvektoren stimmen Direktanteil, Diffusanteile und Reflexion im spezifizierten Toleranzbereich mit pvlib überein. (UC-0004)

**REQ-PHY-0008 · Exzentrizität**

Kosmische Normalstrahlung muss bei vorhandenem Jahrestag den jahreszeitlichen Faktor in Ai berücksichtigen.

**Abnahme** Bei gleichem DNI unterscheiden sich die berechneten Anisotropieindizes für einen Tag nahe Jahresanfang und Jahresmitte gemäß dem Cosinusfaktor. (UC-0004)

**REQ-PHY-0009 · Tiefstand**

Unter drei Grad Sonnenhöhe muss der zirkumsolare Diffusanteil in den isotropen Rest übergehen.

**Abnahme** Bei 2,9 Grad und positivem DHI ist der zirkumsolare Anteil null und die Aufteilung verliert dadurch keinen DHI-Anteil. (UC-0004)

**REQ-PHY-0010 · Projektionsdeckel**

Der Verhältnisfaktor R_b muss auf zehn begrenzt werden.

**Abnahme** Ein rechnerisch über zehn liegender Projektionsfaktor liefert denselben zirkumsolaren Anteil wie ein Faktor zehn. (UC-0004)

**REQ-PHY-0035 · Direkter Projektionsanteil**

Hay-Davies muss den direkten Anteil auf die Vorderseite durch den nicht negativen Kosinus des Einfallswinkels projizieren.

**Abnahme** Die Rückseite erhält keinen Direktanteil, der Vorderseitenwert entspricht DNI mal Einfallskosinus und überschreitet DNI nicht. (UC-0004)

**REQ-PHY-0036 · Gültige POA-Komponenten**

Die Transposition muss für endliche Wetterwerte nicht negative und endliche POA-Komponenten berechnen.

**Abnahme** Nullstrahlung liefert vier Nullanteile, negative Eingangswetterwerte ergeben keine negativen Komponenten, und Grenzwinkel liefern endliche Werte. (UC-0004)

**REQ-PHY-0037 · Isotroper Diffusanteil**

Die isotrope Diffusstrahlung muss nach dem isotropen Sichtfaktor der Modulebene begrenzt bleiben.

**Abnahme** Unter dem Horizont entspricht der isotrope Anteil dem gesamten DHI mal Sichtfaktor und bleibt bei positiver Sonne stets höchstens DHI. (UC-0004)

**REQ-PHY-0038 · Horizontale POA-Energiebilanz**

Die POA einer freien horizontalen Ebene muss bei konsistenten Wetterstrahlungswerten ungefähr der globalen Horizontalstrahlung entsprechen.

**Abnahme** Bei einer üblichen Sonnenhöhe bleibt die Abweichung zur GHI innerhalb von zwei Prozent und der Bodenanteil ist null. (UC-0004)

</details>

`core/transpose.py` rechnet je Ebene **Hay-Davies**:

- **Beam** aus DNI über den Einfallswinkel,
- **zirkumsolarer Diffusanteil** über den Anisotropie-Index
  `Ai = DNI / E0n` mit der extraterrestrischen Normalstrahlung
  `E0n = 1361 · (1 + 0,033 · cos(2π · doy / 365))` (Sonnendistanz-Exzentrizität;
  der Erd-Sonne-Abstand schwankt ±3,3 % übers Jahr). Die Engine reicht den
  Slot-`doy` durch, sodass Live- und Backfill-Pfad identisch rechnen;
  `doy=None` bedeutet die feste Solarkonstante und bleibt für reine Aufrufer
  zulässig.
- **isotroper Rest × Sky-View-Faktor** (§5.3),
- **Bodenreflex** (§4.6).

**Pflicht-Deckel gegen Tiefstands-Artefakte:** der Verhältnisfaktor R_b ist auf
**≤ 10** gedeckelt, und unterhalb **3° Sonnenhöhe** wird der zirkumsolare Anteil
auf 0 gesetzt (`ai = 0` **vor** dem Diffus-Split, sodass der misstrauische
Anteil in die isotrope Kuppel fällt statt zu verschwinden).

### §4.4 Einfallswinkel-Modifikator (IAM)

<a id="req-phy-0023"></a>
**REQ-PHY-0023** · Der ASHRAE-Faktor korrigiert Beam und Zirkumsolar vor Ermittlung der unverschatteten Lernreferenz.

[REQ-PHY-0011](requirements/PHY.md#req-phy-0011)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0011 · ASHRAE-Winkelkorrektur**

Die Engine muss den ASHRAE-IAM auf Beam und zirkumsolaren Diffus vor Bildung der ungegateten Lernreferenz anwenden.

**Abnahme** Bei 60 Grad Einfallswinkel skaliert (1-IAM_B0) die beiden Strahlanteile der Lernreferenz, während der isotrope Diffus unverändert bleibt. (UC-0004)

</details>

ASHRAE-IAM `f = 1 − IAM_B0 · (1/cos θ − 1)` auf **Beam + Zirkumsolar**,
angewandt in der **Engine** nach der reinen Transposition (pvlib-analog, damit
die Golden-Vektoren vergleichbar bleiben) und **vor** der ungegateten
Trainer-Referenz (§9.1). Ohne diese Reihenfolge absorbierte die Shademap den
Glasreflexionsverlust (5–15 % bei AOI > 60°, auf steilen Fassaden großer
Tagesanteil) als AOI-förmige Phantom-Verschattung.

### §4.5 Bifazialer Beam-Gain

<a id="req-phy-0024"></a>
**REQ-PHY-0024** · Der optionale bifaziale Faktor von 1,0 bis 1,3 skaliert nur Beam und Zirkumsolar vor dem Horizont.

[REQ-CFG-0001](requirements/CFG.md#req-cfg-0001) [REQ-PHY-0012](requirements/PHY.md#req-phy-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0001 · Bifazialer Ladebereich**

Der Loader muss den bifazialen Gain auf 1,0 bis 1,3 klemmen und bei fehlendem Feld 1,0 verwenden.

**Abnahme** Ein gespeicherter Altwert 1,6 lädt als 1,3 und eine Konfiguration ohne Gain liefert dieselbe Kurve wie mit explizit 1,0. (UC-0004)

**REQ-PHY-0012 · Bifazialer Strahlgewinn**

Der bifaziale Gain muss nur Beam und Zirkumsolar nach dem IAM und vor der ungegateten Lernreferenz skalieren.

**Abnahme** Bei Gain 1,2 steigt ein reiner Beam-Slot vor dem Horizontgate um 20 Prozent und ein vom isotropen Diffus dominierter Slot ohne Beam oder Zirkumsolar behält seinen Wert. (UC-0004)

</details>

Der optionale Site-Faktor `bifacial_beam_gain` (§7.2) wirkt auf **nur**
Beam + Zirkumsolar, in der Engine **nach** dem IAM und **vor** der ungegateten
Trainer-Referenz und dem τ-Gate. Er wirkt damit identisch auf die RAW- und die
korrigierte Kurve und hebt einen ehrlich unterschätzten Direktstrahl (bifaziale
Rückseite, steile Geometrie) in die **Rohphysik**, statt gedeckelte Lerner
(Transmittanz ≤ 1, Bias-Zellen) das Defizit als >1-Korrektur ausdrücken zu
lassen. Iso-Diffus und Bodenreflex bleiben unberührt. Default
`BEAM_GAIN_DEFAULT` = 1,0 ist die **Identität**: eine Konfiguration ohne das
Feld verhält sich unverändert.

Das Band ist `[SITE_BEAM_GAIN_MIN, SITE_BEAM_GAIN_MAX]` = **[1,0; 1,3]**
(Lade-Clamp in `SiteConfig.from_dict`, Formular-Grenze im Config-Flow). Die
Obergrenze ist physikalisch begründet, nicht willkürlich: realer
Bifazialgewinn liegt typischerweise bei 5–25 %, und der Referenzstandort
validierte 1,23–1,25 (Backtest 2026-07). Jenseits von ~1,3 wäre der Faktor
keine Physik-Korrektur mehr, sondern brächte genau die Überhöhung zurück, die
er ersetzen soll — mit denselben Folgefehlern (Morgen-Übertreibung,
saturierte Shademap-Bins). Ein gespeicherter Alt-Wert > 1,3 lädt daher
geklemmt auf 1,3 (früheres Maximum 1,6).

### §4.6 Bodenreflex und Albedo

<a id="req-phy-0025"></a>
**REQ-PHY-0025** · Für den Bodenreflex ersetzt eine Schneedecke die konfigurierte oder voreingestellte Albedo.

[REQ-PHY-0013](requirements/PHY.md#req-phy-0013) [REQ-PHY-0014](requirements/PHY.md#req-phy-0014) [REQ-PHY-0031](requirements/PHY.md#req-phy-0031)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0013 · Bodenreflex**

Der Bodenreflex muss sich aus Albedo mal GHI mal halber Differenz zwischen eins und Cosinus der Ebenenneigung ergeben.

**Abnahme** Bei senkrechter Ebene, GHI 500 W/m² und Albedo 0,2 beträgt der Reflexterm 50 W/m². (UC-0004)

**REQ-PHY-0014 · Schneealbedo**

Bei gemeldeter Schneedecke muss die Engine für den Slot ALBEDO_SNOW verwenden.

**Abnahme** Bei identischer GHI erhöht eine Schneedecke oberhalb des Schwellenwerts den Bodenreflex gegenüber dem unverschneiten Slot. (UC-0004)

**REQ-PHY-0031 · Albedo-Standard**

Ohne konfigurierte Bodenalbedo muss die Engine die Standardalbedo verwenden.

**Abnahme** Die Kurve ohne Site-Albedo gleicht der Kurve mit expliziter Standardalbedo für dasselbe Wetter. (UC-0004)

</details>

Bodenreflex `albedo · GHI · (1 − cos β) / 2` — bei 70–80° Neigung immerhin
~7–8 % der GHI. Ohne Konfiguration gilt `ALBEDO_DEFAULT`; ein site-weites
`albedo` (§7.2) überschreibt es geklemmt. Meldet das Wetterbild eine
**Schneedecke**, gilt für den Slot `ALBEDO_SNOW` (`engine._slot_albedo`).

### §4.7 Intervallmittel-vs.-Instant-Semantik

<a id="req-phy-0026"></a>
**REQ-PHY-0026** · Strahlungswerte beschreiben Intervallmittel, der Sonnenstand gehört zur Slotmitte und die Energie zur Intervalllänge.

[REQ-PHY-0015](requirements/PHY.md#req-phy-0015) [REQ-WTH-0015](requirements/WTH.md#req-wth-0015)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PHY-0015 · Viertelstundenmittel**

Die Integration muss Viertelstundenwetter als Intervallmittel mit Sonnenstand zur Slotmitte verarbeiten.

**Abnahme** Ein bei 10 Uhr beginnender Slot verwendet den Sonnenstand für 10 Uhr 07 Minuten und 30 Sekunden und trägt bei 400 W mittlerer Leistung 100 Wh bei. (UC-0004)

**REQ-WTH-0015 · Endmarkierte Anbieterintervalle**

Ein vom Anbieter am Intervallende markierter Wetterwert muss dem vorangehenden Viertelstundenintervall zugeordnet werden.

**Abnahme** Eine Endmarke um 11 Uhr trägt zur um 10 Uhr beginnenden Recorderstunde bei. (UC-0004)

</details>

Die 15-min-Werte des Anbieters sind **Intervallmittel**; die Engine behandelt
sie konsistent als Mittelwert über den Slot (nicht als Momentanwert am
Slot-Rand). Diese Semantik ist empirisch verifiziert und mit einem klaren Morgen
als Unit-Test festgeschrieben. Der Offline-/In-Process-Backfill (§12) rechnet
**dieselben** Faktoren in derselben Reihenfolge.

## §5 Horizont, Verschattungsgeometrie und Sky-View-Faktor

<a id="req-geo-0014"></a>
**REQ-GEO-0014** · Der Horizont jeder Ebene beeinflusst den Direktstrahl über die Transmission und die diffuse Himmelsstrahlung über den Sichtfaktor.

[REQ-GEO-0001](requirements/GEO.md#req-geo-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0001 · Ebenenbezogener Horizont**

Die Engine muss den für die jeweilige Ebene modellierten Horizont auf ihren Beam- und Diffuspfad anwenden.

**Abnahme** Zwei gleiche Ebenen mit freiem beziehungsweise vollständig opakem Sichtsektor liefern unterhalb der Kante unterschiedliche Direktleistung. (UC-0005)

</details>

### §5.1 Horizontzeile: Feldsemantik und Validierung

<a id="req-geo-0015"></a>
**REQ-GEO-0015** · Horizontzeilen prüfen Winkel, saisonale Werte, ansteigende Profilhöhen und den zulässigen Bereich der effektiven Diffusradianz.

[REQ-CFG-0002](requirements/CFG.md#req-cfg-0002) [REQ-CFG-0003](requirements/CFG.md#req-cfg-0003) [REQ-CFG-0004](requirements/CFG.md#req-cfg-0004) [REQ-CFG-0005](requirements/CFG.md#req-cfg-0005) [REQ-CFG-0006](requirements/CFG.md#req-cfg-0006) [REQ-GEO-0002](requirements/GEO.md#req-geo-0002)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0002 · Saisonpflichtfelder**

Eine saisonale Horizontzeile muss Tau für belaubten und kahlen Zustand angeben.

**Abnahme** Eine Zeile mit seasonal und nur einem der beiden Werte ergibt seasonal_missing_tau. (UC-0005)

**REQ-CFG-0003 · Profilknoten**

Das Höhenprofil muss aus höchstens zwölf streng ansteigenden Höhenstützpunkten an oder unter der Kante bestehen.

**Abnahme** Gleiche aufeinanderfolgende Höhen werden als bad_tau_points und ein Punkt über der Kante als tau_points_above_edge zurückgewiesen. (UC-0005)

**REQ-CFG-0004 · Kahles Höhenprofil**

Ein kahles Höhenprofil muss mit dem belaubten Profil und dessen identischem Höhenraster in einer saisonalen Zeile stehen.

**Abnahme** Eine Änderung nur eines Höhenwerts der kahlen Paare liefert seasonal_points_mismatch. (UC-0005)

**REQ-CFG-0005 · Effektive Diffusradianz**

Die optionale effektive Diffusradianz muss zwischen null und HZ_DIFFUSE_TAU_MAX liegen.

**Abnahme** Der obere Grenzwert 0,8 ist gültig und 0,81 löst bad_diffuse_tau aus. (UC-0005)

**REQ-CFG-0006 · Stabile Horizontserialisierung**

Ungesetzte optionale Horizontfelder müssen beim Serialisieren ausgelassen werden.

**Abnahme** Ein Roundtrip einer Altzeile ohne tau_points oder diffuse_tau reproduziert das ursprüngliche Dict ohne diese Schlüssel. (UC-0005)

**REQ-GEO-0002 · Horizontstützpunkt**

Eine Horizontzeile muss einen Azimutstützpunkt mit Kante und einer auf den Bereich null bis eins begrenzten Transmittanz definieren.

**Abnahme** Im Editor werden Azimut außerhalb 0 bis 360 Grad, Höhe außerhalb 0 bis 90 Grad und Tau außerhalb 0 bis 1 unter den jeweiligen Feldfehlern abgewiesen. (UC-0005)

</details>

Eine Horizontzeile (`planes[].horizon[]`, Feldtabelle in §7.4) beschreibt einen
Azimutstützpunkt der Horizontlinie einer Ebene und die Transmittanz dahinter.
Die Zeilen werden an der Config-Grenze stabil nach Azimut sortiert.

- `azimuth_deg` — Stützpunkt-Azimut, 0…360, Konvention 0 = Nord (§20.1);
  Fehlercode `bad_horizon_azimuth`.
- `elevation_deg` — **die Horizontkante** dieses Azimuts, 0…90;
  `bad_horizon_elevation`. **Über** der Kante gilt immer τ = 1.
- `tau` — statische Transmittanz unterhalb der Kante, 0…1, `bad_tau`. Bei
  saisonalen Zeilen zugleich der belaubte Rückfallwert.
- `seasonal` — Bool. Ist es gesetzt, sind `tau_leafed` **und** `tau_bare`
  Pflicht (`seasonal_missing_tau`); beide 0…1 (`bad_tau`).
- `tau_points` — optionales **Elevationsprofil** τ(Sonnen-Elevation) als
  1…12 Paare `[el, τ]`, `el` **streng steigend** und **≤ `elevation_deg`**
  (`bad_tau_points`, `tau_points_above_edge`); τ ∈ [0,1], **kein Monotoniezwang**
  (reale Kronen sind nicht monoton). Der oberste Knoten wird per Konvention auf
  τ = 1 an der Kante gelegt, damit am Gate-Übergang keine Sprungstelle entsteht.
- `tau_points_bare` — optional, nur zusammen mit `seasonal` **und**
  `tau_points`, gleiche Länge und **identisches el-Raster**
  (`seasonal_points_mismatch`); der kahle Gegenpart, gegen den knotenweise
  geblendet wird.
- `diffuse_tau` — optional, `0 ≤ diffuse_tau ≤ HZ_DIFFUSE_TAU_MAX`
  (`bad_diffuse_tau`). **Achtung: `diffuse_tau` ist KEINE Transmission.** Es ist
  die **effektive Radianz des blockierten Sektors relativ zum offenen Himmel**
  — für eine helle Putzwand ungefähr deren Reflektanz. Wer es als
  „Durchlässigkeit der Wand" liest, missversteht das Feld. Die Obergrenze
  `HZ_DIFFUSE_TAU_MAX` (0,8) ist eine Kaschier-Leitplanke: Werte nahe 1
  („Sektor für Diffus unsichtbar") versteckten den beam-gebundenen Rest, den das
  Feld bewusst nicht abdecken soll.

**Serialisierung nur-wenn-gesetzt.** Ein optionales Feld erscheint in
`to_dict()` nur, wenn der Betreiber es gesetzt hat. Eine Zeile ohne
`tau_points` / `diffuse_tau` verhält sich **byte-identisch** wie vor deren
Einführung — Voraussetzung dafür, dass eine Alt-Config nach einem Upgrade
denselben Config-Fingerprint ergibt (§7.6).

### §5.2 Auswertung: Interpolation, τ(el)-Profil, Laub-Rampe

<a id="req-geo-0016"></a>
**REQ-GEO-0016** · Je Nachbarzeile wird zuerst das saisonale Höhenprofil ausgewertet und danach über den Azimut einschließlich Norddurchgang interpoliert.

[REQ-GEO-0003](requirements/GEO.md#req-geo-0003) [REQ-GEO-0004](requirements/GEO.md#req-geo-0004) [REQ-GEO-0005](requirements/GEO.md#req-geo-0005) [REQ-GEO-0021](requirements/GEO.md#req-geo-0021) [REQ-GEO-0022](requirements/GEO.md#req-geo-0022) [REQ-GEO-0023](requirements/GEO.md#req-geo-0023)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0003 · Interpolierte Horizontkante**

Der Horizont muss die Kantenhöhe zwischen benachbarten Azimutstützpunkten linear einschließlich des Übergangs über 360 Grad interpolieren.

**Abnahme** Zwischen 350 Grad mit 20 Grad Höhe und 10 Grad mit 40 Grad Höhe ergibt sich bei Nord eine Kante von 30 Grad. (UC-0005)

**REQ-GEO-0004 · Höhenprofil vor Azimutinterpolation**

Die zeilenbezogene Transmission muss jeweils bei der konkreten Sonnenhöhe ausgewertet werden, bevor die Werte beider Azimutnachbarn gemischt werden.

**Abnahme** Bei gemischten Profil- und Skalarzeilen entspricht der Wert in der Azimutmitte dem Mittel ihrer einzeln bei derselben Höhe bestimmten Werte. (UC-0005)

**REQ-GEO-0005 · Saisonale Laubrampe**

Saisonale Horizontzeilen müssen die kahlen und belaubten Werte über eine kalenderfeste Kosinusrampe überblenden.

**Abnahme** Der Wert bleibt auf den Sommer- und Winterplateaus konstant und am Rampenmittelpunkt liegt er mittig zwischen den beiden Endwerten. (UC-0005)

**REQ-GEO-0021 · Grenzen der Horizontinterpolation**

Die Horizontauswertung muss eine leere Tabelle als offene Nullgrad-Kante und einen einzigen Stützpunkt als konstante Kante behandeln.

**Abnahme** Eine leere Tabelle liefert Kante null und Tau eins, ein Stützpunkt liefert seine Höhe bei verschiedenen Azimuten. (UC-0005)

**REQ-GEO-0022 · Lineare Höheninterpolation des Profils**

Das Horizonthöhenprofil muss zwischen Knoten linear interpolieren, außerhalb den nächsten Randwert halten und ohne Sonnenhöhe den obersten Knoten verwenden.

**Abnahme** Werte unter, auf, zwischen und über Knoten sowie ohne Angabe einer Sonnenhöhe ergeben die jeweiligen Knoten- oder interpolierten Werte. (UC-0005)

**REQ-GEO-0023 · Skalartransmission ohne Höhenprofil**

Eine Horizontzeile ohne Höhenprofil muss ihren skalaren saisonabhängigen Tau-Wert verwenden, der beim Mischen benachbarter Zeilen auf null bis eins begrenzt wird.

**Abnahme** Die Mitte zwischen 0,2 und 0,8 ergibt 0,5 und unterschiedliche Sonnenhöhen ändern die Skalarauswertung nicht. (UC-0005)

</details>

`core/horizon.py` wertet die Tabelle je Slot aus:

- Die Horizontlinie wird über den Azimut **linear interpoliert**
  (`interp_elevation`). Die Stützstellen dürfen ungleichmäßig verteilt sein.
  Die letzte und die erste sind über 360°/0° benachbart.
- Trägt eine Zeile ein `tau_points`-Profil, wird **je az-Nachbarzeile zuerst
  τ(el) aufgelöst und danach in az interpoliert** („resolve vor interpolate").
  Die Engine reicht `sun_el` durch; fehlt es, gilt der oberste Knoten.
- **Saisonale Laub-Rampe:** bei `seasonal` wird zwischen `tau_bare` und
  `tau_leafed` (bzw. knotenweise zwischen `tau_points_bare` und `tau_points`)
  über den **Day-of-Year** geblendet — eine **Kosinus-Rampe über April und
  November** um die in `const` festgelegten Laub-Anker.
- **Doy-Anker sind kalenderfest (bewusste Näherung).** Die Laub-Anker
  (`FOLIAGE_LEAF_ON_DOY` = 105, `FOLIAGE_LEAF_OFF_DOY` = 315), der
  Halbjahres-Split `SUMMER_SOLSTICE_DOY` (172, §9.1) und der Nenner 365 der
  E0n-Exzentrizität (§4.3) kennen **kein Schaltjahr**: ab dem 29. Februar
  eines Schaltjahres läuft die Jahreszahl um einen Tag versetzt. Gegen die
  ±30-Tage-Rampenbreite und die 5°-/2,5°-Bins ist das unhörbar und wird
  bewusst nicht korrigiert (Näherung im Stil von §17.3). Sommerzeit ist
  hier ohnehin kein Thema — die Binnung folgt der Sonnenzeit (§8).
- **Migrationsregel gegen die abgelöste az-Rampe.** Eine Transmittanzrampe, die
  als τ(az) entlang des Sonnenpfads eines Ankertags kodiert war, ist abgelöst:
  sie driftet strukturell (~0,3°/Tag) und erzeugt im Spätsommer Phantom-Beam in
  der Dämmerung. Eine bestehende Rampe wird **einmalig zu `tau_points`
  migriert und nie monatlich neu verankert**. Ändert sich der Fingerprint, öffnet
  der Reseed (§7.7) die Kovarianz und deckelt n. θ bleibt als Startwert
  erhalten. Erst der ausdrückliche Aufruf von `reset_day_ahead_bias` setzt
  θ auf neutral. Ein LTS-Re-Bootstrap ist optional (`docs/BACKFILL.md`).

### §5.3 Sky-View-Faktor: halbtransparenter Horizont fürs Diffus

<a id="req-geo-0017"></a>
**REQ-GEO-0017** · Der Sichtfaktor integriert positive Einfallsgewichte, ersetzt das Strahlprofil bei gesetztem diffuse_tau und nutzt gleiche Geometrien erneut.

[REQ-GEO-0006](requirements/GEO.md#req-geo-0006) [REQ-GEO-0007](requirements/GEO.md#req-geo-0007) [REQ-GEO-0008](requirements/GEO.md#req-geo-0008) [REQ-GEO-0024](requirements/GEO.md#req-geo-0024) [REQ-GEO-0025](requirements/GEO.md#req-geo-0025) [REQ-PER-0001](requirements/PER.md#req-per-0001) [REQ-PER-0005](requirements/PER.md#req-per-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0006 · Positive Himmelsintegration**

Die SVF-Integration muss je Himmelsrichtung ausschließlich positive projizierte Einfallsgewichte verwenden.

**Abnahme** Erhöht man bei unveränderter Geometrie die Transmission im rückwärtigen Sektor, sinkt der SVF nicht. (UC-0005)

**REQ-GEO-0007 · Profilintegration**

Die SVF-Integration muss die abschnittsweise lineare Höhenprofiltransmission mit der positiv projizierten Himmelsfläche gewichten.

**Abnahme** Für ein asymmetrisches Profil über Nord stimmt der SVF mit einer unabhängig numerisch integrierten positiven Projektion überein. (UC-0005)

**REQ-GEO-0008 · Diffuser Sektorwert**

Ein gesetztes diffuse_tau muss das Beam-Profil der jeweiligen Horizontzeile bei der Diffusberechnung ersetzen.

**Abnahme** Eine bei diffuse_tau unveränderte Änderung des Beam-Profils derselben Zeile ändert ihren Diffusbeitrag nicht. (UC-0005)

**REQ-GEO-0024 · SVF bei offenen und teiltransparenten Horizonten**

Der SVF muss bei vollständiger Durchsicht eins ergeben, bei Abschattung mit der sichtbaren Himmelsfläche sinken und positiv begrenzt bleiben.

**Abnahme** Ein halbtransparenter Horizont ergibt einen Wert zwischen dem opaken und dem offenen Horizont, und ein vollständig opaker Dom liefert einen kleinen positiven Wert. (UC-0005)

**REQ-GEO-0025 · Laubwirkung auf diffuses Licht**

Der SVF muss bei saisonalem Horizont die jahreszeitliche Transmission anwenden und ohne Datum die statische Zeilentransmission nutzen.

**Abnahme** Ein kahler Horizont ergibt bei höherer Transmission einen höheren SVF und fehlendes Datum ergibt denselben SVF wie die statische Zeile. (UC-0005)

**REQ-PER-0001 · SVF-Cache**

Identische Horizontgeometrie und identische Belaubung müssen denselben SVF-Cacheeintrag verwenden.

**Abnahme** Zwei Tage auf demselben Sommerplateau treffen denselben Eintrag und ein Tag mit anderer Transmission auf der Laubrampe nicht. (UC-0005)

**REQ-PER-0005 · Lokale SVF-Integrationsbänder**

Die SVF-Integration muss je Azimutspalte nur die wirksamen Höhenknoten ihrer Nachbarzeilen verarbeiten.

**Abnahme** Ein maximal dichtes Testprofil bleibt innerhalb des aus den lokalen Knoten abgeleiteten Operationsbudgets und stimmt mit unabhängiger Quadratur überein. (UC-0005)

</details>

Die Himmelsintegration verwendet pro Richtung ausschließlich positive
Einfallsgewichte. Rückseitige Richtungen tragen null bei; ein nachträglicher
Clamp der gesamten vorzeichenbehafteten Azimutspalte ist unzulässig.
Mehr Transparenz kann den SVF deshalb nicht reduzieren.

Der isotrope Diffusanteil wird je Ebene mit ihrem **eigenen Sky-View-Faktor**
skaliert. Der Himmel **unterhalb** der Horizontlinie geht dabei
**τ-gewichtet** ein statt als Wand: eine halbtransparente Baumreihe verdunkelt
das Diffus nicht wie eine Hauswand. τ = 1 lässt den SVF unverändert, τ = 0
ergibt die volle opake Reduktion.

Bei Höhenprofilen genügen pro Azimut die wirksamen Profilknoten der beiden
benachbarten Zeilen. Das Integral gewichtet die abschnittsweise lineare
Transmission mit der positiven projizierten Himmelsfläche. Die 360
Azimut-Mittelpunkte bleiben erhalten. Ein explizites `diffuse_tau` ersetzt
für den Diffuspfad das Beam-Profil der jeweiligen Zeile.

Identische Geometrie und identische Belaubung verwenden denselben Cacheeintrag.
Das gilt auch für verschiedene Tage innerhalb der Sommer- und Winterplateaus.
Änderungen während der saisonalen Übergänge bleiben wirksam.

### §5.4 Wirkung auf die Kurve

<a id="req-geo-0018"></a>
**REQ-GEO-0018** · Unter der Horizontkante dämpft τ Beam und Zirkumsolar, während diffuse_tau ausschließlich auf den isotropen Anteil wirkt.

[REQ-GEO-0009](requirements/GEO.md#req-geo-0009) [REQ-GEO-0010](requirements/GEO.md#req-geo-0010)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0009 · Beam unter der Horizontkante**

Die Engine muss Beam und Zirkumsolar unter der interpolierten Kante mit Tau gewichten und oberhalb ungedämpft führen.

**Abnahme** Bei tau 0 bleibt der direkte Anteil knapp unter der Kante null und ist knapp oberhalb positiv. (UC-0005)

**REQ-GEO-0010 · Diffus getrennt vom Beam**

Die Diffuswirkung einer Horizontzeile muss auf den ebeneneigenen SVF beschränkt sein.

**Abnahme** Ein höheres diffuse_tau hebt bei opaker Wand den Iso-Diffus an und ändert den weiterhin blockierten Beam nicht. (UC-0005)

</details>

Steht die Sonne **unter** der interpolierten Horizontlinie eines Azimuts,
werden **Beam + Zirkumsolar × τ** gerechnet; darüber gilt τ = 1. Der
**Iso-Diffus** wird immer mit dem ebenen-eigenen SVF skaliert.
`diffuse_tau` wirkt **ausschließlich** im SVF — der Beam-Pfad bleibt unberührt,
eine opake Wand bleibt für Beam mit τ 0 opak. Die Horizonttabellen liegen
**versioniert im Repo bzw. im Config-Export**, nicht nur in `.storage`.

## §6 Elektrik: Zelltemperatur, Wirkungsgrade, DC→AC-Kette und Clamps

<a id="req-ele-0010"></a>
**REQ-ELE-0010** · Die Engine berechnet DC-Leistung aus Zelltemperatur und Modulwirkungsgrad und begrenzt die AC-Ausgabe je Wechselrichter.

[REQ-ELE-0001](requirements/ELE.md#req-ele-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-ELE-0001 · Elektrische Leistungsberechnung**

Die Engine muss aus der Einstrahlung zunächst DC-Modulleistung und daraus begrenzte AC-Gruppenleistung berechnen.

**Abnahme** Zwei Module mit zusammen 1000 W DC an einer 800-W-Gruppe mit η 0,95 ergeben 800 W AC. (UC-0004)

</details>

### §6.1 Ross-Zelltemperatur

<a id="req-ele-0011"></a>
**REQ-ELE-0011** · Die Ross-Zelltemperatur berücksichtigt den pro Modul wählbaren Montagekoeffizienten.

[REQ-CFG-0007](requirements/CFG.md#req-cfg-0007) [REQ-ELE-0002](requirements/ELE.md#req-ele-0002)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0007 · Modulspezifischer Ross-Wert**

Der Ross-Koeffizient muss pro Ebene im endlichen Bereich 0,005 bis 0,12 konfigurierbar sein.

**Abnahme** Ein höherer gültiger Koeffizient senkt bei gleichem POA die DC-Leistung und ein Wert über 0,12 erzeugt bad_ross_coeff. (UC-0004)

**REQ-ELE-0002 · Ross-Zelltemperatur**

Die Leistung muss über eine Zelltemperatur aus Umgebungstemperatur plus Ross-Koeffizient mal POA mit einem Temperaturkoeffizienten von minus 0,34 Prozent pro Kelvin korrigiert werden.

**Abnahme** Bei 15 Grad Umgebungstemperatur, 500 W/m² POA und Ross-Koeffizient 0,04 beträgt die Zelltemperatur 35 Grad und der Temperaturfaktor gegenüber 25 Grad 0,966. (UC-0004)

</details>

`core/electrical.py` rechnet `Tcell = Tamb + k · POA` und daraus den
Temperaturkoeffizienten **−0,34 %/K** auf die Modulleistung. Der
Ross-Koeffizient `k` ist **je Ebene überschreibbar** (`ross_coeff`, §7.3), weil
ihn die Montage bestimmt: ~0,02 freistehend/gut hinterlüftet bis ~0,056
fassadenparallel/schlecht hinterlüftet. Ohne Angabe gilt `ROSS_COEFF`.
Validierung: endlicher Wert in **[0,005; 0,12]**, sonst `bad_ross_coeff`.

### §6.2 DC-seitiger Systemwirkungsgrad

<a id="req-ele-0012"></a>
**REQ-ELE-0012** · Der DC-Systemwirkungsgrad multipliziert die physikalische Modulleistung einmal.

[REQ-ELE-0003](requirements/ELE.md#req-ele-0003) [REQ-ELE-0021](requirements/ELE.md#req-ele-0021)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-ELE-0003 · DC-Systemwirkungsgrad**

Die DC-Leistung muss linear mit dem konfigurierten ebeneneigenen Wirkungsgrad skaliert werden.

**Abnahme** Sinkt efficiency bei ansonsten gleichen Eingaben von 1 auf 0,8, beträgt die DC-Leistung 80 Prozent des Ausgangswerts. (UC-0004)

**REQ-ELE-0021 · Leistungszuwachs mit Einstrahlung**

Die DC-Leistung muss bei konstanter Zelltemperatur mit zunehmender Einstrahlung zunehmen.

**Abnahme** Bei gleichen elektrischen Parametern steigt die positive DC-Leistung zwischen zwei positiven POA-Werten. (UC-0004)

</details>

Je Ebene ein `efficiency`-Faktor (§7.3, Default `DEFAULT_EFFICIENCY`) auf die
DC-Leistung — Verkabelung, Mismatch, Verschmutzung.

### §6.3 DC→AC-Kette

<a id="req-ele-0013"></a>
**REQ-ELE-0013** · Nach dem nominellen DC-Clip wird AC aus dem tatsächlich servierten DC mit dem wirksamen Gruppenwirkungsgrad und der AC-Grenze gebildet.

[REQ-ELE-0004](requirements/ELE.md#req-ele-0004) [REQ-ELE-0005](requirements/ELE.md#req-ele-0005) [REQ-ELE-0016](requirements/ELE.md#req-ele-0016) [REQ-ELE-0017](requirements/ELE.md#req-ele-0017) [REQ-ELE-0023](requirements/ELE.md#req-ele-0023)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-ELE-0004 · Gruppenwirkungsgrad**

Die AC-Gruppenleistung muss sich aus dem Gruppenwirkungsgrad mal korrigierter DC-Gruppensumme begrenzt durch ac_limit_w ergeben.

**Abnahme** Eine Gruppe mit 500 W korrigiertem DC, η 0,96 und 800 W Grenze meldet 480 W AC. (UC-0004)

**REQ-ELE-0005 · Physikalischer DC-Clip-Punkt**

Die DC-Gruppengrenze muss bei ac_limit_w geteilt durch den Wechselrichterwirkungsgrad liegen.

**Abnahme** Eine überlastete Gruppe mit 800 W AC-Limit und η 0,95 bleibt DC bei 800 geteilt durch 0,95 W. (UC-0004)

**REQ-ELE-0016 · Begrenzter Wechselrichterwirkungsgrad**

Die AC-Umrechnung muss einen Gruppenwirkungsgrad außerhalb des zulässigen Intervalls an der jeweiligen Intervallgrenze einsetzen.

**Abnahme** Bei einem zu hohen beziehungsweise zu niedrigen Wirkungsgrad ergibt sich unterhalb des Clippings die DC-Leistung multipliziert mit der oberen beziehungsweise unteren Wirkungsgradgrenze. (UC-0004)

**REQ-ELE-0017 · Konfigurierter Wechselrichterwirkungsgrad**

Die AC-Umrechnung muss explizite Gruppenwirkungsgrade verwenden und für nicht konfigurierte Gruppen und freie Module den Standardwirkungsgrad nutzen.

**Abnahme** Gleiche DC-Leistungen in Gruppen mit unterschiedlichen Wirkungsgraden führen zu passenden getrennten AC-Werten und ein freies Modul nutzt den Standardwirkungsgrad. (UC-0004)

**REQ-ELE-0023 · Gelernter Wirkungsgrad im AC-Pfad**

Die Engine muss einen übergebenen gültigen gelernten Wirkungsgrad anstelle des Konfigurationswerts in der AC-Umrechnung für Gruppen und freie Module verwenden.

**Abnahme** Ein gelernter Wirkungsgrad skaliert ohne Clipping sowohl die korrigierte AC-Leistung als auch deren Vorkappungsdiagnose. (UC-0004)

</details>

Die Engine rechnet und **lernt DC**. Die ausgelieferte AC-Kurve entsteht daraus
je Wechselrichter-Gruppe aus dem Mikro-Wechselrichter-Wirkungsgrad η_inv und
dem AC-Clamp (`electrical.clamp_groups_ac`):

```
AC_Gruppe = min(η_inv · Σ_Ports DC_served, ac_limit_w)
```

Der **DC-Clip-Punkt** liegt entsprechend bei `ac_limit_w / η_inv` — dort clippen
die Ports wirklich, weil der Mikro-Wechselrichter AC-seitig deckelt und den MPP
zurückdrückt.

### §6.4 AC-Clamp je Gruppe und Re-Clamp als letzte Stufe

<a id="req-ele-0014"></a>
**REQ-ELE-0014** · Korrekturen durchlaufen eine zweite anteilige Gruppenbegrenzung und auch die Bänder beachten die Leistungsgrenzen.

[REQ-ELE-0006](requirements/ELE.md#req-ele-0006) [REQ-ELE-0007](requirements/ELE.md#req-ele-0007) [REQ-ELE-0008](requirements/ELE.md#req-ele-0008) [REQ-ELE-0018](requirements/ELE.md#req-ele-0018) [REQ-ELE-0019](requirements/ELE.md#req-ele-0019) [REQ-ELE-0020](requirements/ELE.md#req-ele-0020) [REQ-ELE-0022](requirements/ELE.md#req-ele-0022) [REQ-ELE-0024](requirements/ELE.md#req-ele-0024) [REQ-UNC-0001](requirements/UNC.md#req-unc-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-ELE-0006 · Proportionale Clamp-Verteilung**

Die auf das Gruppenlimit gekappte Leistung muss proportional zu den unkorrigierten Anteilen am jeweiligen Clamp-Eingang auf die beteiligten Ebenen entfallen.

**Abnahme** Bei 430 W je Eingang erhält jeder Ausgang die Hälfte der DC-Grenze. Bei 600 W und 300 W bleibt das Verhältnis zwei zu eins erhalten. (UC-0004)

**REQ-ELE-0007 · Letzter DC-Clamp**

Die korrigierte DC-Leistung muss nach Day-ahead-Bias und Intraday-Skalar erneut gegen den physischen Clip-Punkt geprüft werden.

**Abnahme** Ein Hochkorrekturfaktor erzeugt oberhalb einer ausgelasteten Gruppengrenze weder zusätzlichen DC-Ausgang noch AC-Ausgang. (UC-0004)

**REQ-ELE-0008 · Freie Module**

Ebenen ohne Wechselrichtergruppe müssen beide DC-Clamps ohne Deckel passieren.

**Abnahme** Ein freies Modul behält seine korrigierten Watt auch neben einer bereits voll ausgelasteten Gruppe. (UC-0004)

**REQ-ELE-0018 · Clamp nur bei Überschreitung**

Der Gruppen-Clamp muss Gruppen an oder unter der DC-Grenze unverändert lassen.

**Abnahme** Eine Gruppe unter oder genau auf ihrem DC-Clip-Punkt behält jeden Modulwert einschließlich null. (UC-0004)

**REQ-ELE-0019 · Unvollständige Clamp-Gruppen**

Der Gruppen-Clamp muss fehlende Modulmitglieder überspringen und darf keine zusätzlichen Moduleinträge erzeugen.

**Abnahme** Eine leere Gruppe ändert die Kurve nicht und ein fehlendes Mitglied wird nicht als Ausgangswert erfunden. (UC-0004)

**REQ-ELE-0020 · Robuste isolierte Gruppenbegrenzung**

Die Gruppenbegrenzung muss bei gültiger Eingabe endliche Werte zurückgeben und unabhängige Ausgangswerte berechnen.

**Abnahme** Ein überlastetes Watt-Mapping mit endlichen Eingaben ergibt endliche Ausgaben, und der Clamp lässt die übergebenen Werte unverändert. (UC-0004)

**REQ-ELE-0022 · AC-Leistung vor letzter Begrenzung**

Die Engine muss korrigierte AC-Leistung vor und nach der letzten Gruppenbegrenzung auf derselben Slotachse ausgeben.

**Abnahme** Ohne Clipping sind beide Werte gleich, beim Clipping ist der Vorkappungswert größer als die ausgegebene Gruppenleistung. (UC-0004)

**REQ-ELE-0024 · Korrektur auf begrenzter Basis**

Die Leistungskorrektur muss ihren Slotfaktor auf die bereits erstmals gruppenbegrenzte DC-Kurve anwenden.

**Abnahme** Ein Faktor 0,8 reduziert eine zuvor gekappte DC-Leistung auf 80 Prozent des physischen Clip-Punkts. (UC-0004)

**REQ-UNC-0001 · Bandobergrenze**

Die Quantilbänder müssen der aus der letzten DC-Grenze abgeleiteten Slot-Obergrenze folgen.

**Abnahme** Ein aus Fehlerresiduen zu hoch berechnetes P90 überschreitet das AC-Gruppenlimit nicht. (UC-0004)

</details>

Der AC-Clamp wirkt je konfigurierter Wechselrichter-Gruppe (`ac_limit_w`, §7.5)
auf die Gruppensumme; das Ergebnis wird proportional auf die Ebenen
zurückverteilt, damit die je Ebene gemeldete Leistung konsistent bleibt.

**Re-Clamp (verbindlich):** Intraday-Skalar und Day-ahead-Bias laufen als
**letzte DC-Stufe erneut** durch `clamp_groups`; die Quantilbänder werden gegen
dieselbe daraus abgeleitete Slot-Obergrenze gedeckelt. Eine Hochkorrektur
(Faktor > 1) kann die ausgelieferte DC-Kurve damit nie über den physischen
DC-Clip-Punkt `ac_limit_w / eta_inv` heben; die AC-Kurve bleibt zugleich bei
`ac_limit_w`. Ebenen ohne Gruppe haben keine konfigurierte Obergrenze und
passieren beide DC-Clamps unverändert; ihre korrigierten Watt gehen als
ceiling-freier Anteil in die Slot-Obergrenze der Bänder ein (§11.2).

### §6.5 Trennung DC-intern / AC-Ausgang

<a id="req-ele-0015"></a>
**REQ-ELE-0015** · Hauptsensoren liefern AC, während DC als eigene Mess-, Lern- und Diagnosebasis erhalten bleibt.

[REQ-DIA-0001](requirements/DIA.md#req-dia-0001) [REQ-ELE-0009](requirements/ELE.md#req-ele-0009) [REQ-UI-0001](requirements/UI.md#req-ui-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0001 · DC-Diagnosesensoren**

Die DC-Diagnosesensoren müssen die DC-Prognose getrennt sichtbar machen.

**Abnahme** Der DC-Leistungssensor meldet im Test mit abweichenden DC- und AC-Payloadwerten den DC-Payloadwert. (UC-0004)

**REQ-ELE-0009 · DC-Lernbasis**

Die Lernschichten und die Bewertungsgrundlage müssen DC-Prognose und gemessene DC-Leistung vergleichen.

**Abnahme** Eine reine AC-Wirkungsgradänderung bei ungeclippter DC-Leistung ändert das DC-Lernsignal nicht. (UC-0004)

**REQ-UI-0001 · AC-Hauptsensoren**

Die Hauptsensoren für Leistungs- und Energieprognose müssen AC-Werte melden.

**Abnahme** Korrigierte 500 W DC bei η 0,96 ergeben 480 W im Haupt-Leistungssensor. (UC-0004)

</details>

- **DC ist Lern- und Bewertungsgrundwahrheit:** Lernschichten (§9),
  Skill-Scoreboard (§15) rechnen auf der DC-Kurve, gemessen gegen
  `measured_dc_power_total` (§14.3).
- **AC ist der betreiberseitige Standard:** die Haupt-Sensoren
  (`energy_production_today/_tomorrow/_d2`, `power_production_now`, die
  P10/P90-Bänder) melden AC (§14.1).
- Das DC-Modell bleibt als `*_dc`-Diagnose sichtbar (§14.2), damit die
  Grundwahrheit nachvollziehbar bleibt.

## §7 Konfiguration: `site`-Schema, Validierung, Fingerprint und Auslieferungs-Default

<a id="req-cfg-0046"></a>
**REQ-CFG-0046** · Setup und Rekonfiguration prüfen Standort, Module, Horizonte und Wechselrichter und unterscheiden Modell- von Anzeigeänderungen.

[REQ-CFG-0008](requirements/CFG.md#req-cfg-0008)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0008 · Öffentliches Site-Schema**

Der öffentliche Standorteditor muss ein strukturiertes Site-Objekt mit Ebenen und Wechselrichtergruppen prüfen.

**Abnahme** Ein im Editor unbekannter Ebenenschlüssel wird verworfen und die Anzeige nennt seinen verschachtelten Feldpfad. (UC-0001)

</details>

Die Generik-Zusage aus §2 ist nur so verbindlich wie die Feldnamen, in denen
sie sich ausdrückt. Dieser Abschnitt benennt die **öffentliche
Konfigurationsoberfläche**: die Schlüssel, die im Config-Entry persistiert
werden, im Objekt-Editor der HA-UI von Hand editierbar sind und teils in den
Config-Fingerprint (§7.7) eingehen. Die Bereichsprüfungen und ihre Fehlercodes
(Übersetzungsschlüssel der Config-Flow-Feldfehler) liegen HA-frei in
`_site_validation.py` (`validate_site`), die Typen in `core/types.py`
(`SiteConfig`, `PlaneConfig`, `HorizonRow`, `InverterGroup`).

### §7.1 Entry-Ebene

<a id="req-cfg-0047"></a>
**REQ-CFG-0047** · Geführter und erweiterter Einstieg erstellen denselben Standortdatensatz, strukturelle Änderungen bleiben in entry.data.

[REQ-CFG-0009](requirements/CFG.md#req-cfg-0009) [REQ-CFG-0010](requirements/CFG.md#req-cfg-0010) [REQ-CFG-0011](requirements/CFG.md#req-cfg-0011) [REQ-CFG-0012](requirements/CFG.md#req-cfg-0012) [REQ-CFG-0013](requirements/CFG.md#req-cfg-0013) [REQ-CFG-0014](requirements/CFG.md#req-cfg-0014) [REQ-CFG-0015](requirements/CFG.md#req-cfg-0015) [REQ-CFG-0056](requirements/CFG.md#req-cfg-0056) [REQ-UX-0001](requirements/UX.md#req-ux-0001) [REQ-UX-0002](requirements/UX.md#req-ux-0002) [REQ-UX-0003](requirements/UX.md#req-ux-0003) [REQ-UX-0004](requirements/UX.md#req-ux-0004) [REQ-UX-0005](requirements/UX.md#req-ux-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0009 · Einheitlicher Konfigurationsentwurf**

Prüfung und Übernahme müssen denselben Standortentwurf verwenden.

**Abnahme** Nach einem korrigierbaren Fehler sind zuvor eingegebene und absichtlich geleerte optionale Werte weiterhin im Formular vorhanden. (UC-0001)

**REQ-CFG-0010 · Typprüfung vor Konvertierung**

Der Editor muss Rohwerte vor der Konvertierung mit ihrem verschachtelten Pfad prüfen.

**Abnahme** Ein Wahrheitswert im Zahlenfeld des ersten Moduls wird unter Pfad planes[0].wp beanstandet. (UC-0001)

**REQ-CFG-0011 · Eindeutiger Anlagenname**

Ein Anlagenname muss nach Entfernen äußerer Leerzeichen und casefold eindeutig sein.

**Abnahme** Eine Eingabe mit unterschiedlicher Großschreibung und zusätzlichen Randabständen wird bereits im geführten Einstieg als Konflikt erkannt. (UC-0001)

**REQ-CFG-0012 · Koordinaten im Site-Objekt**

Der Config-Flow muss Entry-Koordinaten in das Site-Objekt spiegeln.

**Abnahme** Nach Eingabe neuer Entry-Koordinaten besitzen Entry und Site dieselben Werte. (UC-0001)

**REQ-CFG-0013 · Neuvorgaben**

Neue Installationen müssen eine offene ungemessene 400-Wp-Ebene bei 180 Grad Azimut und 30 Grad Neigung mit einer 800-W-Gruppe und HA-Koordinaten anbieten.

**Abnahme** Die erweiterte Ersteinrichtung erhält diese Vorbelegung und ein bestehender Entry behält seine eigenen Werte. (UC-0001)

**REQ-CFG-0014 · Strukturelle Speicherung**

Der Rekonfigurationsdialog muss zusammengeführte strukturelle Daten in entry.data schreiben und veraltete strukturelle Kopien im selben Update aus den Optionen entfernen.

**Abnahme** Nach Rekonfiguration bleiben alter Name und ein unbekannter Entry-Schlüssel erhalten, während ein durch options bisher verschattetes Site-Objekt allein in data steht. (UC-0001)

**REQ-CFG-0015 · Laufzeitoptionen**

Die Entry-Optionen müssen auf die vorgesehenen Laufzeitschalter beschränkt bleiben.

**Abnahme** Ein über den Options-Dialog gespeicherter Lernschalter landet in options und Menüfelder für Standort oder Modulgeometrie fehlen. (UC-0001)

**REQ-CFG-0056 · Entfernte Optionsschlüssel**

Das Speichern aktueller Optionen muss den veralteten Schlüssel comparison_sensors entfernen.

**Abnahme** Ein Altwert für comparison_sensors wird im Options-Editor nicht fortgeschrieben. (UC-0001)

**REQ-UX-0001 · Geführter Abschluss**

Die geführte Einrichtung darf einen Entry erst beim Absenden der Übersichtsseite anlegen.

**Abnahme** Das Hinzufügen mehrerer Module samt Gruppen lässt den Entry bis zur Bestätigung unverändert und die Übersicht zeigt alle Quellen und Gruppenzuordnungen. (UC-0001)

**REQ-UX-0002 · Geführte Modulbearbeitung**

Der geführte Entwurf muss einzelne Module unabhängig von den übrigen bearbeiten und entfernen lassen.

**Abnahme** Das Bearbeiten des dritten von acht Modulen lässt die sieben anderen Module unverändert. (UC-0001)

**REQ-UX-0003 · Gemeinsame Gruppenfelder**

Der geführte Entwurf muss AC-Grenze und Wirkungsgrad gruppenweit aus einer gemeinsamen Eingabe übernehmen.

**Abnahme** Zwei derselben Gruppe zugeordnete Module verwenden denselben Grenzwert und ohne Wirkungsgradeingabe gilt für beide 0,965. (UC-0001)

**REQ-UX-0004 · Wechsel zum Standorteditor**

Die geführte Übersicht muss den Übergang in den erweiterten Editor mit dem vollständigen Entwurf ermöglichen.

**Abnahme** Nach dem Wechsel bleiben Anlagenname, Standort, Messbindungen, Module und Gruppen für die Bearbeitung erhalten. (UC-0001)

**REQ-UX-0005 · Intervallvorschau**

Geänderte Abruf- und Neuberechnungsintervalle müssen als Alt- und Neuwert in Sekunden angezeigt werden.

**Abnahme** Ein reiner Intervallwechsel zeigt beide Sekundenwerte und meldet keinen Wechsel der Lernbasis. (UC-0001)

</details>

Der Editor prüft verschachtelte Rohwerte vor der Konvertierung. Insbesondere
erfordern Modul- und Gruppennamen Text mit Inhalt, Leistungsquellen eine
gültige Sensor-ID und Zahlenfelder echte Zahlen. Unbekannte oder ungültige
Felder werden mit dem betroffenen Pfad angezeigt. Die Indizes beginnen
bei null. Texte und Wahrheitswerte gelten auch bei möglicher Umwandlung
nicht als Zahlen. Für AC-Quelle, Vorzeichen, Albedo und Beam-Gain sind
die separaten Felder maßgeblich. Bei Korrekturen bleiben
Formularwerte einschließlich bewusst geleerter optionaler Felder erhalten.
Prüfung und Speicherung verwenden denselben Entwurf. Das Laden vorhandener
Installationen behält seinen gesonderten Kompatibilitätspfad.

Auf Entry-Ebene stehen `name`, `latitude`, `longitude`,
`fetch_interval_seconds`, `recompute_interval_seconds` und das Objekt `site`.
`latitude`/`longitude` werden zusätzlich **in** das `site`-Objekt gespiegelt,
denn Fetcher und Sonnenstand lesen ausschließlich die site-eigenen Koordinaten.

Anlagennamen werden ohne äußere Leerzeichen und mit `casefold()` verglichen.
Der geführte Dialog prüft bestehende Namen bereits vor dem ersten Panel.
Bei einem Konflikt beim Anlegen öffnet sich der erweiterte Editor mit dem
vollständigen Entwurf und einem korrigierbaren Fehler am Namensfeld.

Die Ersteinrichtung bietet **geführt** und **erweiterter Standorteditor** an.
Der geführte Weg sammelt zuerst Anlagenname, HA-vorbelegten Standort und
optional AC-Sensor mit Vorzeichen,
danach beliebig wiederholt Panelname, Azimut, Neigung, Wp, optionale DC-Quelle,
Wechselrichtergruppe, deren AC-Grenze und Wirkungsgrad. Bestehende
Gruppen sind auswählbar. Grenze und Wirkungsgrad gelten für alle zugeordneten
Module. Fehlt der optionale Wirkungsgrad, gilt 0,965. Die Übersicht zeigt
auch Zuordnung und Quelle. Einzelne Module lassen sich vor der Erstellung
korrigieren oder entfernen, ohne die übrigen Angaben neu einzugeben.
Eingaben werden gegen dieselbe Site-/Messquellenvalidierung wie der erweiterte
Editor geprüft. Ein Fehler verändert den bisherigen Entwurf nicht. Die
abschließende Übersicht zeigt Panels und Gruppen; erst ihr Absenden erzeugt
den Entry. Alternativ öffnet sie den erweiterten Editor mit erhaltenem Entwurf,
etwa für Horizontzeilen oder einen Energiezähler. Keine Subentries oder neuen
Persistenzformate werden eingeführt.

Neuvorgaben sind eine offene ungemessene 400-Wp-Ebene (180°/30°), eine
800-W-Wechselrichtergruppe und HA-Koordinaten. Im geführten Weg werden die
tatsächlichen Werte abgefragt. Offener Himmel ist ein Startprior, kein Nachweis
fehlender Wände/Bäume. Bestehende Entries werden durch neue Vorgaben nicht verändert.

Die Vorschau nennt für geänderte Abruf- und Neuberechnungsintervalle jeweils
den bisherigen und neuen Wert in Sekunden. Intervalle allein ändern weder
das Modell noch den Lernzustand.

Der Rekonfigurationsdialog speichert strukturelle Änderungen in `entry.data`.
Dabei bleiben der bestehende Name und unbekannte Entry-Felder erhalten; veraltete
strukturelle Kopien werden im selben Update aus `entry.options` entfernt.
`async_update_entry` erhält die vollständig zusammengeführten `data`, keine
`data_updates`. Genau der Update-Listener übernimmt das anschließende Neuladen.

Die **Laufzeitschalter** für Lernschichten (§9), die optionale Begrenzung
nächtlicher Lernschritte (§9.5), Quantile (§11.2) und Ensemble-Bänder
(§11.3) liegen in `entry.options`. Strukturelle Felder dort würden die
Angaben in `entry.data` dauerhaft überdecken.

**Entry-Migration (Feststellung).** Die Integration implementiert aktuell
**kein** `async_migrate_entry` — das Entry-Schema (`version = 1`) hat seit
Einführung keine Migration gebraucht: Alt-Configs laden unverändert, weil
optionale Felder nur-wenn-gesetzt serialisiert werden (§7.6) und
`SiteConfig.from_dict` fehlende Felder mit Defaults klemmt. Der Anker für eine
künftige Entry-Form-Migration ist `async_migrate_entry`; die **Store**-Migration
läuft davon getrennt über die innere `schema_version` (§16.1).

### §7.2 Site-Ebene (`site`)

<a id="req-cfg-0048"></a>
**REQ-CFG-0048** · Der Standort enthält Koordinaten und Module, optionale Strahlungsparameter und eine getrennt validierte AC-Messquelle.

[REQ-CFG-0016](requirements/CFG.md#req-cfg-0016) [REQ-CFG-0017](requirements/CFG.md#req-cfg-0017) [REQ-CFG-0018](requirements/CFG.md#req-cfg-0018) [REQ-CFG-0019](requirements/CFG.md#req-cfg-0019) [REQ-CFG-0020](requirements/CFG.md#req-cfg-0020)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0016 · Site-Ebenenzahl**

Das Site-Schema muss eine bis acht Modulebenen zulassen.

**Abnahme** Ein Site-Objekt mit acht Ebenen wird angenommen und Objekte mit null beziehungsweise neun Ebenen erhalten no_planes beziehungsweise too_many_planes. (UC-0001)

**REQ-CFG-0017 · AC-Messquelle**

Die Site darf einen optionalen Gesamt-AC-Sensor mit einmaliger Vorzeichenumkehr an der Lesegrenze konfigurieren.

**Abnahme** Ein mit Umkehr konfigurierter Sensorwert minus 400 W wird als plus 400 W gelesen und eine leere Sensor-ID bleibt unkonfiguriert. (UC-0001)

**REQ-CFG-0018 · Leistungsquellen-Metadaten**

Der Config-Flow muss explizite Sensor-Metadaten für Leistung in W oder kW mit Geräteklasse power und Zustandsklasse measurement prüfen.

**Abnahme** Eine explizit mit Wh ausgezeichnete Quelle wird abgelehnt und eine Quelle ohne Angabe bleibt hinsichtlich der Metadaten unbekannt. (UC-0001)

**REQ-CFG-0019 · Optionale Bodenalbedo**

Die optionale Site-Albedo muss beim Laden auf ihren konfigurierten Wertebereich geklemmt werden.

**Abnahme** Ein gespeicherter Wert oberhalb SITE_ALBEDO_MAX lädt als SITE_ALBEDO_MAX und ein fehlender Wert verwendet ALBEDO_DEFAULT. (UC-0001)

**REQ-CFG-0020 · Optionale Beam-Skalierung**

Der optionale bifaziale Site-Faktor muss beim Laden auf den Bereich 1,0 bis 1,3 geklemmt werden.

**Abnahme** Ein alter gespeicherter Wert 1,6 lädt als 1,3 und ohne Feld wird Beam mit eins skaliert. (UC-0001)

</details>

| Feld | Bedeutung | Bereich / Default | Fingerprint |
|---|---|---|---|
| `latitude`, `longitude` | Standort für Fetch + Sonnenstand | Pflicht | **ja** (die gesamte Sonnengeometrie hängt daran; zusätzlich Site-Signatur des Bootstrap-Imports, §12.5) |
| `planes` | Liste der Modulebenen (≥ 1, ≤ `SITE_MAX_PLANES` = 8) | `no_planes`, `too_many_planes` | — |
| `groups` | Liste der Wechselrichter-Gruppen | darf leer sein | — |
| `ac_actual_entity` | Entity-ID des **Gesamt**-AC-Zählers hinter allen Wechselrichtern (η-Kalibrierung, §9.6) | optional; leer ⇒ nicht konfiguriert | nein |
| `ac_actual_invert` | negiert diesen Zähler einmalig an der Lesegrenze | optional, Default `false` | nein |
| `albedo` | Bodenalbedo des Reflexterms (§4.6) | optional, geklemmt `[SITE_ALBEDO_MIN, SITE_ALBEDO_MAX]`; ungesetzt ⇒ `ALBEDO_DEFAULT`; Schnee überschreibt mit `ALBEDO_SNOW` | **ja** |
| `bifacial_beam_gain` | Faktor auf **nur** Beam + Zirkumsolar (§4.5) | optional, geklemmt `[SITE_BEAM_GAIN_MIN, SITE_BEAM_GAIN_MAX]`; ungesetzt ⇒ `BEAM_GAIN_DEFAULT` (Identität) | **ja** |

Messquellenvalidierung im Config Flow: explizite Einheiten müssen W/kW,
`device_class` (wenn gesetzt) `power` und `state_class` (wenn gesetzt)
`measurement` sein. Eine DC-Modulquelle darf nicht zugleich der AC-Anlagenzähler
sein. Fehlende Metadaten sind unbekannt; sie beweisen weder falsche Einheiten
noch verfügbare Recorderhistorie. Die Recorderpfade fordern Leistungswerte
kanonisch in W an.

### §7.3 Ebene (`planes[]`)

<a id="req-cfg-0049"></a>
**REQ-CFG-0049** · Stabile Modul-IDs behalten ihre Lernzuordnung, Anzeigenamen bleiben eindeutig und DC-Messquellen dürfen nicht doppelt zählen.

[REQ-CFG-0021](requirements/CFG.md#req-cfg-0021) [REQ-CFG-0022](requirements/CFG.md#req-cfg-0022) [REQ-CFG-0023](requirements/CFG.md#req-cfg-0023) [REQ-CFG-0024](requirements/CFG.md#req-cfg-0024) [REQ-CFG-0025](requirements/CFG.md#req-cfg-0025) [REQ-CFG-0026](requirements/CFG.md#req-cfg-0026) [REQ-CFG-0027](requirements/CFG.md#req-cfg-0027) [REQ-LRN-0001](requirements/LRN.md#req-lrn-0001) [REQ-UI-0002](requirements/UI.md#req-ui-0002)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0021 · Stabile Modulidentität**

Die Modul-ID name muss als dauerhaft eindeutiger Schlüssel für Lernkanäle, Gruppen, Archive und Modulparameter dienen.

**Abnahme** Die Änderung von name erscheint in der Vorschau als Entfernen der alten und Hinzufügen einer neuen Identität. (UC-0001)

**REQ-CFG-0022 · Anzeigename**

Der effektive Modulname muss eindeutig sein und aus 1 bis 100 Zeichen ohne Unicode-Steuerzeichen der Kategorie Cc bestehen.

**Abnahme** Ein Anzeigename, der mit dem Namensrückfall eines anderen Moduls kollidiert, führt zu duplicate_display_name. (UC-0001)

**REQ-CFG-0023 · Eindeutige DC-Messbindung**

Eine normalisierte DC-Sensor-ID darf innerhalb einer Anlage nur einer Ebene und keinem Gesamt-AC-Zähler zugeordnet sein.

**Abnahme** Zwei Einträge derselben ID mit unterschiedlichen Randabständen oder Großschreibung lösen einen Bindungskonflikt aus. (UC-0001)

**REQ-CFG-0024 · Modulgeometrie**

Der Editor muss Azimut von null bis 360 Grad und Neigung von null bis 90 Grad zulassen.

**Abnahme** Ein negativer Azimut erzeugt bad_azimuth und eine Neigung von 91 Grad erzeugt bad_tilt. (UC-0001)

**REQ-CFG-0025 · Modulnennleistung**

Die STC-Nennleistung muss endlich und größer als null sein.

**Abnahme** Ein Modul mit null Watt wird mit bad_wp abgelehnt. (UC-0001)

**REQ-CFG-0026 · Modulwirkungsgrad**

Der DC-Wirkungsgrad muss zwischen null und eins liegen.

**Abnahme** Ein Wert 1,01 führt im Editor zu bad_efficiency. (UC-0001)

**REQ-CFG-0027 · Verschattungspool-Feld**

Der Editor muss die Anzahl unterschiedlicher Verschattungspools einer Anlage begrenzen.

**Abnahme** Sind mehr als SITE_MAX_SHADE_GROUPS konfiguriert, liefert die Mengenprüfung too_many_shade_groups. (UC-0001)

**REQ-LRN-0001 · Mehrdeutige Altbindung**

Eine mehrdeutige alte Messbindung muss die betroffenen Messungen für Lernen und Bewertung sperren.

**Abnahme** Beim Laden eines vorhandenen Bindungskonflikts meldet ein Repair-Issue den betroffenen Entry, die Prognose bleibt verfügbar und der gespeicherte Lernstand bleibt erhalten. (UC-0001)

**REQ-UI-0002 · Auswahl nach Identität**

Die Modulwahl muss den Anzeigenamen zeigen und die stabile Modul-ID für die Wiederherstellung speichern.

**Abnahme** Nach Umbenennen der Anzeige und Reload bleibt dasselbe Modul ausgewählt. (UC-0001)

</details>

Ein `actual_entity` darf bei der Konfigurationsvalidierung nur einer Ebene
zugeordnet sein. Geteilte Summensensoren werden nicht implizit auf Module
verteilt und nicht doppelt gezählt (`duplicate_actual_entity`). Die
Prüfung gilt je Anlage mit kleingeschriebenen HA-IDs ohne umgebende
Leerzeichen und schließt die Wiederverwendung einer DC-Quelle für AC aus.
Bei mehrdeutigen Altbindungen weist eine Reparaturmeldung auf die betroffene
Anlage hin. Die Prognose läuft weiter. Die betroffenen Messungen sind bis
zur Korrektur für Lernen und Bewertung gesperrt. Der vorhandene Lernstand
bleibt erhalten.

| Feld | Bedeutung | Bereich / Default | Fingerprint |
|---|---|---|---|
| `name` | stabile Modul-ID (historischer Schlüssel), eindeutig; zugleich Default-Shademap-Kanal | `plane_no_name`, `plane_dup_name` | **ja** |
| `display_name` | optionaler, editierbarer Anzeigename; ungesetzt ⇒ `name` | eindeutig unter allen effektiven Modulnamen; 1–100 Zeichen ohne Unicode-Steuerzeichen (Cc) auch für den Rückfall auf `name`. Längere stabile IDs benötigen einen kurzen Anzeigenamen im Editor, `bad_display_name`, `duplicate_display_name` | nein |
| `azimuth_deg` | Ebenenazimut, **0 = Nord im Uhrzeigersinn** (§20.1) | 0…360, `bad_azimuth` | **ja** |
| `tilt_deg` | Neigung gegen die Horizontale, 90 = senkrecht (§20.2) | 0…90, `bad_tilt` | **ja** |
| `wp` | STC-Peakleistung des Moduls (W) | endlich und > 0, `bad_wp` | **ja** |
| `efficiency` | DC-seitiger Systemwirkungsgrad (§6.2) | 0…1, Default `DEFAULT_EFFICIENCY`, `bad_efficiency` | **ja** |
| `horizon` | Horizontzeilen dieser Ebene (§5, §7.4) | stabil nach Azimut sortiert | **ja** (zeilenweise) |
| `actual_entity` | Entity-ID der gemessenen **DC**-Leistung dieses Kanals | optional | nein |
| `shade_group` | poolt den langsamen Lerner: gleiche Gruppe ⇒ **ein** Verschattungs-Pool (§9.2) | optional; leer ⇒ `shade_group_empty`; Namenskollision ⇒ `shade_group_collision`; > `SITE_MAX_SHADE_GROUPS` (8) verschiedene Gruppen ⇒ `too_many_shade_groups` | **ja** (ändert die Slow-only-Kurve und damit die Trainingsbasis von θ) |
| `ross_coeff` | montageabhängiger Ross-Koeffizient (§6.1) | optional, `[0,005; 0,12]`, `bad_ross_coeff`; ungesetzt ⇒ `ROSS_COEFF` | **ja** |

`name` bleibt die bestehende Identität für Gruppenmitgliedschaft, Lernkanäle,
Archive und Modulparameter von Aktionen. Zum Umbenennen nur `display_name`
ändern; `PlaneConfig.label` liefert den effektiven Anzeigenamen. Ein Wechsel
von `name` ist weiterhin explizites Entfernen/Hinzufügen in der Vorschau.
Alt-Konfigurationen bekommen kein neues Feld und keine Schlüsselmigration;
Fingerprint, Bootstrap-Signatur und gelernte Daten bleiben unverändert.
Die gemessenen Modulquellen und die Shade-Modulauswahl zeigen Anzeigenamen.
Die Auswahl speichert zusätzlich `module_id`, sodass ein Reload nach einer
Anzeigenamenänderung dieselbe Ebene wieder auswählt; alte Auswahlzustände ohne
Attribut können weiterhin über ihre ID geladen werden. `get_shade_profile`
behält `module` als ID und ergänzt `display_name` als Bezeichnung.

### §7.4 Horizontzeile (`planes[].horizon[]`)

<a id="req-cfg-0050"></a>
**REQ-CFG-0050** · Je Modul sind höchstens 64 Horizontzeilen mit gültigen Winkeln, Profilen und optionaler Diffusradianz zulässig.

[REQ-CFG-0028](requirements/CFG.md#req-cfg-0028) [REQ-CFG-0029](requirements/CFG.md#req-cfg-0029) [REQ-CFG-0030](requirements/CFG.md#req-cfg-0030) [REQ-CFG-0031](requirements/CFG.md#req-cfg-0031) [REQ-CFG-0032](requirements/CFG.md#req-cfg-0032)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0028 · Horizontzeilenlimit**

Die Site-Prüfung muss die Zahl der Horizontzeilen je Modul auf 64 begrenzen.

**Abnahme** Eine Ebene mit 64 geometrisch gültigen Zeilen ist zulässig und eine mit 65 ergibt too_many_horizon_points. (UC-0001)

**REQ-CFG-0029 · Sortierte Horizontstützstellen**

Die Horizontstützstellen müssen beim Laden stabil nach Azimut sortiert werden.

**Abnahme** Der Loader nimmt eine in falscher Reihenfolge eingereichte gültige Liste an und liefert die Azimute aufsteigend. (UC-0001)

**REQ-CFG-0030 · Gültige Horizontprofile**

Die Site-Prüfung muss Tau-Höhenprofile auf endliche, streng steigende Höhen an oder unter der Horizontkante prüfen.

**Abnahme** Ein Profil mit dreizehn Paaren oder einem Knoten oberhalb der Kante wird abgewiesen. (UC-0001)

**REQ-CFG-0031 · Kahles Profilraster**

Die Site-Prüfung muss für ein optionales kahles Profil dasselbe Höhenraster wie für das belaubte Profil verlangen.

**Abnahme** Zwei saisonale Profile mit je zwei Paaren und einer unterschiedlichen Höhe liefern seasonal_points_mismatch. (UC-0001)

**REQ-CFG-0032 · Begrenzte Diffusradianz**

Die Site-Prüfung muss diffuse_tau auf null bis HZ_DIFFUSE_TAU_MAX begrenzen.

**Abnahme** Ein Wert unter null wird mit bad_diffuse_tau abgewiesen und ein gültiger Wert bleibt beim Roundtrip erhalten. (UC-0001)

</details>

Semantik und Begründung in §5.1, Wirkung in §5.4. Pro Ebene höchstens
`SITE_MAX_HORIZON_POINTS` (64) Zeilen (`too_many_horizon_points`) — die
Mengenlimits (8 Ebenen / 8 Verschattungsgruppen / 64 Zeilen) begrenzen, was
ein über den Objekt-Selektor als freies JSON eingefügtes Site-Objekt pro
Recompute-Tick allozieren kann.

| Feld | Bereich / Regel |
|---|---|
| `azimuth_deg` | 0…360, `bad_horizon_azimuth` |
| `elevation_deg` | 0…90, `bad_horizon_elevation` — die Horizontkante |
| `tau` | 0…1, `bad_tau` (statisch bzw. belaubter Default) |
| `seasonal` | Bool; wenn gesetzt, sind `tau_leafed` **und** `tau_bare` Pflicht (`seasonal_missing_tau`) |
| `tau_leafed`, `tau_bare` | 0…1, `bad_tau` |
| `tau_points` | optional 1…12 Paare `[el, τ]`, `el` endlich, streng steigend und ≤ `elevation_deg` (`bad_tau_points`, `tau_points_above_edge`); keine Monotonie in τ erzwungen |
| `tau_points_bare` | optional, nur mit `seasonal` **und** `tau_points`, gleiche Länge und identisches el-Raster (`seasonal_points_mismatch`) |
| `diffuse_tau` | optional 0…`HZ_DIFFUSE_TAU_MAX`, `bad_diffuse_tau` — Effektivradianz, **keine** Transmission |

### §7.5 Wechselrichter-Gruppe (`groups[]`)

<a id="req-cfg-0051"></a>
**REQ-CFG-0051** · Eine Wechselrichtergruppe hat eine eindeutige Bezeichnung, gültige Grenzen und exklusiv zugeordnete Module.

[REQ-CFG-0033](requirements/CFG.md#req-cfg-0033) [REQ-CFG-0034](requirements/CFG.md#req-cfg-0034) [REQ-CFG-0035](requirements/CFG.md#req-cfg-0035) [REQ-CFG-0036](requirements/CFG.md#req-cfg-0036) [REQ-CFG-0057](requirements/CFG.md#req-cfg-0057) [REQ-MSR-0022](requirements/MSR.md#req-msr-0022)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0033 · Gültige Gruppenmitglieder**

Eine Wechselrichtergruppe muss mindestens ein konfiguriertes Modul enthalten, das in keiner anderen Gruppe vorkommt.

**Abnahme** Fehlende, unbekannte und mehrfach gruppierte Mitglieder führen jeweils zum zugehörigen Gruppenfehler. (UC-0001)

**REQ-CFG-0034 · Eindeutiger Gruppenname**

Jede Wechselrichtergruppe muss einen eindeutigen Namen besitzen.

**Abnahme** Zwei Gruppen mit gleichem Namen werden als group_dup_name abgelehnt. (UC-0001)

**REQ-CFG-0035 · Gruppenleistungsgrenze**

Die konfigurierte AC-Grenze muss größer als null und höchstens AC_LIMIT_MAX_W sein.

**Abnahme** Null Watt und ein Wert oberhalb AC_LIMIT_MAX_W erzeugen bad_ac_limit. (UC-0001)

**REQ-CFG-0036 · Gruppenwirkungsgrad speichern**

Der Loader muss den optionalen Gruppenwirkungsgrad auf seinen zulässigen Bereich klemmen und bei fehlender Angabe den Default verwenden.

**Abnahme** Ein gültiger expliziter Wirkungsgrad übersteht den Roundtrip und ein Wert oberhalb des Maximums lädt am Maximum. (UC-0001)

**REQ-CFG-0057 · Optionale Wechselrichtergruppen**

Die Site-Validierung muss eine Anlage ohne Wechselrichtergruppen akzeptieren.

**Abnahme** Eine gültige Site mit leerer Gruppenliste lässt sich speichern. (UC-0001)

**REQ-MSR-0022 · Optionale AC-Leistungsquelle je Wechselrichter**

Eine Gruppe muss eine eigene optionale AC-Leistungsquelle erlauben, die gegenüber allen DC- und AC-Messrollen eindeutig ist und weder den Modellfingerprint noch die Prognoseserie verändert.

**Abnahme** Der Assistent und der erweiterte Editor weisen doppelte oder fachfremde Sensoren ab. Nach Entfernen fehlt der Schlüssel. Eine reine Sensorergänzung erhält die ausgegebene Kurve und die Lernidentität. (UC-0001)

</details>

| Feld | Bereich / Regel | Fingerprint |
|---|---|---|
| `name` | eindeutig (`group_no_name`, `group_dup_name`) | nein (reine Bezeichnung) |
| `plane_names` | nicht leer, jeder Eintrag ein existierender Ebenenname; eine Ebene darf anlagenweit nur einmal vorkommen (`group_no_planes`, `group_unknown_plane`, `group_duplicate_plane`) | **ja** (bestimmt, welche Ebenen gemeinsam clippen) |
| `ac_limit_w` | > 0 und ≤ `AC_LIMIT_MAX_W` (`bad_ac_limit`) — der AC-Clamp der Gruppe (§6.4) | **ja** |
| `inverter_efficiency` | optional, geklemmt `[INVERTER_EFFICIENCY_MIN, INVERTER_EFFICIENCY_MAX]`, Default `DEFAULT_INVERTER_EFFICIENCY`; DC→AC-Kette (§6.3) | **ja** (verschiebt den DC-Clip-Punkt `ac_limit/eta`) |
| `ac_actual_entity` | optionaler, exklusiver Leistungssensor dieses Wechselrichters mit positiver Erzeugung in W oder kW, nur für die Messwegprüfung | nein |

### §7.6 Zwei Regeln für jedes neue Feld

<a id="req-cfg-0052"></a>
**REQ-CFG-0052** · Optionale Konfigurationsfelder werden nur bei Belegung gespeichert, kurvenwirksame Felder fließen in den Fingerprint ein.

[REQ-CFG-0037](requirements/CFG.md#req-cfg-0037) [REQ-CFG-0038](requirements/CFG.md#req-cfg-0038)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0037 · Optionale Schlüssel auslassen**

Die Serialisierung muss ungesetzte optionale Schlüssel auslassen.

**Abnahme** Eine Alt-Config ohne neuere optionale Schlüssel übersteht Laden und Speichern byte-identisch. (UC-0018)

**REQ-CFG-0038 · Relevante Fingerprintfelder**

Der Modellfingerprint muss gesetzte Änderungen an RAW, Slow-only oder der physischen Clip-Grenze erfassen.

**Abnahme** Ein gesetzter neuer Horizontknoten ändert den Hash und eine Änderung des Gruppennamens bei gleicher Mitgliedschaft lässt ihn unverändert. (UC-0018)

</details>

1. **Nur-wenn-gesetzt serialisieren.** Ein optionales Feld wird in `to_dict()`
   nur geschrieben, wenn der Betreiber es gesetzt hat — eine Alt-Config muss
   nach dem Upgrade **byte-identisch** dasselbe Dict ergeben, sonst kippt der
   Fingerprint ohne fachlichen Grund und setzt Lernzustand zurück.
2. **Fingerprint-Pflicht.** Ein Feld, das die **RAW- oder Slow-only-Kurve** bzw.
   deren physische Clip-Grenze verändert, gehört in den Config-Fingerprint
   (§7.7) — mit gerundetem Wert und kollisionsfreiem Sentinel, ebenfalls
   nur-wenn-gesetzt angehängt. Reine Mess- und Bezeichnungsfelder (Entity-IDs,
   Zählervorzeichen, Wechselrichter-Gruppenname) bleiben bewusst draußen, damit
   ein harmloser Edit kein Lernen zurücksetzt.

### §7.7 Config-Fingerprint und Bias-Reseed

<a id="req-cfg-0053"></a>
**REQ-CFG-0053** · Modelländerungen öffnen die Bias-Kovarianz bei erhaltenem θ und erneuern die abhängige Evidenz unter Schutz alter Archive.

[REQ-CFG-0039](requirements/CFG.md#req-cfg-0039) [REQ-CFG-0040](requirements/CFG.md#req-cfg-0040) [REQ-DIA-0002](requirements/DIA.md#req-dia-0002) [REQ-LRN-0002](requirements/LRN.md#req-lrn-0002) [REQ-LRN-0003](requirements/LRN.md#req-lrn-0003) [REQ-LRN-0109](requirements/LRN.md#req-lrn-0109) [REQ-LRN-0116](requirements/LRN.md#req-lrn-0116) [REQ-UX-0006](requirements/UX.md#req-ux-0006)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0039 · Modellfingerprint**

Der Coordinator muss Standort, Modulphysik, Horizont, Pooling, Gruppenclipping und Klassifikatorversion im Modellfingerprint berücksichtigen.

**Abnahme** Eine relevante Standortverschiebung über die Rundungsgrenze ändert den Hash, ein bloßer Gruppenlabelwechsel dagegen nicht. (UC-0002)

**REQ-CFG-0040 · Veraltete Vorschau**

Der Rekonfigurationsdialog muss eine Vorschau bei zwischenzeitlich geändertem Entry verwerfen.

**Abnahme** Ändert ein zweiter Vorgang den Entry, führt die erste Bestätigung zurück zur Bearbeitung und überschreibt die neue Änderung nicht. (UC-0002)

**REQ-DIA-0002 · Reseed-Hinweis**

Ein Modellfingerprintwechsel muss eine persistente Reparaturmeldung über das Bias-Reseed setzen.

**Abnahme** Nach Änderung der Modellgeometrie enthält der betroffene Entry das Issue config_changed_bias_reseed. (UC-0002)

**REQ-LRN-0002 · Erhaltener Bias-Startwert**

Ein abweichender Modellfingerprint muss bei allen Bias-Zellen die Kovarianz öffnen, n deckeln und den bisherigen Faktor als Startwert erhalten.

**Abnahme** Eine trainierte Zelle mit n oberhalb DAY_AHEAD_BIAS_RESEED_N behält θ, lädt RLS_INIT_COVARIANCE und hat nach dem Wechsel n gleich der Kappungsgrenze. (UC-0002)

**REQ-LRN-0003 · Neue Vergleichsevidenz**

Ein Modellfingerprintwechsel muss Quantilring, Driftbeobachtungen und die bisherige temporäre Trainingssperre zurücksetzen.

**Abnahme** Nach dem Wechsel bleiben Archive, Ist-Werte, Rollbacks und bereits deaktivierte Schichten erhalten, während Quantil- und Driftfenster leer sind. (UC-0002)

**REQ-LRN-0109 · Erste Fingerprint-Speicherung**

Beim ersten Erfassen eines Modellfingerprints muss das Setup den Hash erfassen und vorhandene gültige Bias-Evidenz erhalten.

**Abnahme** Ein bisher nicht gespeicherter Fingerprint wird gesetzt und n, Kovarianz und Reparaturmeldungen bleiben unverändert. (UC-0002)

**REQ-LRN-0116 · Fingerprint-Abgleich ohne vorhandenen Speicherzugriff**

Der Setup-Abgleich muss ohne unterstützte Store-Zugriffe auf einen Reseed verzichten.

**Abnahme** Ein Stub ohne Fingerprint-Zugriffe löst keine Änderung des Bias-Zustands aus. (UC-0002)

**REQ-UX-0006 · Lernfolgen in der Vorschau**

Der Rekonfigurationsdialog muss vor dem Speichern die betroffenen Modulidentitäten, Anlagenfelder und Lernfolgen anzeigen.

**Abnahme** Beim Wechsel der Modellgeometrie erscheint die geänderte Identität in der Vorschau, während der Entry bis zur Bestätigung unverändert bleibt. (UC-0002)

</details>

Beim Reconfigure zeigt `confirm_changes` vor dem Speichern die betroffenen
Modulidentitäten, Anlagenfelder und Lernfolgen. Grundlage ist derselbe
HA-freie `core/config_fingerprint.py::site_fingerprint` wie beim Coordinator.
Bei geändertem Modellfingerprint werden Bias-Vertrauen wieder geöffnet,
Quantil-Evidenz und Drift-Verlustfolgen neu gestartet; Archive, Ist-Werte und
Rollbackhistorie bleiben erhalten. Messquellen- und Gruppenlabeländerungen
ändern den Modellfingerprint nicht. Ebenennamen sind weiterhin Identitäten;
ein geänderter Ebenenname erscheint als entfernt/hinzugefügt. Die Vorschau
verspricht keine automatische Übertragung alter Kanalidentitäten. Ändert sich
der Entry während der Vorschau, werden die alten Eingaben nicht über den
neueren Stand geschrieben; der Flow kehrt zur Bearbeitung zurück.


Die Bias-Zellen (§9.5) werden gegen eine bestimmte **prognoserelevante
Konfiguration** gelernt. Neben dem Bias-State wird deshalb ein
`config_fingerprint` persistiert (§16.1): ein SHA-256-Kurzhash über

- den **Standort** (`latitude`, `longitude`, auf 4 Nachkommastellen gerundet) —
  die gesamte Sonnengeometrie, gegen die jede θ-Zelle gelernt wurde, hängt an
  den Koordinaten; ein Standortwechsel per Reconfigure muss neu ansäen (ohne
  sie im Hash blieb ein Umzug unsichtbar und die Zellen lernten gegen die
  alte Geometrie weiter),
- je Ebene Azimut, Neigung, Wp, Wirkungsgrad, Ross-Koeffizient und den
  **Horizont** — je Zeile Azimut, Elevation und **alle** Transmittanzfelder
  (`tau`, `seasonal`, `tau_leafed`, `tau_bare`, `tau_points`,
  `tau_points_bare`, `diffuse_tau`, nur-wenn-gesetzt gehasht), denn die
  Horizontzeilen **sind** die τ-tragenden Screens dieser Konfiguration (eine
  τ-Änderung 0 → 0,4 oder ein `tau_points`-Knoten-Edit formt den Direktstrahl
  um; ein `diffuse_tau`-Edit hebt den Iso-Diffus-Floor standortweit),
- die Albedo und den bifazialen Beam-Gain (beide skalieren die Rohkurve
  standortweit),
- die Verschattungspool-Zuordnung jeder Ebene sowie Mitgliedschaft,
  AC-Grenze und konfiguriertes η jeder Wechselrichter-Gruppe (nicht deren
  bloßer Name),
- `CLASSIFIER_VERSION` (§8) — ändert sich die Klassenbedeutung, veralten die je
  Klasse gelernten Zellinhalte semantisch.

**Verhalten bei Abweichung.** Weicht der Fingerprint beim Setup oder nach einem
Options-Reload vom gespeicherten ab, passt das gelernte θ nicht mehr zur
Geometrie und würde im RLS-Steady-State nur unmerklich nachziehen. Daher werden
**alle** Zellen neu angesät (`bias.reseed_day_ahead_bias`): die RLS-Kovarianz
jeder Zelle wird auf `RLS_INIT_COVARIANCE` **wieder geöffnet** (der eigentliche
Lernraten-Hebel hängt an P, nicht an n) und ihr effektives n auf
`DAY_AHEAD_BIAS_RESEED_N` gedeckelt; das aktuelle θ bleibt als **Startwert**
erhalten. Das ist bewusst sanfter als `reset_day_ahead_bias`, das θ auf neutral
löscht. Der Driftmonitor beginnt mit einem leeren Fehlerfenster und neuen
Verluststrähnen. Eine vom alten Profil ausgelöste temporäre Trainingssperre
endet. Bereits abgeschaltete Lernschichten bleiben abgeschaltet. Der gegen
die alte korrigierte Kurve gelernte Quantilring
wird geleert und startet auf der neuen Basis neutral. Zusätzlich INFO-Log und
das persistente Repair-Issue
`config_changed_bias_reseed` (`ISSUE_CONFIG_CHANGED_BIAS_RESEED`) mit der
Information, dass die Anpassung mit neuen geeigneten Messungen fortgesetzt wird.

Eine neue Installation startet ohne Sicherung mit neutralen Werten.
Ein bereits genutzter Speicher kann auch ohne Fingerprint alte Klassen
enthalten. Für ihn gilt die gesicherte Umstellung unter §8.

### §7.8 Auslieferungs-Default `const.DEFAULT_SITE`

<a id="req-cfg-0054"></a>
**REQ-CFG-0054** · Die Beispielanlage ist ausdrücklich wählbar, neue Einträge beginnen neutral am HA-Standort mit einem ungemessenen Modul.

[REQ-BST-0001](requirements/BST.md#req-bst-0001) [REQ-CFG-0041](requirements/CFG.md#req-cfg-0041) [REQ-CFG-0042](requirements/CFG.md#req-cfg-0042) [REQ-CFG-0043](requirements/CFG.md#req-cfg-0043)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0001 · Explizites Bootstrap-Opt-in**

Der CLI-Backfill darf DEFAULT_SITE nur bei ausdrücklichem --use-default-site verwenden.

**Abnahme** Die CLI lädt ohne diese Option bei fehlender Standortkonfiguration kein Beispiel und mit der Option lädt sie es mit Warnung. (UC-0001)

**REQ-CFG-0041 · Auslieferungsbeispiel**

DEFAULT_SITE muss als Strukturbeispiel acht Modulebenen und vier Gruppen zu je 800 VA am generischen Standort enthalten.

**Abnahme** Die exportierte Beispielkonfiguration enthält acht Ebenen und vier AC-Grenzen zu 800 W an 51,1 Grad Nord und 10,4 Grad Ost. (UC-0001)

**REQ-CFG-0042 · Beispielhorizont**

Das Auslieferungsbeispiel muss die spezifizierten Fernfeld-, Baum- und Wandzeilen enthalten.

**Abnahme** Die Fernfeldzeilen decken 60 bis 100 Grad mit 13 Grad Höhe und 100 bis 150 Grad mit 16 Grad Höhe bei Tau null ab und die Südmodule enthalten saisonale und Wandzeilen. (UC-0001)

**REQ-CFG-0043 · Reale Neuanlage**

Der Config-Flow muss für neue Anlagen die offene ungemessene Standardebene am HA-Standort anbieten.

**Abnahme** Die Vorbelegung eines neuen Entries enthält genau eine ungemessene 400-Wp-Ebene und keine Module des Auslieferungsbeispiels. (UC-0001)

</details>

`const.DEFAULT_SITE` ist ein **Struktur- und Formatbeispiel** einer
mehrebenigen Balkonanlage: acht Modulebenen, vier Wechselrichter-Gruppen mit je
800 VA `ac_limit_w`, Fernfeld-Horizontzeilen (az 60–100 el 13°, az 100–150
el 16°, jeweils τ 0), saisonale Baumzeilen (τ 0,45 belaubt / 0,8 kahl) und eine
harte Wandzeile (az > 212, el 90, τ 0). Sein Inhalt ist hier beschrieben, weil
Tests ihn prüfen. Neue Config-Flows starten stattdessen mit einer offenen
400-Wp-Ebene ohne Messquelle und einer 800-W-Gruppe am HA-Standort.
Bestehende Entries bleiben unverändert; die Referenzanlage ist ein bewusstes Beispiel. Der
Standort ist ein **generischer Mitteldeutschland-Default** (51,1 N / 10,4 O,
nahe dem geographischen Zentrum) — bewusst **kein** realer Betreiberstandort,
damit eine kopierte Default-Config auf einer fremden Installation nicht
still die Geometrie der Referenzanlage (Landshut) vortäuscht; Betreiber
setzen ihre echten Koordinaten im Config-Flow.

**Er ist kein gepflegtes Abbild einer realen Anlage.** Bekannte Abweichungen
(normativer Bestandteil dieses Abschnitts, nicht Historie):

- Der Screen-Sektor **az 135–175 auf den S-Ebenen** ist durch die
  Shademap-Auswertung **widerlegt** — real wirkt eine solche Verschattung auf
  die Front-Ebenen.
- Die Wandkante steht bei **az 212**, real gemessen eher bei az 195.
- Die Ebenen tragen **keine** `albedo`-, `bifacial_beam_gain`-, `tau_points`-
  oder `diffuse_tau`-Schlüssel; es gelten also `ALBEDO_DEFAULT` und
  `BEAM_GAIN_DEFAULT`.
- Die `actual_entity`-Werte sind **fremde Wechselrichter-Entity-IDs**. Wer sie
  übernimmt, hat Messkanäle, die in seiner Instanz nicht existieren — das
  Präsenz-Gate aus §10 meldet genau das.

**Verwendung.** Ein realer Bootstrap läuft **nie** gegen dieses Objekt: die
Aktion `run_bootstrap` nutzt immer die Live-Config (§12.2), und
`scripts/backfill.py` erreicht `DEFAULT_SITE` ausschließlich über das
ausdrückliche Opt-in `--use-default-site` (§12.3). Neuinstallationen verwenden
die neutralen Vorgaben und den geführten oder erweiterten Einstieg aus §7.1.
`docs/adr/ADR-0023-onboarding-standortkonfiguration.md` dokumentiert die
gestufte Umsetzung. Die Herleitung der Referenzzahlen steht in `docs/HISTORIE.md`.

## §8 Wetterklassifikation und Zeitbinnung (gemeinsame Taxonomie)

<a id="req-wth-0025"></a>
**REQ-WTH-0025** · Wetterklasse und solarer Tagesabschnitt bilden gemeinsame Lernzellen, bei einer neuen Klassifizierung wird der vorige Stand zuerst gesichert.

[REQ-FCT-0001](requirements/FCT.md#req-fct-0001) [REQ-FCT-0002](requirements/FCT.md#req-fct-0002) [REQ-LRN-0004](requirements/LRN.md#req-lrn-0004) [REQ-LRN-0094](requirements/LRN.md#req-lrn-0094) [REQ-STO-0001](requirements/STO.md#req-sto-0001) [REQ-WTH-0016](requirements/WTH.md#req-wth-0016) [REQ-WTH-0017](requirements/WTH.md#req-wth-0017) [REQ-WTH-0018](requirements/WTH.md#req-wth-0018) [REQ-WTH-0019](requirements/WTH.md#req-wth-0019) [REQ-WTH-0020](requirements/WTH.md#req-wth-0020) [REQ-WTH-0021](requirements/WTH.md#req-wth-0021) [REQ-WTH-0026](requirements/WTH.md#req-wth-0026) [REQ-WTH-0027](requirements/WTH.md#req-wth-0027) [REQ-WTH-0044](requirements/WTH.md#req-wth-0044) [REQ-WTH-0045](requirements/WTH.md#req-wth-0045)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-FCT-0001 · Solarer Tagesabschnitt**

Der gelernte Tagesabschnitt muss nach dem Abstand zum wahren Mittag bestimmt werden.

**Abnahme** Gleich große vor- und nachmittägliche Abstände unter MIDDAY_SOLAR_HALFWIDTH_H ergeben midday und Abstände außerhalb die ihrem Vorzeichen entsprechende Außenklasse. (UC-0010)

**REQ-FCT-0002 · Stetige Überblendung**

Die Bias-Anwendung muss benachbarte solare Abschnittsfaktoren linear über ihre gemeinsame Grenze überblenden.

**Abnahme** Bei unterschiedlichen Faktoren ergibt der Grenzzeitpunkt das arithmetische Mittel und zwei beiderseits angrenzende Zeitpunkte ergeben keinen Sprung. (UC-0010)

**REQ-LRN-0004 · Uhrzeit als Rückfall**

Der Nachttrainer darf Uhrzeit-Bins ausschließlich für fehlende Standortlänge verwenden.

**Abnahme** Bei gültiger Länge bestimmt der Solartagesabschnitt den Trainingsschlüssel und bei fehlender Länge verwendet der Nachttrainer die Uhrgrenzen. (UC-0010)

**REQ-LRN-0094 · Uhrzeitgrenzen des Rückfalls**

Der Uhrzeit-Rückfall muss die Morgen-, Mittags- und Nachmittagsklasse an 10 und 14 Uhr trennen und ganzzahlige Stunden in den Tagesbereich falten.

**Abnahme** Eine Stunde 25 zählt zum Morgen, −1 zum Nachmittag und ungültige Eingabetypen ergeben eine definierte Klasse. (UC-0010)

**REQ-STO-0001 · Klassifikator-Umstellung**

Die Klassifikatorumstellung muss den bisherigen Lernstand dauerhaft sichern, bevor die neuen Klassen aktiviert werden.

**Abnahme** Ein abgebrochener erster oder zweiter Schreibvorgang lässt den letzten bestätigten Zustand nutzbar und ein erfolgreicher Neustart setzt bereits übernommene Lernwerte nicht erneut zurück. (UC-0010)

**REQ-WTH-0016 · Gemeinsame Zellschlüssel**

Bias, Quantile, Scoreboard und Bootstrap müssen Wolkenklasse und solaren Tagesabschnitt nach derselben Taxonomie bestimmen.

**Abnahme** Bei derselben Wolkenklasse und Sonnenzeit landen Ausgabe und historische Trainingsdaten in derselben Zelle. (UC-0010)

**REQ-WTH-0017 · Vorrangige Nebelregel**

Gemessene Sicht unter 1000 Metern oder tiefe Bewölkung oberhalb der Nebelschwelle in der Nebelsaison muss zu fog führen.

**Abnahme** Bei 999 Metern Sicht sticht fog eine hohe Klarheit aus und starke tiefe Bewölkung allein löst außerhalb Oktober bis Februar kein fog aus. (UC-0010)

**REQ-WTH-0018 · Fehlende Sichtweite**

Fehlende, negative oder ungültige Sichtweite muss als unbekannt behandelt werden.

**Abnahme** Im ansonsten gleichen Wetterfall führt numerisch null Meter zur Nebelklasse und ein fehlendes Sichtfeld löst die Sichtregel nicht aus. (UC-0010)

**REQ-WTH-0019 · Klarheitsklassifikation**

Bei ausreichender Sonnenhöhe und vorhandenem GHI muss der Klarhimmelindex die Klasse clear, mixed oder overcast bestimmen.

**Abnahme** Die Werte genau am oberen beziehungsweise unteren Klassengrenzwert liefern clear beziehungsweise overcast. (UC-0010)

**REQ-WTH-0020 · Schicht-Rückfall**

Bei zu geringer Sonnenhöhe oder fehlendem GHI muss die Wolkenklasse aus der Random-Overlap-Bedeckung folgen.

**Abnahme** Ein Twilight-Slot mit Schichtbedeckung meldet dieselbe Klasse wie bei fehlender GHI und derselben Bedeckung. (UC-0010)

**REQ-WTH-0021 · Sonnenstand zur Slotmitte**

Der Viertelstundenklassifikator muss die Sonnenhöhe 450 Sekunden nach Slotbeginn für den Klarhimmelindex verwenden.

**Abnahme** An einem niedrigen Morgenslot mit Klassengrenzübergang verwenden Klassifikation und Leistungsberechnung denselben Sonnenstand zur Mitte. (UC-0010)

**REQ-WTH-0026 · Unbekannte Schichtbedeckung**

Die Wolkenklassifikation muss eine nicht endliche Schichtbedeckung beim Random-Overlap-Rückfall als null Prozent behandeln.

**Abnahme** Eine nicht endliche Schicht bei sonst freiem Himmel ergibt clear. (UC-0010)

**REQ-WTH-0027 · Geschlossene Wolkentaxonomie**

Die Wolkenklassifikation muss für ihre unterstützten Wetterlagen ausschließlich clear, mixed, overcast oder fog zurückgeben.

**Abnahme** Jedes ausgewertete Wetterbeispiel liefert eine der vier zulässigen Klassen. (UC-0010)

**REQ-WTH-0044 · Wetterlage und Sichtnachweis**

Die Wetterdiagnose muss vorhergesagte Sicht unter 1000 Metern von tiefer Winterbewölkung, fehlender Sichtangabe und wechselnder Bewölkung unterscheiden. Der lokale Nebelverdacht setzt zusätzlich zur anhaltenden Abschwächung einen gültigen Sichtnebelhinweis voraus.

**Abnahme** Bei identischer tiefer Wolkendecke und anhaltender Abschwächung löst eine Sichtprognose von 999 Metern einen Verdacht aus, 1000 Meter oder eine fehlende Angabe dagegen nicht. Eine echte Sicht von null Metern bleibt gültig. (UC-0010)

**REQ-WTH-0045 · Wechsel innerhalb einer Wetterklasse**

Neue Nachtprognosen müssen auch den Wechsel der Wetterlage innerhalb derselben Lernklasse als Übergang erkennen und solche Stunden vom Bias- und Quantiltraining ausschließen. Die prognostizierte Energie und die bisherige Klassenbezeichnung bleiben erhalten.

**Abnahme** Eine vollständige Stunde mit Übergang zwischen Sichtnebel und tiefen Wolken behält ihre Klasse fog und erscheint als wechselhaft. Auch bei stündlich gleichbleibendem Wolken- und Sichtkontext muss ein Wechsel des Klarheitsindex über die Aufhellungsgrenze bei tiefen Winterwolken erkannt werden. Eine einheitliche Stunde bleibt lernfähig. Altarchive erhalten keine nachträglich abgeleiteten Wetterangaben. (UC-0010)

</details>

Day-ahead-Bias (§9.5), Quantilbänder (§11.1), Scoreboard-Strata (§15.2) und der
Offline-/In-Process-Bootstrap (§12) teilen **eine** Bin-Taxonomie. Meinten Zelle
und Trainingssample verschiedene Klassen oder Sonnenstände, wäre jede
Auswertung wertlos.

**Wolkenklasse** (`bias.classify_cloud`) ∈ {`clear`, `mixed`, `overcast`,
`fog`}:

1. **Vorrangige Nebel-Regel:** Sicht < `FOG_VISIBILITY_M` (1000 m) **oder**
   (`cloud_cover_low` > `FOG_CLOUD_LOW_PCT` **und** Monat in `FOG_MONTHS`,
   Okt–Feb).
2. Sonst über den **Clear-Sky-Index** k_c = GHI / Haurwitz(Elevation):
   k_c ≥ `CLOUD_KC_CLEAR_MIN` ⇒ `clear`, k_c ≤ `CLOUD_KC_OVERCAST_MAX` ⇒
   `overcast`, sonst `mixed`. k_c spiegelt die real ankommende Einstrahlung —
   eine reine Gesamtbedeckung wertete Mittel- und Hochwolken voll und routete
   sonnige Nachmittagsstunden in die overcast-Zelle.
3. Unterhalb `CLOUD_KC_MIN_ELEVATION_DEG` (Haurwitz zu grob) oder ohne GHI
   fällt die Klassifikation auf die **Random-Overlap-Schichtbedeckung** zurück.

**Die Nebel-Monatsgrenze ist ein bewusster Trade-off.** Tiefe Bewölkung ist
außerhalb der Nebelsaison selten Strahlungsnebel, deshalb zählt sie nur in
`FOG_MONTHS` (Okt–Feb) als fog-Indiz. Die März-/September-Grenze ist dabei
willkürlich — ein März-Hochnebel landet in der `overcast`- statt in der
`fog`-Zelle — und wird dokumentiert statt auf historische Nebelhäufigkeit
gefittet.

**Keine Sentinel-Werte.** Fehlende, negative und ungültige Sichtweiten gelten
als **unbekannt** (`None`). Der Sichtnebelhinweis erfordert gültige Sicht unter
`FOG_VISIBILITY_M` — ein echter 0-m-Wert ist dichter Nebel, eine
Provider-Lücke dagegen kein Nebelbeleg und löst die Regel nie aus (sonst
klassifizierte jede Datenlücke als Nebel und vergiftete die fog-Zelle). Der
Bootstrap (§12.4) mappt das Alt-Sentinel `0,0` historischer Daten weiterhin
auf „unbekannt".

**Wetterlage für die Diagnose und das Training.** Die Lernklasse `fog`
umfasst sowohl vorhergesagte Sicht unter 1000 m (`visibility_fog`) als
auch die winterliche Tiefbewölkung (`low_cloud`). Bei tiefer Bewölkung
und Sicht ab 1000 m kennzeichnet `low_cloud_breaks` einen möglichen
Aufhellungsabschnitt mit vorhandenem GHI, mindestens 5° Sonnenhöhe zur
Intervallmitte und k_c > 0,30. Fehlt die Sichtangabe, tragen beide
Wolkenlagen die Endung `_unknown_visibility`. Eine Sicht von genau 0 m
ist gültig. Für andere Lernklassen gilt ihr bisheriger Name als Wetterlage.
Bei fehlender nutzbarer Prognose meldet die Panel-Diagnose `unknown`.

Wechselt die Wetterlage innerhalb einer vollständigen Stunde, zeichnet
die Nachtprognose `changing` auf. Die vorherrschende Wolkenklasse bleibt
für die Auswertung erhalten. Die Stunde scheidet für das Lernen von Bias
und Quantilen aus. Alte Ausgaben ohne Wetterdetail bleiben unverändert.
Die Kennungen der Lernzellen, ihre Faktoren und der Klassifikator 3 bleiben erhalten.

`CLASSIFIER_VERSION` versioniert die **Bedeutung** dieser Klassen. Eine Änderung
veraltet alle je Klasse gelernten Inhalte semantisch und geht deshalb in den
Config-Fingerprint ein (§7.7).

**Umstellung auf Klassifikator 3.** Für Viertelstundenmittel verwendet der
Klarheitsindex den Sonnenstand nach 450 Sekunden, wie die Leistungsberechnung.
Die Panel-Diagnose und das zur Ausgabe gehörende Lernarchiv verwenden dieselbe
Funktion. Die Tagesabschnittszuordnung und UTC-Zeitschlüssel bleiben gleich.
Beim historischen Stundenmodell zählt weiterhin die Stundenmitte.

Vor der Umstellung sichert der Store den bisherigen Lernstand einschließlich
θ, Shademap, Quantilen, Drift und bisherigem Rücksetzring dauerhaft in
`classifier_backup`. Dieser Stand ist vom rollierenden Rücksetzring getrennt.
Erst nach positiver Schreibbestätigung folgen die neu geöffneten Bias-Zellen
mit erhaltenem θ, ein neutraler Quantilring und zurückgesetzte
Driftbeobachtungen (§7.7). Eine zweite bestätigte Sicherung übernimmt diese
Änderungen zusammen mit `classifier_version` und dem neuen Fingerprint.
Scheitert einer der Schritte, bleibt der letzte bestätigte Zustand gültig
und der nächste Start kann die Umstellung fortsetzen. Nach erfolgreicher
Umstellung wird der Bestand bei späteren Starts nicht erneut zurückgesetzt.

Die frühere Shademap, abgeschaltete Schichten, gespeicherte Messungen,
Wertungen und historische Ausgaben einschließlich passivem Modellvergleich
bleiben erhalten. Die reguläre Rollback-Aktion arbeitet anschließend nur mit
neuen Rücksetzpunkten. Frühere Ausgaben ohne passenden Konfigurationsbeleg
dürfen die neuen Klassen weder trainieren noch über Drift beeinflussen.
Auch ein neu trainiertes Band muss die Mindestbelegung aus §11.1 erreichen.

**Tagesabschnitt in scheinbarer Sonnenzeit.** Ein Slot wird nicht nach der
Ortsuhr einsortiert, sondern nach dem Stundenwinkel der Sonne
(`solpos.hours_from_solar_noon` → `bias.day_part_for_solar`): `midday` ist das
um den wahren Mittag symmetrische Fenster
`|hours_from_solar_noon| < MIDDAY_SOLAR_HALFWIDTH_H`, davor `morning`, danach
`afternoon`. Feste Ortsuhrzeiten driften gegen die Sonne über Sommerzeitwechsel
und Jahreszeit.

Die Zellen sind je Abschnitt **gelernt**, werden aber **stetig angewandt**: an
einer Abschnittsgrenze werden die beiden angrenzenden Faktoren linear über die
Sonnenzeit überblendet (± `DAY_PART_SOLAR_BLEND_HALFWIDTH_H`). Die Prognoseform
kommt aus Wetter × Physik × Verschattung und ist stetig; also muss auch der
aufgesetzte Residualkorrektor stetig sein.

**Zellschlüssel** ist `Wolkenklasse|Tagesabschnitt`.

**Uhr-Binnung als Rückfall.** `bias.day_part_for_hour` mit
`DAY_PART_MORNING_END_HOUR` / `DAY_PART_AFTERNOON_START_HOUR` (Überblendung über
`DAY_PART_BLEND_HALFWIDTH_MIN`) ist **ausschließlich defensiver Rückfall im
nächtlichen Trainingspfad**: `_nightly_inputs.day_part_for_hourkey` liest die Länge per
`getattr` vom Coordinator und binnt nur dann nach Uhr, wenn sie fehlt — ein
Training läuft lieber gröber als dass jedes Sample verworfen wird. Im
**Servierpfad gibt es keinen Rückfall**: der Coordinator ruft
`solpos.hours_from_solar_noon(..., self._site.longitude)` unbedingt, und
`Site.longitude` ist ein nicht-optionales `float`. `bias.day_ahead_factor` (die
Uhr-Variante des Faktors) ist **Legacy und nicht normativ** — sie hat keine
Aufrufstelle im Produktivcode; verbindlich ist allein
`bias.day_ahead_factor_solar`.

## §9 Lernschichten

<a id="req-lrn-0074"></a>
**REQ-LRN-0074** · Die Lernschichten verwenden jeweils ihre eigene Referenz und lassen sich bei ungenügender Evidenz zurückhalten.

[REQ-LRN-0005](requirements/LRN.md#req-lrn-0005) [REQ-LRN-0006](requirements/LRN.md#req-lrn-0006) [REQ-LRN-0007](requirements/LRN.md#req-lrn-0007) [REQ-LRN-0095](requirements/LRN.md#req-lrn-0095) [REQ-LRN-0096](requirements/LRN.md#req-lrn-0096) [REQ-LRN-0097](requirements/LRN.md#req-lrn-0097) [REQ-LRN-0098](requirements/LRN.md#req-lrn-0098)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-LRN-0005 · Getrennte Lernschichten**

Die Integration muss jede Korrekturschicht nach ihren eigenen Freigabe- und Begrenzungsregeln anwenden.

**Abnahme** Bei ausgeschalteter Shademap und aktivem Bias bleibt der Bias auf der dafür passenden Physikbasis wirksam und die Shademap liefert keinen Faktor. (UC-0010)

**REQ-LRN-0006 · Unabhängige Lernschalter**

Shademap, Intraday und Day-ahead-Bias müssen getrennt umschaltbar sein.

**Abnahme** Das Abschalten allein des Intraday-Skalars lässt die anderen beiden Schalter unverändert und erzwingt Intraday-Faktor eins. (UC-0010)

**REQ-LRN-0007 · AC-gebundenes Eta**

Die Eta-Kalibrierung muss von einer passenden AC-Messbindung abhängen.

**Abnahme** Ohne AC-Quelle bleibt der konfigurierte Wirkungsgrad wirksam und ein gespeicherter fremder Eta-Wert wird nicht angewandt. (UC-0010)

**REQ-LRN-0095 · Komponentenbilanz der Lernkurve**

Die Engine muss Beam- und Diffusleistung je Slot so fortführen, dass ihre Summe der korrigierten DC-Modulleistung entspricht.

**Abnahme** Die komponentenweise Summe stimmt vor und nach einer aktiven Korrektur oder Gruppenbegrenzung mit der DC-Modulleistung überein. (UC-0010)

**REQ-LRN-0096 · Unabhängige RAW-Referenz**

Die Engine muss die RAW-Kurve unabhängig von aktiven Lernern berechnen und bei fehlender oder neutraler Korrektur identische RAW- und korrigierte Werte liefern.

**Abnahme** Dieselben Wetterdaten liefern bei aktiver Skalierung dieselbe RAW-Kurve wie ohne Lerner, bei Faktor eins stimmen RAW und korrigierte Leistung überein. (UC-0010)

**REQ-LRN-0097 · Ungültiger Slotfaktor**

Die Engine muss bei nicht numerischem oder fehlerhaftem Slotfaktor auf den Neutralfaktor zurückfallen.

**Abnahme** Ein String oder eine Exception des Slot-Hooks lässt die DC-Kurve unverändert. (UC-0010)

**REQ-LRN-0098 · Slotfaktor auf korrigierter Kurve**

Die Engine muss die korrigierte DC-Leistung unterhalb der Kappung mit einem gültigen Slotfaktor multiplizieren.

**Abnahme** Ein Faktor null löscht den korrigierten Slot, ein Faktor zwei verdoppelt ihn bis zur Grenze, die RAW-Kurve bleibt gleich. (UC-0010)

</details>

Für jede Schicht gelten eigene Zulassungs- und Begrenzungsregeln.
Die Optionen schalten Shademap, Intraday und Day-ahead-Bias getrennt.
Intraday ist flüchtig. Die η-Kalibrierung hängt an der AC-Messbindung
(§9.6). Der manuelle Rollback umfasst Shademap, Bias und Quantile (§9.8).

### §9.1 Schicht 1 — Shademap (langsam, geometrisch)

<a id="req-lrn-0075"></a>
**REQ-LRN-0075** · Pro Modul und Sonnenstand lernt die Schattenkarte die begrenzte Transmission gegen den ungedämpften Strahl und verwirft ungeeignete Lernstunden.

[REQ-DIA-0003](requirements/DIA.md#req-dia-0003) [REQ-LRN-0008](requirements/LRN.md#req-lrn-0008) [REQ-LRN-0009](requirements/LRN.md#req-lrn-0009) [REQ-LRN-0010](requirements/LRN.md#req-lrn-0010) [REQ-LRN-0011](requirements/LRN.md#req-lrn-0011) [REQ-LRN-0012](requirements/LRN.md#req-lrn-0012) [REQ-LRN-0013](requirements/LRN.md#req-lrn-0013) [REQ-LRN-0014](requirements/LRN.md#req-lrn-0014) [REQ-LRN-0015](requirements/LRN.md#req-lrn-0015) [REQ-LRN-0016](requirements/LRN.md#req-lrn-0016) [REQ-LRN-0017](requirements/LRN.md#req-lrn-0017) [REQ-LRN-0018](requirements/LRN.md#req-lrn-0018) [REQ-LRN-0019](requirements/LRN.md#req-lrn-0019) [REQ-LRN-0106](requirements/LRN.md#req-lrn-0106) [REQ-LRN-0107](requirements/LRN.md#req-lrn-0107) [REQ-LRN-0115](requirements/LRN.md#req-lrn-0115)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0003 · Polardarstellung**

Die Aktion dump_shademap muss die Shademap pro Kanal als Polartabelle ausgeben.

**Abnahme** Die Ausgabe für zwei gespeicherte Kanäle führt je Kanal die Werte an ihren zugehörigen Azimut- und Elevationsbins. (UC-0010)

**REQ-LRN-0008 · Beam-referenzierte Shademap**

Die Shademap muss modulweise Transmittanz aus gemessener Leistung abzüglich Modell-Diffusleistung geteilt durch ungegatete Modell-Beamleistung lernen.

**Abnahme** Bei 140 W Messwert, 40 W Diffus und 200 W ungegatetem Beam ist das Lernlabel 0,5. (UC-0010)

**REQ-LRN-0009 · Horizontwechsel innerhalb der Stunde**

Die Shademap muss eine Stunde bei wechselnder Sicht über oder unter der Horizontkante oder einer Transmissionstreuung ab 0,20 aus Training und Nachbarschaftsvergleich ausschließen.

**Abnahme** Eine Stunde mit gleicher Horizontseite und gemessener Modelltransmission von 0,5 bis 0,7 wird ebenso ausgeschlossen wie eine Stunde mit Sichtwechsel über die Kante. (UC-0010)

**REQ-LRN-0010 · Schneegrenze der Geometrie**

Die Shademap muss Stunden mit mehr als einem Zentimeter Schneehöhe in einer beteiligten Viertelstunde ausschließen.

**Abnahme** Ein einzelner Viertelstundenwert von 1,1 Zentimetern unterbindet das Shademap-Training dieser Stunde, während andere Wetterkorrekturen verfügbar bleiben. (UC-0010)

**REQ-LRN-0011 · Solarzellen der Shademap**

Die Shademap muss Beobachtungen je Modul in 5-Grad-Azimut-, 2,5-Grad-Elevations- und getrennte Halbjahresbins einsortieren.

**Abnahme** Zwei am selben Sonnenstand beobachtete Werte vor und nach Sommersonnenwende werden getrennten Bins zugeordnet. (UC-0010)

**REQ-LRN-0012 · Adaptiver EMA-Start**

Neue Shademap-Bins müssen mit dem größeren Gewicht aus 0,15 und dem Kehrwert der aktuellen Probenzahl einschließlich der neuen Probe aktualisiert werden.

**Abnahme** Zwei frische Proben mit 0,2 und 0,6 ergeben den Binwert 0,4. (UC-0010)

**REQ-LRN-0013 · Klarheits- und Beam-Gate**

Das Shademap-Training muss ein elevationsabhängiges quasi-klares und gegenüber dem Nachbarslot stabiles Strahlungssignal mit modelliertem Beam oberhalb fünf Prozent der Modul-Wp verlangen.

**Abnahme** Eine sonst klare Stunde mit modelliertem Beam genau bei fünf Prozent der Modul-Wp wird verworfen. (UC-0010)

**REQ-LRN-0014 · Messseitige Klarheit**

Das Shademap-Training muss Tage unterhalb der messseitigen Klarheitsschwelle ausschließen.

**Abnahme** Ein klar prognostizierter, aber im gemessenen Segment eindeutig trüber Tag verändert die Shademap nicht. (UC-0010)

**REQ-LRN-0015 · Zensierte Gruppenstunde**

Die Shademap muss Gruppenstunden mit fehlenden Messmitgliedern oder Erreichen von 95 Prozent des konfigurierten DC-Clip-Punkts auslassen.

**Abnahme** In einer Zweiportgruppe reicht ein fehlender Port oder eine nachgewiesene Gruppensättigung aus, um die Stunde für beide Gruppenmodule auszulassen, während ein freies Modul lernfähig bleibt. (UC-0010)

**REQ-LRN-0016 · Deckungsgleiche Anlagenbasis**

Anlagenbezogene Shademap-Vergleiche müssen auf beiden Seiten exakt dieselbe gemessene Modulmenge verwenden.

**Abnahme** Bei einem von zwei gemessenen Modulen wird nur die exakte archivierte Kurve dieses Moduls verglichen und bei fehlender Kurve bleibt der Vergleich offen. (UC-0010)

**REQ-LRN-0017 · Öffnen opaker Zellen**

Eine opake Shademap-Zelle darf erst ab drei unterschiedlichen UTC-Beobachtungstagen desselben Moduls und Bins mit plausibler Transmittanz von 0,05 bis 1,1 geöffnet werden.

**Abnahme** Drei Proben desselben Tages öffnen die Zelle nicht und eine plausible dritte Probe an einem dritten Tag schon. (UC-0010)

**REQ-LRN-0018 · Transmittanzklemme**

Die gelernte Transmittanz muss auf null bis 1,1 begrenzt werden.

**Abnahme** Ein rechnerisches Label oberhalb 1,1 erzeugt maximal 1,1 und ein negativer Rest unterhalb des Diffusmodells führt zu null. (UC-0010)

**REQ-LRN-0019 · Statischer Startprior**

Die wirksame Shademap muss den gelernten Binwert mit dem statischen Prior anhand des Gewichts n geteilt durch n plus K mischen.

**Abnahme** Bei n gleich K beträgt das wirksame Tau das arithmetische Mittel aus Prior und gelerntem Bin und ohne Proben gilt der Prior. (UC-0010)

**REQ-LRN-0106 · Sichere Beam-Transmissionsableitung**

Die Beam-Transmissionsableitung muss eine fehlende positive Referenz ablehnen und bei ungültiger Messenergie einen neutralisierten Messwert verwenden.

**Abnahme** Nicht endlicher, negativer oder fehlender Beam liefert keine Stichprobe und eine NaN-Messung liefert bei gültiger Beam-Referenz null Transmission. (UC-0010)

**REQ-LRN-0107 · Unabhängiger Shademap-Folgezustand**

Ein Shademap-Update muss einen eigenständigen Folgezustand erzeugen und die vorherigen Zellen unverändert lassen.

**Abnahme** Nach zwei Aktualisierungen enthalten ursprünglicher, erster und zweiter Zustand null, eins und zwei Beobachtungen. (UC-0010)

**REQ-LRN-0115 · Unverwertbarer Shademap-Kanal**

Das stundenbasierte Shademap-Training muss fehlende Modulbindungen und nicht unterstützte Bin-Updates ohne Änderung des bisherigen Zustands behandeln.

**Abnahme** Eine unbekannte Modul-ID oder eine NotImplementedError-Ausnahme beim Aktualisieren des einzigen gültigen Samples erzeugt keinen Bin. (UC-0010)

</details>

**Auswahl der Lernstunden.** Für eine Stundenmessung kann die Shademap
nur einen Sonnenstandsbereich trainieren. Liefern die Mittelpunkte der
Viertelstunden und der Stundenmittelpunkt an der statischen Horizontkante
sowohl freie als auch gedämpfte Sicht, bleibt diese Stunde für das betroffene
Modul aus dem Geometrietraining und dem Nachbarschaftsvergleich heraus.
Dasselbe gilt, wenn die wirksame direkte Transmission an diesen fünf
Zeitpunkten um mindestens 0,20 schwankt. Damit werden Wechsel innerhalb
derselben Horizontkante auch beim Bootstrap erkannt.
Eine Schneehöhe über `SNOW_DEPTH_THRESHOLD_M` (1 cm) in einer beteiligten
Viertelstunde sperrt die Geometriestunde ebenfalls. Der Bootstrap prüft
denselben Grenzwert an seinen Stundenwerten. Die übrigen Wetterkorrekturen
bleiben von dieser Schneeregel unberührt.


Je **Messkanal** und je Bin (**Sonnenazimut 5° × Elevation 2,5° × Halbjahr**
vor/nach Sommersonnenwende) eine EMA (α 0,15) der **beam-referenzierten
Transmittanz**

```
T = (P_gemessen − P_diffus_modelliert) / P_beam_modelliert
```

— bewusst **nicht** das Gesamtverhältnis gemessen/modelliert: im Schatten
enthält die Messung weiter den Diffus-Sockel; ein Gesamt-Ratio auf den Beam
angewandt würde verschattete Bins systematisch überschätzen und
diffus-unabhängige Verluste (Verschmutzung, η-Fehler) dem Beam zuschreiben. Das
Halbjahr im Bin-Schlüssel verhindert, dass April (laublos) und August (belaubt)
im selben Sonnenstands-Bin aliasen.

**Warm-up:** adaptives α = max(α, 1/(n+1)) — junge Bins sind das arithmetische
Mittel ihrer Samples statt vom Seed dominiert.

**Sample-Gate (quasi-klar):** elevationsabhängiges k_c-Band (Haurwitz ist bei
Tiefstand grob), Stabilität gegenüber dem Nachbarslot, und ein modellierter
Beam-Anteil > 5 % der Wp der Ebene. Zusätzlich ein **messseitiges** Klarheits-
Gate (`SHADEMAP_MEASURED_CLEAR_MIN_FRAC`), damit ein Tag, den die Prognose
fälschlich klar nannte, keinen geometrischen Bin verdunkelt.

Für die Shademap braucht jede Stunde einer Wechselrichtergruppe einen
Messwert von jedem Gruppenmitglied. Ab 95 % der konfigurierten DC-Grenze
(`ac_limit_w / inverter_efficiency`) ist der Schattenverlust aus der
Gruppenleistung nicht mehr zuverlässig bestimmbar. Die betroffene
Gruppenstunde entfällt auch beim Stabilitätsvergleich mit Nachbarstunden.
Der Nachtjob prüft zusätzlich die Summe der Port-Maxima in jedem der zwölf
gemeinsamen Fünfminutenintervalle. Die Maxima können innerhalb des Intervalls
zu verschiedenen Zeitpunkten auftreten. Die Prüfung verwirft in diesem Fall
vorsorglich die Stunde. Andere Gruppen und freie Module können weiterlernen.
Beim Bootstrap aus dem Recorder fordern sowohl die HA-Aktion als auch der
CLI-Backfill Stundenmittel und Stundenmaximum an. Die Shademap prüft neben
der mittleren Gruppenleistung die Summe der plausiblen Port-Maxima derselben
Stunde. Fehlt bei einem Port das Maximum, geht sein Mittelwert als bekannte
Untergrenze dieses Maximums ein. Bei fehlenden Maxima können kurze
Abregelungen unerkannt bleiben. Das
betrifft auch physische Replays, die nur Stundenmittel enthalten.

**Teilmengen-Regel (gemessene = modellierte Seite).** Gemessen wird nur an
Ebenen **mit Messkanal** (`actual_entity`); jede modellierte Vergleichsseite —
hier das Klarheits-Gate, in §9.5 die Bias-Stundenkurve — summiert deshalb nur
**dieselbe gemeterte Teilmenge**, nicht die Gesamtanlage. Ein ungemetertes
Modul in der modellierten Summe läse als permanenter Produktionsausfall: das
Gate verwerfe jeden klaren Tag, und θ (§9.5) lernte die Metering-Quote statt
des Prognosefehlers. Eine Anlage ganz ohne Messkanal lernt nicht. Die Regel
gilt gleichermaßen im nächtlichen Live-Training und im Bootstrap (§12.4).
Im Live-Nightly kommen die **exakten** RAW-, Slow-only- und korrigierten
Stundenkurven der gemeterten Ebenen aus der per-Ebenen-Aufschlüsselung des
Issued-Snapshots (§16.2). Die im Archiv belegten Modulnamen bestimmen die
Basis der Anlagensumme. Entfernt die Konfiguration ein Modul vor der ersten
Wertung, gehen ausschließlich die archivierten Stundenwerte und gegebenenfalls
die lokalen Tagesenergien der weiterhin gemessenen Module ein. Fehlen bei
bekannter Teilmessung die benötigten Modulwerte, bleibt der Vergleich offen.
Für Stunden aus Altarchiven ohne archivierte Modulnamen und Orts-Tagesbeleg
gilt der bisherige Vergleich der Anlagensumme bei vollständig gemessener
Konfiguration. Eine Angabe zur Abdeckung der Wetterstunden allein belegt
keine historische Modulbasis für diesen Kompatibilitätspfad.
Eine Beam-/Diffus-Anteilsnäherung ist unzulässig:
Gruppen-Clipping und gelernte Faktoren verändern die Ebenenanteile je Schicht.
Fehlt die benötigte exakte Kurve (Alt-Snapshot), wird der Tag nicht trainiert
oder bewertet.

**Vollständig blockierter Strahl.** Bei Roh-POA null gilt für den
Umrechnungsfaktor die Umgebungstemperatur als Grenzwert der Zelltemperatur.
Die Rohleistung bleibt null. Die unabhängige Direktstrahlreferenz darf dann
weiterhin positiv sein. Das Öffnen einer opaken Zelle erfordert plausible
Beobachtungen mit 0,05 ≤ T ≤ 1,1 an mindestens drei verschiedenen UTC-Tagen
auf demselben Modul und in derselben Zelle. `opaque_evidence` speichert
diese Datumsbelege. Geschwistermodule und alte, unbestätigte Zellen können
diese Voraussetzung nicht ersetzen. Eine Beobachtung am Diffusminimum
schließt die Zelle wieder. Null ohne Strahlreferenz liefert keinen Öffnungsbeleg.

**Clamp [0,0 … 1,1]** — volle Okklusion muss darstellbar sein (Hauswand), und
die Obergrenze **über** 1 hält reale **Reflexionsgewinne** darstellbar: eine
helle Fassade oder Schnee kann den gemessenen Beam über den modellierten heben
(T > 1 ist Physik, kein Messfehler), ohne dass der Bin unbegrenzt hochläuft.

**Cold-Start:** ein Bin erbt den **statischen Horizont-Prior** seines
Mittelpunkt-Azimuts; der Übergang läuft über **Shrinkage** w = n/(n+K) statt
über einen harten Min-Sample-Schalter.

**Trainingsreferenz ist der UNGEGATETE Beam.** Die gelernte τ **ersetzt** die
statische Horizont-τ des Bins; träfe das Training auf den bereits gegateten
Beam, wäre es selbstreferenziell (ein verschatteter Bin hat kaum modellierten
Beam) und liefe in einen √T-Fixpunkt. Die Engine liefert deshalb je Slot die
ungegatete Beam-DC und die rohe Diffus-DC am RAW-Arbeitspunkt mit (§16.2).

**Diagnose:** `dump_shademap` gibt die Karte als **Polartabelle** je Kanal aus
(visuell gegen bekannte Hindernisse prüfbar).

### §9.2 Verschattungsgruppen und Read-Time-Pooling

<a id="req-lrn-0076"></a>
**REQ-LRN-0076** · Module bewahren getrennte Verläufe und bündeln geeignete Beiträge derselben Verschattungsgruppe erst beim Lesen nach Stichprobenzahl.

[REQ-CFG-0044](requirements/CFG.md#req-cfg-0044) [REQ-LRN-0020](requirements/LRN.md#req-lrn-0020) [REQ-LRN-0021](requirements/LRN.md#req-lrn-0021) [REQ-LRN-0022](requirements/LRN.md#req-lrn-0022) [REQ-LRN-0104](requirements/LRN.md#req-lrn-0104)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0044 · Gruppenalias**

Ein Gruppenname darf nur dann mit einem Modulnamen identisch sein, wenn dieses Modul der Gruppe angehört.

**Abnahme** Die Validierung verwirft den Alias eines Nichtmitglieds und akzeptiert den eines Mitglieds, das beim Pooling einmal zählt. (UC-0010)

**REQ-LRN-0020 · Modulweise Speicherung**

Shademap-Beobachtungen müssen trotz Gruppierung dauerhaft separat je Modul gespeichert werden.

**Abnahme** Zwei Module derselben Gruppe lernen zwei getrennte Zustände, die nach Auflösen der Gruppe einzeln verfügbar bleiben. (UC-0010)

**REQ-LRN-0021 · Gewichtetes Lesepooling**

Der gelesene Gruppenwert muss über die Bin-Probenzahlen der Poolmitglieder gewichtet werden.

**Abnahme** Zwei Mitglieder mit n von jeweils zwei und sechs sowie Tau 0,2 und 0,6 ergeben vor Shrinkage Tau 0,5 und n gleich acht. (UC-0010)

**REQ-LRN-0022 · Legacy-Gruppenkanal**

Ein vorhandener historischer Gruppenkanal muss beim Lesen als zusätzliche Poolquelle zählen.

**Abnahme** Zwei Modulkanäle und ein davon unterschiedlicher Legacy-Gruppenkanal tragen jeweils einmal zum Pool bei. (UC-0010)

**REQ-LRN-0104 · Legacy-Kanalwahl**

Die Legacy-Kanalwahl muss für gruppierte Module den Gruppenbezeichner und für freie Module die Modulidentität liefern.

**Abnahme** Ein Modul mit Pool south liefert south, ein ungruppiertes Modul M2 liefert M2. (UC-0010)

</details>

Die Verdeckungsgeometrie (Gebäudekante, Baumreihe) ist eine Eigenschaft des
**Standorts**, nicht eines Moduls; nur der **Impact** unterscheidet sich je
Ausrichtung, und den behandelt der Motor bereits pro Ebene über den Beam-Anteil.
Ebenen mit gleicher `shade_group` gehören daher demselben **Verschattungs-Pool**
an; `PlaneConfig.shade_channel = shade_group or name` ist die **einzige**
Definition der Zuordnung (Default: kanalweise).

- **Messung und alle Gates bleiben pro Ebene.**
- **Die Speicherung ist immer je Modul-Kanal** (Ebenenname): jede Ebene lernt
  ihre Karte einzeln und für immer.
- **Das Pooling geschieht ausschließlich beim Lesen** (im `beam_tau`-Hook des
  Motors und im Verschattungsprofil-Diagramm): der gelernte τ eines Bins ist das
  **n-gewichtete Mittel** über alle Pool-Kanäle
  (`tau_pool = Σ nᵢ·τᵢ / Σ nᵢ`, `n_pool = Σ nᵢ`), auf das dasselbe gemeinsame
  Shrinkage gegen den statischen Prior wirkt (`w = n_pool/(n_pool+K)`).

So kommt ein Sample eines Moduls allen Pool-Mitgliedern zugute, **ohne** die
Einzel-Historien zu verschmelzen: **Gruppieren und Auflösen ist jederzeit
verlustfrei reversibel**. **Caveat:** ein **historisch gemischter Gruppen-Blob**
(nach der Gruppe benannt, nicht nach einer Ebene) wird beim Auflösen verwaist
und unlesbar — wiederherstellbar per `rollback_learners` oder durch erneutes
Gruppieren unter demselben Namen.

**Legacy-Gruppenkanäle** aus einer früheren Merge-Migration werden als
**zusätzliche Pool-Quelle mitgelesen**: ein vorhandener Gruppenkanal fließt in
den Pool seiner Mitglieder ein, sodass seine bereits gepoolte Evidenz
weiterzählt, bis die kanalweisen Live-Daten sie verdünnt haben.

**Alias-Schutz (Validierung):** eine `shade_group` darf nicht dem **Namen** einer
Ebene entsprechen, die nicht selbst diese Gruppe trägt (sonst kollidierte der
Eigen-Kanal eines Nichtmitglieds mit dem Pool); eine nach einem eigenen Mitglied
benannte Gruppe ist erlaubt. In Live-Prognose, Bootstrap und physikalischem
Replay zählt dieser Kanal dann genau einmal. Alle drei nutzen dafür
`shademap.build_shade_pool_map`.

### §9.3 Gruppenvorschlag (`suggest_shade_groups`)

<a id="req-lrn-0077"></a>
**REQ-LRN-0077** · Der Gruppenvorschlag vergleicht gemeinsame Bins gewichtet und vereint Gruppen nur bei hinreichender Ähnlichkeit aller Kreuzpaare.

[REQ-API-0001](requirements/API.md#req-api-0001) [REQ-LRN-0023](requirements/LRN.md#req-lrn-0023) [REQ-LRN-0024](requirements/LRN.md#req-lrn-0024) [REQ-LRN-0025](requirements/LRN.md#req-lrn-0025) [REQ-LRN-0105](requirements/LRN.md#req-lrn-0105)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0001 · Vorschlagsantwort**

Die Aktion suggest_shade_groups muss Ähnlichkeitsmatrix, Vorschlag und aktuelle Gruppierung zurückgeben.

**Abnahme** Die Antwort enthält bei zwei konfigurierten Modulen die Paarwertung und beide Gruppierungsansichten. (UC-0010)

**REQ-LRN-0023 · Paarweise Ähnlichkeit**

Der Gruppenvorschlag muss je Modulpaar die über gemeinsame Bins gewichtete mittlere absolute Tau-Differenz berechnen.

**Abnahme** Für zwei gemeinsame Bins gelten jeweils die kleineren beider Probenzahlen als Gewichte und einzelne nicht gemeinsame Bins beeinflussen das Ergebnis nicht. (UC-0010)

**REQ-LRN-0024 · Ähnlichkeitsschwellen**

Der Gruppenvorschlag muss Mindestzahl gemeinsamer Bins und maximal erlaubte mittlere Tau-Differenz prüfen.

**Abnahme** Ein Paar mit zu wenigen gemeinsamen Bins meldet insufficient_data und ein Paar mit genau ausreichender Binzahl und Differenz gleich dem Maximum gilt als ähnlich. (UC-0010)

**REQ-LRN-0025 · Complete Linkage**

Der Gruppenvorschlag darf zwei Gruppen nur verbinden, wenn jedes Kreuzpaar ähnlich ist.

**Abnahme** Sind A und B sowie B und C ähnlich, A und C aber verschieden, entsteht keine Dreiergruppe. (UC-0010)

**REQ-LRN-0105 · Stabiler Vorschlagsname**

Ein Verschattungsgruppenvorschlag muss als Vorschlagsnamen den Modulbezeichner des ersten Mitglieds in der Konfigurationsreihenfolge verwenden.

**Abnahme** Die ähnliche Gruppe [C, A, B] erhält den Vorschlagsnamen C. (UC-0010)

</details>

Weil jede Ebene ihren Kanal einzeln lernt, lässt sich die Gruppierung
datengetrieben belegen. Die Aktion vergleicht je Ebenenpaar die beiden Kanäle
**bin-weise über die gemeinsam besuchten Bins**: die Ähnlichkeit ist die
n-gewichtete mittlere τ-Differenz
(`mean_abs_diff = Σ w·|τ_a − τ_b| / Σ w` mit `w = min(n_a, n_b)`). Ein Paar gilt
als *ähnlich*, wenn es mindestens `min_common_bins` gemeinsame Bins hat **und**
`mean_abs_diff ≤ max_diff`; sonst als *verschieden* bzw. bei zu wenig Evidenz
als `insufficient_data`.

Aus den ähnlichen Paaren entsteht per **Complete-Linkage-Agglomeration**
(aufsteigend nach `mean_abs_diff`; zwei Cluster verschmelzen nur, wenn **jedes**
Kreuzpaar ähnlich ist — kein Verketten A~B~C bei zu großem A↔C) ein Vorschlag;
Ebenen ohne Evidenz bleiben Einzelgänger. Beide Schwellen sind pro Aktionsfeld
konfigurierbar (Defaults `SHADE_SIM_MAX_MEAN_DIFF` /
`SHADE_SIM_MIN_COMMON_BINS`). Die Antwort enthält **Ähnlichkeitsmatrix,
Vorschlag und die aktuelle Gruppierung** zum direkten Abgleich.

### §9.4 Schicht 2 — Intraday-Skalar (schnell, transient)

<a id="req-lrn-0078"></a>
**REQ-LRN-0078** · Der transiente Intraday-Faktor bewertet aktuelle Messungen gegen die bereits langsam korrigierte Kurve und schließt Sättigung sowie ungeeignete Randstunden aus.

[REQ-FCT-0003](requirements/FCT.md#req-fct-0003) [REQ-LRN-0026](requirements/LRN.md#req-lrn-0026) [REQ-LRN-0027](requirements/LRN.md#req-lrn-0027) [REQ-LRN-0028](requirements/LRN.md#req-lrn-0028) [REQ-LRN-0029](requirements/LRN.md#req-lrn-0029) [REQ-LRN-0030](requirements/LRN.md#req-lrn-0030) [REQ-LRN-0031](requirements/LRN.md#req-lrn-0031) [REQ-LRN-0032](requirements/LRN.md#req-lrn-0032) [REQ-LRN-0033](requirements/LRN.md#req-lrn-0033) [REQ-LRN-0034](requirements/LRN.md#req-lrn-0034) [REQ-LRN-0035](requirements/LRN.md#req-lrn-0035) [REQ-LRN-0036](requirements/LRN.md#req-lrn-0036) [REQ-LRN-0037](requirements/LRN.md#req-lrn-0037) [REQ-LRN-0038](requirements/LRN.md#req-lrn-0038) [REQ-LRN-0084](requirements/LRN.md#req-lrn-0084) [REQ-LRN-0085](requirements/LRN.md#req-lrn-0085) [REQ-LRN-0086](requirements/LRN.md#req-lrn-0086) [REQ-LRN-0087](requirements/LRN.md#req-lrn-0087) [REQ-LRN-0088](requirements/LRN.md#req-lrn-0088) [REQ-LRN-0089](requirements/LRN.md#req-lrn-0089) [REQ-LRN-0090](requirements/LRN.md#req-lrn-0090) [REQ-LRN-0112](requirements/LRN.md#req-lrn-0112) [REQ-LRN-0114](requirements/LRN.md#req-lrn-0114) [REQ-LRN-0119](requirements/LRN.md#req-lrn-0119) [REQ-MSR-0001](requirements/MSR.md#req-msr-0001) [REQ-MSR-0002](requirements/MSR.md#req-msr-0002) [REQ-WTH-0022](requirements/WTH.md#req-wth-0022)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-FCT-0003 · Abklingende Anwendung**

Die Intraday-Korrektur muss über den Prognosehorizont zur Neutralität abklingen.

**Abnahme** Ein anfangs über eins liegender Faktor nähert sich mit größerem Vorhersageabstand eins und ist am Ende des Intraday-Horizonts neutral. (UC-0009)

**REQ-LRN-0026 · Flüchtiger Intraday-Skalar**

Der Intraday-Skalar muss nach Neustart oder Reload neutral beginnen und darf nicht als Zustand persistiert werden.

**Abnahme** Nach einem Reload eines zuvor von eins abweichenden Laufs steht der servierte Startfaktor vor neuer Evidenz bei eins und im Store fehlt ein Skalarzustand. (UC-0009)

**REQ-LRN-0027 · Live-Grenze bei fünf Wh**

Der Live-Sampler muss bei sonst gültigen Daten einen Slot mit genau fünf Wh modellierter Energie aufnehmen.

**Abnahme** Ein geeigneter Live-Slot mit 5 Wh liefert ein Sample und derselbe Slot mit 4,99 Wh liefert keines. (UC-0009)

**REQ-LRN-0028 · Recorder-Grenze über fünf Wh**

Die Recorder-Rekonstruktion muss je Slot mehr als fünf Wh modellierte Energie fordern.

**Abnahme** Bei sonst gültigen Recorderwerten wird ein modellierter Slot mit genau 5 Wh ausgelassen und ein Slot mit 5,05 Wh ist zulässig. (UC-0009)

**REQ-LRN-0029 · Identische Module im Verhältnis**

Messung und Prognose müssen im Intraday-Sample dieselbe vorhandene Modulmenge verwenden.

**Abnahme** Bei Ausfall eines von zwei Modulen stammt der modellierte Nenner nur vom weiterhin gültig gemessenen Modul und keine aggregierte DC-Anzeige ersetzt fehlende Modulwerte. (UC-0009)

**REQ-LRN-0030 · Rearm-Abdeckung**

Der Intraday-Skalar muss nach Rekonstruktion neutral bleiben, solange keine 120 Minuten aus verschiedenen verwertbaren Viertelstunden belegt sind.

**Abnahme** Sieben verwertbare Viertelstunden liefern nach dem Wiederanlauf exakt den Neutralwert und acht gleichmäßig geeignete Viertelstunden können einen davon abweichenden Faktor liefern. (UC-0009)

**REQ-LRN-0031 · Vor-Intraday-Referenz**

Die Intraday-Modellreferenz muss aus der exakten Slow-only-Modulkurve multipliziert mit eingefrorenem Day-ahead-Faktor entstehen.

**Abnahme** Bei 100 Wh RAW, 50 Wh Slow-only, θ gleich 0,8 und 40 Wh Messung ist das Verhältnis eins unabhängig vom bisherigen Intraday-Skalar. (UC-0009)

**REQ-LRN-0032 · Zensierte Intraday-Samples**

Der Intraday-Sampler muss ab 95 Prozent der konfigurierten Gruppengrenze oder bei Modell-Clipping mit unvollständiger Messung auf ein Verhältnis verzichten.

**Abnahme** Ein gemessener Grenzfall bei 95 Prozent wird übersprungen und ein eindeutig zuordenbares Defizit unterhalb der Grenze bleibt mit der Vor-Clamp-Referenz lernbar. (UC-0009)

**REQ-LRN-0033 · Elevationsschwelle**

Live-Sampling und Recorder-Rekonstruktion müssen Viertelstunden mit Sonnenhöhe unter fünf Grad an der Slotmitte auslassen.

**Abnahme** Eine sonst gültige Viertelstunde bei 4,9 Grad erzeugt auf beiden Pfaden kein Sample. (UC-0009)

**REQ-LRN-0034 · Neutraler Energieboden**

Die reguläre Intraday-Aggregation muss Samples auslassen, wenn Messung und Modell beide unter 25 Wh liegen.

**Abnahme** Messung 1 Wh bei Modell 24 Wh wird ausgelassen und Messung 1 Wh bei Modell 25 Wh bleibt berücksichtigt, sofern die übrigen Gates erfüllt sind. (UC-0009)

**REQ-LRN-0035 · Energie- und Altersgewichtung**

Die reguläre Aggregation muss Samples mit modellierter Energie mal exponentiellem Altersgewicht gewichten.

**Abnahme** Bei zwei gleich alten Samples trägt ein Slot mit 200 Wh viermal so viel Gewicht wie einer mit 50 Wh. (UC-0009)

**REQ-LRN-0036 · Ausreißergrenze**

Das einzelne Intraday-Verhältnis muss vor der Aggregation nach oben auf 2,5 begrenzt werden.

**Abnahme** Ein Verhältnis von 100 bewirkt mit gleichen anderen Samples denselben kombinierten Faktor wie ein Verhältnis von 2,5. (UC-0009)

**REQ-LRN-0037 · Begrenzter Skalar**

Der berechnete Intraday-Skalar muss zwischen 0,25 und 2,5 liegen.

**Abnahme** Ein ausschließlich aus gültigen Nullmessungen bestehendes Fenster ergibt 0,25 und konsistent hohe Verhältnisse ergeben höchstens 2,5. (UC-0009)

**REQ-LRN-0038 · Ratenbegrenzung**

Der servierte Intraday-Skalar darf sich pro Recompute-Tick maximal um 0,15 ändern.

**Abnahme** Bei Zielwert 2,5 startet die Folge nach Reload von 1,0 und erreicht beim ersten Tick höchstens 1,15. (UC-0009)

**REQ-LRN-0084 · Zeitstempelbasierte Intraday-Kurve**

Die Intraday-Kurvenanwendung muss ISO-Stunden einschließlich UTC-Z-Suffix verarbeiten und Werte vor dem aktuellen Zeitpunkt unverändert übernehmen.

**Abnahme** Eine vergangene Stunde bleibt unverändert und der sonst gleiche aktuelle Z-Schlüssel erhält den vollen Faktor. (UC-0009)

**REQ-LRN-0085 · Eigenständige Intraday-Ausgabekurve**

Die Intraday-Anwendung muss eine neue Kurve erzeugen und das übergebene Mapping während der Skalierung unverändert lassen.

**Abnahme** Der unveränderte Originalwert bleibt nach der Skalierung erhalten, auch bei neutralem Faktor sind Eingabe und Ausgabe separate Mappings. (UC-0009)

**REQ-LRN-0086 · Intraday-Kurvenformat**

Die Intraday-Kurvenanwendung muss eine Eingabe ohne Dict-Form als leere Kurve behandeln.

**Abnahme** Eine Eingabe None ergibt ein leeres Dict. (UC-0009)

**REQ-LRN-0087 · Unverwertbare Intraday-Kurveneinträge**

Die Intraday-Kurvenanwendung muss Einträge mit unlesbarem Zeitstempel oder nicht endlicher Leistung unverändert übernehmen.

**Abnahme** Ein nicht lesbarer Zeitstempel behält seinen Wert und ein NaN an einem lesbaren Zeitstempel bleibt NaN. (UC-0009)

**REQ-LRN-0088 · Verwertbares Intraday-Zeitfenster**

Der Intraday-Kern muss zukünftige Samples und Samples außerhalb seines Rückblickfensters aussortieren und ohne verwertbare Stichprobe den Neutralwert liefern.

**Abnahme** Nur zukünftige oder zu alte Daten ergeben 1, während ein gültiger Slot neben einem zukünftigen Slot den Faktor allein bestimmt. (UC-0009)

**REQ-LRN-0089 · Intraday-Eingangsgültigkeit**

Der Intraday-Kern muss Samples mit nicht endlichen Werten, zu kleiner Modellenergie oder nicht positivem Modell-Klarheitsindex von der Quotientenbildung ausschließen.

**Abnahme** Ein ungültiger Slot beeinflusst den aus einem gültigen Slot bestimmten Faktor unabhängig von seiner Messenergie nicht. (UC-0009)

**REQ-LRN-0090 · Intraday-Verhältnis aus DC-Energien**

Bei gleichen gültigen Mess-Modell-Verhältnissen muss der Intraday-Skalar ohne Eingriff einer Grenze dieses Verhältnis zurückgeben.

**Abnahme** Gleichartige Slots mit den Verhältnissen 0,6 oder 1,4 liefern jeweils den entsprechenden Faktor. (UC-0009)

**REQ-LRN-0112 · Eindeutige Intraday-Viertelstunden**

Die Wiederanlaufrekonstruktion muss die aktuell live erfasste Viertelstunde aus der rückwirkenden Stichprobe auslassen.

**Abnahme** Die aktuelle Viertelstunde ist nach Recorder-Wiederanlauf und Live-Sampling genau einmal im Ring vorhanden. (UC-0009)

**REQ-LRN-0114 · Neutraler Intraday-Ausgang bei nicht unterstützter Aggregation**

Eine nicht unterstützte Intraday-Aggregation muss den effektiven Skalar auf neutral setzen.

**Abnahme** Eine NotImplementedError-Ausnahme bei sonst geeigneten Live-Daten hinterlässt Skalar 1. (UC-0009)

**REQ-LRN-0119 · Anhaltendes Schwachlicht**

Bei weniger als acht regulär nutzbaren Viertelstunden darf nur ein aktuelles, lückenloses Schwachlichtfenster nach §9.4 eine gedämpfte Intraday-Korrektur liefern.

**Abnahme** Acht Viertelstunden mit je 20 Wh Messung und 10 Wh Modell ergeben 1,5. Lücken, veraltete Fenster und widersprüchliche Richtungen ergeben 1,0. Die reguläre Aggregation hat Vorrang. (UC-0009)

**REQ-MSR-0001 · Drei Recorderintervalle**

Die Recorder-Rekonstruktion muss je verwendeter Ebene drei eindeutige gültige Fünfminutenwerte für die abgeschlossene Viertelstunde verlangen.

**Abnahme** Zwei gültige Zeilen plus eine Wiederholung ersetzen keine dritte eindeutige Zeile und erlauben für dieses Modul kein Sample. (UC-0009)

**REQ-MSR-0002 · Recorder-Abfragezeitraum**

Die Abfrage der vorzeichenlosen DC-Portwerte muss genau eine Fensterlänge vor dem Tick beginnen und an der letzten abgeschlossenen UTC-Slotgrenze enden.

**Abnahme** Bei einem Tick um 10 Uhr 07 UTC endet die Abfrage um 10 Uhr UTC und ihr ungerundeter Start liegt genau die konfigurierte Fensterdauer vor 10 Uhr 07 UTC. (UC-0009)

**REQ-WTH-0022 · Wetterstatus für Wiederanlauf**

Die Recorder-Rekonstruktion darf nur mit Wetterstatus FRESH oder CACHED erfolgen.

**Abnahme** Bei frischem Wetter werden verfügbare DC-Portstatistiken angefragt und im reinen Physik-Fallback bleibt der Ring ohne rekonstruierte Einträge. (UC-0009)

</details>

Ein exponentiell abklingendes Verhältnis gemessen/prognostiziert der letzten
2–4 h (τ ≈ 90 min), **im k_c-Raum konditioniert** (Geometrie und Saison
herausnormiert), auf die nächsten ~6 h abklingend angewandt.
**Clamp [0,25 … 2,5].** Der Skalar wird **nie persistiert**: nach jedem Neustart
oder Reload beginnt er bei `INTRADAY_NEUTRAL` (1,0).

Verboten ist allein die Persistenz des **Skalars als Zustand**. Die
Messintervalle lassen sich beim Setup mit Wetterstatus FRESH oder CACHED
aus den Recorder-Statistiken der einzelnen DC-Ports rekonstruieren. Jede
verwendete Ebene benötigt je abgeschlossener Viertelstunde drei eindeutige,
gültige Fünfminutenwerte. Messung und Modell verwenden in diesem Intervall
genau dieselben Ebenen. Die aggregierte DC-Anzeige erlaubt keinen Rückschluss
auf die damals verfügbaren Module und dient daher nicht als Ersatz.
Die Mindestabdeckung erfordert 120 Minuten aus verschiedenen verwertbaren Viertelstunden. Bei unzureichenden
Belegen bleibt der Startwert neutral.

**Nichtzirkularität.** Die modellierte Seite ist die **vollständig
vor-intraday-korrigierte** Kurve — exakte Slow-only-Ebenenkurve × nächtlich
eingefrorenem θ-Zellfaktor des Slots (`_day_factor`) —, weder reine RAW-Physik
noch bereits intraday-korrigiert. Die ausgelieferte Kurve ist
`Slow-only × θ × Intraday`; ein Bezug auf RAW ließe Shademap und Intraday
denselben Schattenverlust doppelt korrigieren. Der Intraday-Faktor selbst geht
nie in seine Referenz ein (θ und Slow-only sind für das Sample eingefroren ⇒
keine Zirkularität). Ist die Shademap inaktiv, gilt Slow-only == RAW; ist θ
inaktiv, gilt θ == 1,0.

Die gemessene Seite ist gegen partiellen Kanalausfall abgesichert: fällt ein
Teil der Messkanäle aus, wird die modellierte Seite auf dieselbe Teilmenge
skaliert, statt das Verhältnis in Richtung Ausfallanteil zu drücken.

Für die Aufnahme in den Live-Ring genügen genau 5 Wh modellierte
Slot-Energie (`INTRADAY_MIN_MODELED_WH`). Die Rekonstruktion aus dem
Recorder verlangt mehr als 5 Wh. Die Abfrage der vorzeichenlosen DC-Werte
beginnt exakt eine Fensterlänge vor dem Tick und endet an der letzten
abgeschlossenen UTC-Slotgrenze.

**Clipping ist eine zensierte Messung.** Erreicht eine vollständig gemeterte
Gruppe 95 % ihrer DC-Grenze (`ac_limit_w / konfigurierte Gruppen-eta`), liefert der Live-Sampler kein
Verhältnis für diesen Slot. Fehlen Gruppenkanäle, wird ein laut Modell
geclippter Slot ebenfalls ausgelassen. Bei der Rekonstruktion werden die je Port
überlieferten Fünfminutenspitzen auf Sättigung geprüft. Echte Messdefizite unterhalb der Grenze bleiben bei eindeutigem
Gruppenbezug lernbar: die Referenz ist weiterhin **Slow-only × θ vor dem
letzten Clamp**, damit die gelernte Skalierung den Messwert reproduziert.
Die gemeinsame Policy liegt in `core.intraday.censored_sample`.

**Robustheitsregeln am Sonnenrand.** Der Skalar arbeitet mittags korrekt,
sprang aber morgens/abends unkontrolliert (Live-Befund 2026-08:
Sonnenaufgangs-Transient mit +2,4 kWh Tagesprognose-Überschuss,
Abend-Oszillation 0,39↔1,0, Ein-Tick-Sprung 1,0→0,38). Vier Regeln zügeln ihn:

- **Elevations-Gate an der Sample-Erzeugung** (Live-Sampler und
  Ring-Rekonstruktion gleichermaßen): Samples nur bei Sonnenelevation ≥
  `INTRADAY_MIN_SUN_ELEVATION_DEG` (5°, Slot-Mitte). Darunter ist die
  Haurwitz-Referenz zu grob und das Verhältnis Rauschen — solche Samples
  werden nie erzeugt.
- **Neutral-Boden im Kern:** Samples, bei denen gemessene **und** modellierte
  Slot-Energie unter `INTRADAY_NEUTRAL_FLOOR_WH` (25 Wh ≙ 100 W je 15-min-Slot)
  liegen, bleiben aus der regulären Aggregation ausgeschlossen. Bei
  hoher Modellenergie zählt auch eine sehr niedrige Messung.
- **Energiegewichtung:** das Sample-Gewicht ist `exp(−alter/τ) × modeled_wh`
  (Verhältnis von Summen bleibt). Hochproduktions-Slots dominieren,
  Morgen-/Abend-Slots fallen automatisch heraus.
- **Begrenzter Einzel-Sample-Einfluss:** das Verhältnis jedes verwertbaren
  Samples wird **vor** der gewichteten Aggregation nach oben auf
  `INTRADAY_SCALAR_MAX` (2,5) begrenzt. Ein einzelner korrupter Messframe kann damit nur
  sein gewöhnliches Energie-/Zeitgewicht beitragen und ein gesundes
  Vierstundenfenster nicht mehr allein auf den End-Clamp ziehen; eine über das
  Fenster konsistent hohe Abweichung erreicht die obere Bandkante weiterhin.
  Die Unterseite bleibt bei `measured_kc ≥ 0` unverändert, damit echte
  Nullproduktion nicht künstlich angehoben wird; der End-Clamp schützt den
  resultierenden Fensterskalar weiter bei 0,25.
- **Ratenbegrenzung:** pro Recompute-Tick ändert sich der servierte Skalar um
  höchstens `INTRADAY_MAX_STEP_PER_TICK` (0,15) gegenüber dem Vorgängerwert;
  Startwert nach Reload ist `INTRADAY_NEUTRAL`. Beim 15-min-Tick ist die volle
  Korrektur in ~1,5–2 h erreicht, Ein-Tick-Sprünge verschwinden.

**Schwachlicht.** Bei weniger als acht regulär verwertbaren Viertelstunden darf der
Intraday-Kern einen gedämpften Faktor aus acht lückenlosen gültigen
Viertelstunden bestimmen. Dabei muss die jüngste Viertelstunde die aktuelle
oder unmittelbar vorherige sein. Pro Viertelstunde zählt der jüngste
verwertbare Wert, mit mindestens 12,5 Wh gemessener und mehr als 5 Wh
modellierter DC-Energie. In mindestens fünf der acht Viertelstunden müssen
beide Energien unter 25 Wh liegen. Mindestens sechs Quotienten müssen auf
derselben Seite von eins liegen. Der Faktor liegt auf halber Strecke
zwischen eins und dem auf das bestehende Skalarband begrenzten Median der
einzeln nach oben begrenzten Quotienten. Bei unzureichender Evidenz liefert
die Aggregation eins. Sampler-Gates für Sonnenelevation, Clipping und
DC-Modulbezug sowie Ratenbegrenzung und zeitliches Abklingen gelten weiter.

### §9.5 Schicht 3 — Day-ahead-Bias (RLS)

<a id="req-lrn-0079"></a>
**REQ-LRN-0079** · θ lernt je eindeutiger Wetter- und Sonnenzeitzelle gegen die gemessene Teilmenge der Slow-only-Kurve und wirkt erst nach ausreichendem Training.

[REQ-DIA-0004](requirements/DIA.md#req-dia-0004) [REQ-LRN-0039](requirements/LRN.md#req-lrn-0039) [REQ-LRN-0040](requirements/LRN.md#req-lrn-0040) [REQ-LRN-0041](requirements/LRN.md#req-lrn-0041) [REQ-LRN-0042](requirements/LRN.md#req-lrn-0042) [REQ-LRN-0043](requirements/LRN.md#req-lrn-0043) [REQ-LRN-0044](requirements/LRN.md#req-lrn-0044) [REQ-LRN-0045](requirements/LRN.md#req-lrn-0045) [REQ-LRN-0046](requirements/LRN.md#req-lrn-0046) [REQ-LRN-0083](requirements/LRN.md#req-lrn-0083) [REQ-LRN-0091](requirements/LRN.md#req-lrn-0091) [REQ-LRN-0092](requirements/LRN.md#req-lrn-0092) [REQ-LRN-0093](requirements/LRN.md#req-lrn-0093) [REQ-LRN-0120](requirements/LRN.md#req-lrn-0120) [REQ-LRN-0121](requirements/LRN.md#req-lrn-0121)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0004 · Energiedominante Wetterklasse**

Die stündliche Wetterdiagnose muss bei Zellwechsel die Klasse mit größter DC-Energiesumme und bei Gleichstand die erste Klasse verwenden.

**Abnahme** Eine spätere Klasse mit mehr Modellenergie gewinnt und bei Gleichstand bleibt die erste. (UC-0010)

**REQ-LRN-0039 · RLS je Zelle**

Der Day-ahead-Lerner muss pro Wolkenklasse und solarem Tagesabschnitt einen RLS-Biasfaktor führen.

**Abnahme** Ein Training einer klaren Morgenzelle ändert bei gleicher sonstiger Evidenz den Faktor einer bedeckten Mittagszelle nicht. (UC-0010)

**REQ-LRN-0040 · Einheitliches Stundenlabel**

Bias und Quantile dürfen eine Stunde nur bei vier verwendbaren Viertelstunden mit derselben Wolkenklasse, bei neuen Ausgaben derselben Wetterlage und demselben solaren Tagesabschnitt trainieren.

**Abnahme** Eine Stunde mit drei klaren und einer bedeckten Viertelstunde bleibt für beide Zelltrainings unbenutzt. (UC-0010)

**REQ-LRN-0041 · Passende Bias-Trainingsbasis**

Der Day-ahead-Bias muss gegen exakt gemessene Slow-only-Module vor Anwendung des Biasfaktors lernen.

**Abnahme** Bei einer vorhersagenden Shademap und passenden Messwerten trainiert die Zelle Richtung eins, obwohl RAW von der Messung abweicht. (UC-0010)

**REQ-LRN-0042 · Mindestenergie der Biaszelle**

Eine Biaszelle darf erst bei modellierter Tagesabschnittsenergie oberhalb RLS_MIN_DAY_SECTION_MODELED_WH trainieren.

**Abnahme** Ein Aggregat genau auf der Schwelle ändert n nicht und ein zulässiges Aggregat knapp oberhalb erhöht n. (UC-0010)

**REQ-LRN-0043 · Mindestbelegung der Biaszelle**

Eine Biaszelle muss bis zum Erreichen von RLS_MIN_SAMPLES trainierten Tagen neutral servieren.

**Abnahme** Bei einem Tag unter dem Grenzwert liefert get_bias exakt DAY_AHEAD_BIAS_NEUTRAL und ab dem Grenzwert den gespeicherten Faktor. (UC-0010)

**REQ-LRN-0044 · Biasgrenzen**

Das RLS-Ergebnis muss innerhalb DAY_AHEAD_BIAS_MIN und DAY_AHEAD_BIAS_MAX bleiben.

**Abnahme** Auch eine wiederholt extrem niedrige oder hohe Messung lässt θ nicht unter die untere oder über die obere Bandkante laufen. (UC-0010)

**REQ-LRN-0045 · Deaktivierter Bias**

Ein automatisch durch Drift deaktivierter Day-ahead-Bias darf weder zur Ausgabe beitragen noch weiter trainieren.

**Abnahme** Eine ansonsten geeignete neue Messung lässt die betroffene Biaszelle unverändert und die ausgegebene Kurve behält Faktor eins. (UC-0010)

**REQ-LRN-0046 · Abhängige Lernbasis**

Ein Wechsel der Shademap-Schicht muss die Bias-Kovarianz öffnen und abhängigen Quantilzustand und Drift bei Basiswechsel neu starten.

**Abnahme** Nach Ausschalten der Shademap behält θ seinen Startwert, seine Kovarianz springt zum Anfangswert und der Quantilring ist leer. (UC-0010)

**REQ-LRN-0083 · Gültige Energie für Bias-Anwendung**

Die Bias-Anwendung muss negative oder nicht endliche Eingangsenergien auf null setzen.

**Abnahme** Sowohl −50 Wh als auch NaN ergeben 0 Wh. (UC-0010)

**REQ-LRN-0091 · RLS-Konvergenz**

Ein wiederholt beobachtetes konstantes positives DC-Verhältnis innerhalb des Bias-Bands muss den Bias in der beobachteten Zelle gegen dieses Verhältnis lernen lassen.

**Abnahme** Konstante Verhältnisse von 0,7 und 1,2 ergeben reife, positive Biasfaktoren innerhalb 0,02 des jeweiligen Verhältnisses und stabile endliche Kovarianzen. (UC-0010)

**REQ-LRN-0092 · Ablehnung ungültiger RLS-Beobachtungen**

Das RLS-Training muss Beobachtungen mit fehlender gültiger Energie oder unbekannter Zellklassifikation überspringen.

**Abnahme** Null-Modellenergie, nicht endliche Energie oder eine nicht definierte Klassifikation legen keine neue Zelle an. (UC-0010)

**REQ-LRN-0093 · Unabhängiger RLS-Folgezustand**

Ein RLS-Trainingslauf muss einen neuen Zustand mit unveränderter Schemaversion erzeugen und den Eingabezustand unverändert lassen.

**Abnahme** Nach einem gültigen Beispiel enthält die ursprüngliche Zellentabelle weiter keine Zellen und die Ausgangsversion bleibt erhalten. (UC-0010)

**REQ-LRN-0120 · Begrenzte nächtliche Lernschritte**

Bei ausdrücklich gewählter Schrittbegrenzung muss die nächtliche RLS-Aktualisierung jeder bereits anwendbaren Zelle die Änderung ihres Faktors je akzeptierter Tagesbeobachtung auf ±0,15 begrenzen. Kovarianz, Zählung, Ablehnungsregeln und globales Faktorband bleiben erhalten.

**Abnahme** Nach Wiederöffnung mit θ = 0,5 liefert ein Beobachtungsverhältnis von 1,4 höchstens 0,65. Die Gegenrichtung ist ebenfalls begrenzt. Wiederholte gleichgerichtete Beobachtungen erlauben weitere Anpassungen. Ohne Auswahl sowie für die ersten drei Proben bleibt die bisherige Rekursion erhalten. (UC-0010)

**REQ-LRN-0121 · Ausdrückliche Wahl der Schrittbegrenzung**

Die Option `limit_day_ahead_updates` muss bei bestehenden und neuen Anlagen standardmäßig aus sein. Ihre Änderung muss in Diagnose und Vergleichsserie erkennbar sein und vorhandene Faktoren, Quantile und Geometrie erhalten.

**Abnahme** Nur ein ausdrücklich gesetztes true aktiviert den Schutz. Das Speichern, erneute Öffnen und Deaktivieren erhält die übrigen Einstellungen. Eine alte Anlage behält ohne Auswahl dieselbe Berechnungsidentität. (UC-0010)

</details>

Bias und Quantile lernen nur dann aus einer Stunde, wenn alle vier
verwendbaren Viertelstunden dieselbe Wolkenklasse, bei neuen Ausgaben
dieselbe Wetterlage (§8) und denselben solaren Tagesabschnitt haben. Für die Wetterstatistik der Ausgabe zählt bei einem
Wechsel die Klasse mit der höchsten Summe der prognostizierten DC-Energie
in der Stunde. Bei Gleichstand zählt die erste dieser Klassen. Die
physikalische Offline-Wiedergabe verwendet dieselbe Zuordnung.
Ein reiner Tagesmesswert erlaubt keine Aufteilung auf die verbleibenden
Klassen, wenn die Wechselstunde positive Modellenergie trägt. In diesem
Fall entfällt die Bias-Aktualisierung aus der Tagessumme. Die ausgegebene
Kurve bleibt unverändert. Die Stunden mit wechselnder Lernzelle und die
Schneestunden hält der Snapshot bei Bedarf als `cell_transition_hours`
und `snow_hours` fest. Frühere Archive enthalten diese Angaben nicht.

**Ein RLS-Bias-Skalar θ je Zelle** (`Wolkenklasse|Tagesabschnitt`, §8),
nächtlich trainiert, per Default aktiv, über den Options-Flow abschaltbar.

- **Modellierte Seite des Trainings** ist die **Slow-only-Kurve**
  (Schattenkarte ∘ Physik, ohne Day-ahead-Faktor; `snap.slow_only_hourly_wh`),
  Fallback-Kette Roh → Korrigiert bei inaktiver Slow-Schicht oder Alt-Snapshot.
  θ wird **auf** die schattenkarten-korrigierte Kurve aufgesetzt; ein Training
  gegen die **reine** Roh-Kurve korrigierte denselben Verschattungsfehler
  doppelt, sobald die Schattenkarte lernt. Die Kurve wird vor der Aggregation
  auf die **gemeterten Ebenen** beschränkt (Teilmengen-Regel, §9.1).
- **Trainings-Gate:** eine Zelle trainiert nur, wenn ihre aggregierte
  modellierte Tagesabschnitts-Energie `RLS_MIN_DAY_SECTION_MODELED_WH`
  übersteigt — die Slot-Schwelle `INTRADAY_MIN_MODELED_WH` gilt für
  15-min-Slots, nicht für Tagesabschnitts-Aggregate (ein winterlich dunkler
  Abschnitt trägt keine Bias-Information).
- **Servier-Gate:** eine Zelle wird erst **ab `RLS_MIN_SAMPLES` trainierten
  Tagen** serviert; darunter liefert `BiasState.get_bias` exakt
  `DAY_AHEAD_BIAS_NEUTRAL`.
- **Clamps:** das gelernte θ liegt in
  `[DAY_AHEAD_BIAS_MIN, DAY_AHEAD_BIAS_MAX]`.
- **Optionale Schrittbegrenzung.** Nur die ausdrückliche Wahl von
  `limit_day_ahead_updates` im Optionsdialog aktiviert den Testbetrieb.
  Ab drei zuvor akzeptierten Lerntagen begrenzt das Nachttraining jede
  weitere Änderung auf ±0,15 gegenüber dem vorigen θ. Das gilt auch
  nach Wiederöffnung der Kovarianz. Der globale Faktorbereich bleibt
  verbindlich. Kovarianz und Zähler folgen der bisherigen Rekursion.
  Die ersten drei Beobachtungen, die Ablehnungsregeln und Bootstrap
  bleiben unverändert. Die Option ist standardmäßig aus. Ihr Wechsel
  ändert die Vergleichsserie und erscheint im Lernstatus der Diagnose.
  Er setzt weder Bias noch Quantile, Drift oder Schattenkarte zurück.
- **Vergessensfaktor** λ = `RLS_FORGETTING_FACTOR`.
- Angewandt wird θ **stetig** über die Abschnittsgrenzen (§8).
- Ein vom Drift-Monitor automatisch deaktivierter Day-ahead-Lerner wird weder
  serviert **noch weiter trainiert**. Ändert der Betreiber die Slow-Schicht,
  ändert sich θs Eingabebasis: die Kovarianz wird deshalb wieder geöffnet und
  der abhängige Quantilring geleert; ein Wechsel der Day-ahead-Schicht leert
  den Quantilring ebenfalls. Jeder Basiswechsel setzt die davon betroffenen
  Drift-Streaks zurück.

### §9.6 Schicht 4 — Wechselrichter-η-Kalibrierung

<a id="req-lrn-0080"></a>
**REQ-LRN-0080** · Die an den AC-Zähler gebundene η-Kalibrierung verwendet vollständige AC/DC-Messpaare ab 100 W DC mit ausreichendem Abstand zur Gruppengrenze.

[REQ-LRN-0047](requirements/LRN.md#req-lrn-0047) [REQ-LRN-0048](requirements/LRN.md#req-lrn-0048) [REQ-LRN-0049](requirements/LRN.md#req-lrn-0049) [REQ-LRN-0050](requirements/LRN.md#req-lrn-0050) [REQ-LRN-0051](requirements/LRN.md#req-lrn-0051) [REQ-LRN-0052](requirements/LRN.md#req-lrn-0052) [REQ-LRN-0053](requirements/LRN.md#req-lrn-0053) [REQ-LRN-0099](requirements/LRN.md#req-lrn-0099) [REQ-LRN-0100](requirements/LRN.md#req-lrn-0100) [REQ-LRN-0101](requirements/LRN.md#req-lrn-0101) [REQ-LRN-0102](requirements/LRN.md#req-lrn-0102) [REQ-LRN-0103](requirements/LRN.md#req-lrn-0103) [REQ-LRN-0108](requirements/LRN.md#req-lrn-0108) [REQ-LRN-0111](requirements/LRN.md#req-lrn-0111)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-LRN-0047 · Gepaarte Eta-Kalibrierung**

Die Integration muss standortweit den Wechselrichterwirkungsgrad als adaptiven EMA stündlicher gepaarter Gesamt-AC-zu-Gesamt-DC-Verhältnisse lernen.

**Abnahme** Bei einer zulässigen ersten Stunde mit 480 Wh AC und 500 Wh DC beträgt die erste Schätzung 0,96. (UC-0010)

**REQ-LRN-0048 · Gruppenweiser Eta-Clip-Ausschluss**

Die Eta-Kalibrierung muss eine Stunde auslassen, sobald eine Gruppe 90 Prozent ihrer AC-Grenze erreicht.

**Abnahme** Eine Gruppe an der 90-Prozent-Grenze sperrt die Probe trotz deutlicher Reserve in einer anderen Gruppe. (UC-0010)

**REQ-LRN-0049 · Mindestlast für Eta**

Die Eta-Kalibrierung muss mindestens 100 W summierte DC-Leistung in der Stunde verlangen.

**Abnahme** Eine sonst gültige Probe bei genau 100 W wird verwendet und eine bei 99,9 W nicht. (UC-0010)

**REQ-LRN-0050 · Vollständiger Eta-Nenner**

Die Eta-Kalibrierung muss je Paar vollständige DC-Messwerte aller Module verlangen.

**Abnahme** Der Ausfall eines DC-Ports unterbindet das Lernen aus der betroffenen Stunde trotz vorhandener AC-Messung. (UC-0010)

**REQ-LRN-0051 · Plausibler Eta-Bereich**

Die Eta-Kalibrierung muss Messverhältnisse außerhalb 0,90 bis 0,99 verwerfen.

**Abnahme** Ein Verhältnis 1,01 erhöht die Stichprobenzahl nicht und lässt einen zuvor gültigen Eta-Wert unverändert. (UC-0010)

**REQ-LRN-0052 · Eta-Mindestbelegung**

Gelerntes Eta darf erst ab zwanzig geeigneten Stunden statt des konfigurierten Wirkungsgrads angewandt werden.

**Abnahme** Bei n gleich 19 gilt das Gruppen-Eta und bei n gleich 20 der gültig gelernte Wert. (UC-0010)

**REQ-LRN-0053 · Quellenbezogene Eta-Evidenz**

Der Eta-Lernzustand muss an die AC-Quelle einschließlich deren Vorzeichenkonvention gebunden sein.

**Abnahme** Das Ersetzen der Quelle oder Ändern der Polarität setzt die wirksame Eta-Evidenz auf den Konfigurationswert zurück und verarbeitet Lernzeitpunkte unabhängig für die neue Quelle. (UC-0010)

**REQ-LRN-0099 · Verwertbare Eta-Beobachtung**

Ein Eta-Beobachtungsquotient muss auf einem endlichen AC- und positiven endlichen DC-Paar beruhen.

**Abnahme** Negative oder fehlende DC-Energie und NaN beziehungsweise Unendlich werden verworfen. (UC-0010)

**REQ-LRN-0100 · Eta-Quotient vor Evidenzfilter**

Die Zulässigkeitsprüfung einer gepaarten Eta-Stunde muss den ungeklemmten Quotienten an den späteren Plausibilitätsfilter übergeben.

**Abnahme** Ein unterlastungsfreies und ungeclipptes Paar mit einem Verhältnis von 0,5 liefert den Quotienten 0,5, der die anschließende Evidenzprüfung nicht besteht. (UC-0010)

**REQ-LRN-0101 · Eta-Arithmetik beim Lernen**

Die Eta-Kalibrierung muss den ersten gültigen Wert als Startwert nehmen, die ersten zehn Werte arithmetisch mitteln und anschließend mit Faktor 0,1 exponentiell gewichten.

**Abnahme** Zehn gleiche Werte erhalten das Niveau und nach dem elften Messwert entspricht der Schritt zehn Prozent der Differenz. (UC-0010)

**REQ-LRN-0102 · Keine Eta-Änderung ohne Evidenz**

Eine Eta-Aktualisierung muss ohne verwertbaren Quotienten den unveränderten Zustand zurückgeben.

**Abnahme** Leere, nicht endliche oder fehlerhaft geformte Beobachtungen erhöhen die Zahl gültiger Beobachtungen nicht. (UC-0010)

**REQ-LRN-0103 · Geklemmtes Eta bei Laden und Ausgabe**

Das gelernte Eta muss in der Ausgabe und nach Aktualisierung im zulässigen Wirkungsgradband bleiben.

**Abnahme** Ein gespeicherter Wert außerhalb des Bands wird beim Servieren begrenzt, und ein gültiges neues Sample bringt den gespeicherten Wert in das Band. (UC-0010)

**REQ-LRN-0108 · Wirkungsgrad in Kurven-Audit und Archiv**

Das Kurven-Audit muss die Herkunft des angewandten Wirkungsgrads nennen. Das Archiv muss die ausgegebene AC-Kurve und bei gemeinsamem Wirkungsgrad dessen Wert bewahren.

**Abnahme** Bei unterschiedlichen Gruppenwirkungsgraden meldet das Audit mixed_config, bei einheitlicher Konfiguration config. Die Archivabfrage liefert dieselbe AC-Kurve und kennzeichnet den gespeicherten η-Wert mit snapshot oder einen fehlenden gemeinsamen Wert mit unavailable. (UC-0010)

**REQ-LRN-0111 · Unabhängige Eta-Fehlerbehandlung**

Ein Fehler beim Lesen der AC-Stundenmessung darf die bestehende Eta-Kalibrierung nicht verändern.

**Abnahme** Eine Recorder-Exception belässt den zuvor gültigen Kalibrierungszustand unverändert. (UC-0010)

</details>

Ein **einzelner** gelernter Skalar η_inv je Anlage, kalibriert gegen den
**Gesamt-AC-Zähler** (`ac_actual_entity`, optional invertiert über
`ac_actual_invert`). Es ist eine EMA (α 0,10, adaptiver Warm-up) der
**stündlichen** Verhältnisse `gemessene AC-Leistung / gemessene DC-Leistung`, aber nur über
**kalibrierfähige** Stunden:

- **ungeclippt je Gruppe** — `η_group · Σ DC_group` muss für **jede**
  konfigurierte Gruppe unter 90 % ihrer eigenen AC-Obergrenze liegen. Freie
  Kapazität einer Gruppe darf eine clipnahe Schwestergruppe nicht maskieren;
  eine Anlage ohne Gruppen hat keine modellierte Clip-Grenze und passiert
  dieses Gate;
- ab einer **Mindestlast** (Σ DC ≥ 100 W, sonst verzerren
  Wechselrichter-Eigenverbrauch und MPPT-Startschwelle das Verhältnis).

Da der AC-Zähler die **gesamte Anlage** misst, ist Kalibrierung nur erlaubt,
wenn jede Ebene einen vollständigen DC-Messkanal besitzt; pro Stunde zählt nur
die Schnittmenge, in der **jeder** Kanal einen Wert hat. Ein partieller
DC-Nenner würde η systematisch nach oben treiben.

Verhältnisse außerhalb **[0,90 … 0,99]** werden **verworfen** (kein plausibles
Wechselrichter-η — etwa ein Zähler, der auch Hauslast sieht oder netto
verrechnet). Erst nach **≥ 20** kalibrierfähigen Stunden wird das gelernte η
vertraut. Die Kalibrierung und ihre bereits verarbeiteten Tage gehören zum konfigurierten
AC-Zähler einschließlich seiner Vorzeichenkonvention. Wird er ersetzt oder entfernt,
gelten die Gruppenwirkungsgrade aus der Konfiguration. Einen älteren Lernstand ohne
gespeicherte Quellkennung übernimmt die Integration nur, wenn die HA-Eintragshistorie
eine unveränderte Konfiguration belegt. Bei unklarer Herkunft sichert der erste neue
Lernschritt den bisherigen Wert, die Stichprobenzahl und den begrenzten Datumsring
gemeinsam unter `inverter_cal_unverified_legacy`.

Ohne passende AC-Bindung oder bei zu wenigen Stichproben gilt das
konfigurierte bzw. Default-η. Ein einzelner Ausreißer steuert keine Probe
bei und entwertet ein bereits nutzbares η nicht. DC-Lernen und
DC-Scoreboard bleiben unberührt. `InverterCalState` (`eta`, `n`) lädt
validate-and-clamp wie die übrigen Lerner und reitet **nicht** auf dem
Rollback-Ring (selbst-gatend).

### §9.7 Nächtlicher Trainingsjob

<a id="req-lrn-0081"></a>
**REQ-LRN-0081** · Der Nachtlauf verarbeitet abgeschlossene Ortstage in Reihenfolge und trennt Nachmessung und Bewertung vom jeweils einmaligen Lernen.

[REQ-EVA-0001](requirements/EVA.md#req-eva-0001) [REQ-LRN-0054](requirements/LRN.md#req-lrn-0054) [REQ-LRN-0055](requirements/LRN.md#req-lrn-0055) [REQ-LRN-0056](requirements/LRN.md#req-lrn-0056) [REQ-LRN-0057](requirements/LRN.md#req-lrn-0057) [REQ-LRN-0058](requirements/LRN.md#req-lrn-0058) [REQ-LRN-0059](requirements/LRN.md#req-lrn-0059) [REQ-LRN-0060](requirements/LRN.md#req-lrn-0060) [REQ-LRN-0061](requirements/LRN.md#req-lrn-0061) [REQ-LRN-0062](requirements/LRN.md#req-lrn-0062) [REQ-LRN-0063](requirements/LRN.md#req-lrn-0063) [REQ-LRN-0064](requirements/LRN.md#req-lrn-0064) [REQ-MSR-0003](requirements/MSR.md#req-msr-0003) [REQ-MSR-0004](requirements/MSR.md#req-msr-0004) [REQ-MSR-0005](requirements/MSR.md#req-msr-0005) [REQ-MSR-0006](requirements/MSR.md#req-msr-0006) [REQ-MSR-0007](requirements/MSR.md#req-msr-0007) [REQ-MSR-0016](requirements/MSR.md#req-msr-0016)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-EVA-0001 · Ergänzende DC-Intervallprüfung**

Der Nachtlauf muss im Nachholfenster DC-Fünfminutenbelege auch bei vorhandenen vollständigen DC-Stunden für Zusatzwertungen erneut lesen.

**Abnahme** Eine beim Erstlauf unbelegte und beim zweiten Lauf verfügbare Fünfminutenphase wird ergänzt, ohne bereits trainierte Lernwerte oder Eta zu verändern. (UC-0010)

**REQ-LRN-0054 · Entkoppelte Nachtverarbeitung**

Der Nachtjob muss die archivierte Ausgabe mit den Belegen des abgeschlossenen Zieltags verarbeiten und seine Teilschritte unabhängig ausführen.

**Abnahme** Ein vorzeitig fehlschlagender Trainingsschritt verhindert weder die Verarbeitung späterer Tage noch die unabhängig mögliche Wertung. (UC-0010)

**REQ-LRN-0055 · Vollständige Site-Stunden**

Eine Site-Iststunde muss auf der Schnittmenge der Stunden aller konfigurierten DC-Kanäle beruhen.

**Abnahme** Fehlt in einer von zwei konfigurierten Messreihen ein Stundenwert, fällt die komplette Site-Iststunde weg und ein fremder Altkanal ersetzt den fehlenden Wert nicht. (UC-0010)

**REQ-LRN-0056 · Tageslichtabdeckung**

Die Nachtverarbeitung muss für die Tagesabdeckung ausschließlich geometrisch erwartete Tageslichtstunden des lokalen Zieltags zählen.

**Abnahme** Zusätzliche vollständige Nachtstunden gleichen eine fehlende erwartete Tageslichtstunde nicht aus. (UC-0010)

**REQ-LRN-0057 · Belegte Modellstunden**

Für neue Lerndaten muss die archivierte Stunde vier bekannte Wetterviertelstunden und verifizierte Messung belegen.

**Abnahme** Eine Modellstunde mit nur drei bekannten Viertelstunden wird auch bei vollständiger Recordermessung nicht neu trainiert oder bewertet. (UC-0010)

**REQ-LRN-0058 · Kompatible Modellidentität**

Die Nachtverarbeitung muss Ausgaben mit unpassender oder ungültiger Modellidentität für prognosebezogenes Training und Drift sperren.

**Abnahme** Nach Geometriewechsel oder bei ungültigem gespeicherten Hash bleiben Lerner und neue Driftbeobachtungen von der alten Ausgabe unberührt. (UC-0010)

**REQ-LRN-0059 · Kompatible Korrekturbasis**

Die Nachtverarbeitung muss die bei Ausgabe freigegebenen Korrekturschichten als Lernbasis festhalten.

**Abnahme** Wird die Korrekturbasis nach Ausgabe gewechselt, kann die alte Ausgabe noch zur Bewertung, aber nicht mehr zum Nachtraining oder Driftupdate beitragen. (UC-0010)

**REQ-LRN-0060 · Nachholfenster**

Das Nachttraining muss die letzten drei abgeschlossenen lokalen Tage bis gestern in aufsteigender Datumsfolge auf offene Teilschritte prüfen.

**Abnahme** Eine offene ältere Lücke wird trotz neuerem verarbeiteten Tag erneut geprüft und ein vier Tage alter Ausfall bleibt außerhalb des Fensters. (UC-0010)

**REQ-LRN-0061 · Idempotente Teilschritte**

Jeder erfolgreich abgeschlossene Lernteilschritt darf pro Zieldatum nur einmal in seinen Lernzustand einfließen.

**Abnahme** Ein nachträglich vollständiger Recorderabruf kann die Wertung ergänzen, ohne bereits trainierte Bias-, Shademap- oder Eta-Zustände erneut zu aktualisieren. (UC-0010)

**REQ-LRN-0062 · Effektiver Ausgabezeitpunkt**

Die Nachtverarbeitung muss für Ausgabeeignung den Zeitpunkt der ursprünglichen wirksamen Ausgabe verwenden.

**Abnahme** Eine früh ausgegebene Kurve bleibt bei später Archivsicherung geeignet und eine erstmals nach 06 Uhr lokal ausgegebene Kurve bleibt archiviert, ohne für Day-ahead oder Scoreboard zu zählen. (UC-0010)

**REQ-LRN-0063 · Produktion vor Ausgabe**

Nachgewiesene Produktion vor effektiver Ausgabe muss neues Day-ahead-Lernen, Drift und Score ausschließen.

**Abnahme** Ein späterer positiver Messnachtrag vor Ausgabe entfernt vorhandenen Score, Driftwert und zugehörigen Verlustbeleg. (UC-0010)

**REQ-LRN-0064 · Ungeklärter Mitternachtsrand**

Die Nachtverarbeitung muss bei ungeklärtem Produktionsbeginn im führenden Ortsmitternachtsfragment neue Lern- und Wertungsschritte zurückstellen.

**Abnahme** Ein altes Archiv ohne ausreichenden Beleg verliert bestehende Wertungen nicht und eine später wieder vollständig belegte Nullenergie vor Ausgabe kann neu bewertet werden. (UC-0010)

**REQ-MSR-0003 · Gültige Leistungsdimension**

Der Recorder-Leser muss statistische arithmetische Mittel mit nach Watt konvertierbarer Leistungseinheit verlangen.

**Abnahme** Ein bei Abfrage nach Watt zurückgelieferter Energiesensor mit Einheit Wh erzeugt keine Leistungslabels. (UC-0010)

**REQ-MSR-0004 · Zwölf gültige Fünfminutenwerte**

Eine UTC-Stunde muss je gemessenem Port aus zwölf verschiedenen gültigen Fünfminutenwerten auf dem vorgesehenen Raster gebildet werden.

**Abnahme** Elf Buckets und ein Duplikat erzeugen keinen Stundenwert, zwölf Buckets mit 120 W gemittelter Leistung ergeben 120 Wh. (UC-0010)

**REQ-MSR-0005 · Gültige Bucket-Grenzen**

Die DC-Fünfminutenstatistik muss endliche geordnete Minimal-, Mittel- und Maximalwerte zwischen null und 1,25 mal Modul-Wp enthalten.

**Abnahme** Ein Mittelwert genau einen Gleitkommaschritt außerhalb der geordneten Extremwerte wird auf die nahe Grenze korrigiert und eine größere Abweichung verwirft das Intervall. (UC-0010)

**REQ-MSR-0006 · Ortsmitternachtsränder**

Bei gebrochenem UTC-Offset muss die lokale Tagesenergie aus anteiligen Bucket-Beiträgen an beiden Ortsmitternachten gebildet werden.

**Abnahme** Ein von Ortsmitternacht geschnittener Fünfminutenwert zählt nur mit seiner Überlappungsdauer zur lokalen Tagesenergie, während UTC-Stunden vollständig bleiben. (UC-0010)

**REQ-MSR-0007 · Sekunden und Millisekunden**

Numerische Recorder-Startzeitpunkte müssen nach ihrer Größenordnung korrekt als Unix-Sekunden oder Unix-Millisekunden gelesen werden.

**Abnahme** Sekunden- und Millisekundenrepräsentation desselben Zeitpunktes ergeben denselben UTC-Stundenschlüssel. (UC-0010)

**REQ-MSR-0016 · Unbekannter Abdeckungsnenner bei statistischer Auswertung**

Die interne Messwertreduktion darf ohne übergebene Tageslichtgrenze keine Coverage-Schwelle erfinden.

**Abnahme** Ein kurzer Satz sonst gültiger Stunden wird bei unbekannter Tageslichtgrenze mit seiner belegten Energie zurückgegeben. (UC-0010)

</details>

Auch bei vollständigen DC-Stunden liest der Nachtlauf im Nachholfenster
die Fünfminutenwerte für zulässige DC-Intervall- und Phasenvergleiche erneut.
Dieser zusätzliche Abruf ändert weder Trainingswerte noch η. Auch teilweise
abgelaufene Historie oder ein fehlender Port lassen bisher gewertete
DC-Stunden und Phasen bestehen, solange kein Gegenbeleg vorliegt.
Das gilt auch bei erfüllter Tagesabdeckung, wenn allein der Verlust
zuvor gewerteter Intervalle einen Produktionseinbruch vortäuscht.
Maßgeblich sind pro Modul auch die Fünfminutenwerte aus angebrochenen
Stunden. Bei inneren Lücken speichert der Bericht intern zusätzlich die
belegten Positionen, ohne einzelne Messwerte. Für ältere lückenhafte
Berichte ohne gültigen Positionsbeleg klärt eine vollständige Nachmessung
zwischen erstem und letztem Intervall die Abdeckung.
Vollständig nachgemessene Nullstunden können aus der Menge der
Produktionsstunden herausfallen. Doppelte Intervalle und nachträglich
belegte Produktion vor Ausgabe
korrigieren die Zusatzwertungen nach §15.2.

Das Ausgabeprotokoll nennt die wirksame Korrektur (`correction_source`).
`learning_basis_sha256` beschreibt die bei Berechnung freigegebenen
Korrekturschichten einschließlich Deaktivierung durch Drift, temporärer
Sperre und rein physikalischem Modus. Ein späterer Wechsel dieser Basis
sperrt Nachtraining und Drift-Updates mit der alten Ausgabe. Die Bewertung
der damals ausgegebenen Energie bleibt unabhängig davon möglich. Änderungen
einzelner gelernter Werte sind kein Wechsel der Schichtkonfiguration.

Ein gespeicherter Zwölf-Intervall-Beleg allein bestätigt die Dimension der
Messung nicht. Erst ein erfolgreicher Recorder-Abruf mit validierter Leistung
belegt zusätzlich `power_verified`. Ältere Reihen bleiben lesbar. Vor einer
neuen Verwendung für Lernen, Bewertung oder den Nachweis einer verfrühten
Produktion muss ein erneuter Abruf mindestens dieselben Stunden belegen.
Ein unvollständiger Abruf wertet alte Werte nicht auf. Bereits gewertete Tage
behalten bei fehlendem Einheitenbeleg ihre ursprüngliche Wertung.

- **Einheiten.** Die Leistungsleser für Nachtlauf, Tagesprojektion, Intraday,
  Bootstrap und Kartenhistorie prüfen vor dem Lesen die Metadaten der
  angeforderten Statistiken. Nur arithmetische Mittel mit nach Watt
  konvertierbarer Leistungseinheit sind zulässig. Die angeforderte Umrechnung
  nach W allein belegt keine Leistungsdimension. Fehlerhafte Quellen liefern
  keinen Ersatzwert. Die Kartenhistorie nennt Ablehnungsgründe in
  `rejected_sources` nur für weiterhin lesbare Quellen. AC kann vorzeichenbehaftet sein. Energiezähler werden
  getrennt als Zählerdifferenzen ausgewertet.
- **Quelle** sind die Fünfminutenstatistiken des Recorders je Messkanal. Eine DC-Stunde braucht zwölf verschiedene Fünfminutenwerte auf dem erwarteten UTC-Raster je Port. In jedem Bucket müssen Minimum, Mittelwert und Maximum endlich und geordnet sein, bei DC innerhalb von 0 bis 1,25 × Modul-Wp. Liegt der Mittelwert genau einen darstellbaren Gleitkommaschritt außerhalb der geordneten Extremwerte, gilt der nähere Grenzwert. Größere Abweichungen und doppelte Zeitstempel machen das Intervall unbrauchbar. AC-Paare für die η-Kalibrierung benötigen denselben Nachweis am AC-Zähler. Die Stundenenergie in Wh ist die Summe der zwölf mittleren Leistungen in Watt geteilt durch zwölf. Bei gebrochenen UTC-Offsets zählen die Fünfminutenintervalle an beiden Ortsmitternachten anteilig zum tatsächlichen lokalen Messtag. Bei möglicher oder beobachteter Produktion am Ortsmitternachtsrand braucht die Tagesbewertung einen gesonderten Fünfminuten-Abdeckungsnachweis (`verified_local_day_edges`). Stundenvergleiche verwenden weiterhin vollständige UTC-Stunden.
- Im Archiv belegt `complete_weather_hours` die Stunden mit vier bekannten Viertelstunden. Der Nachtjob unterscheidet fehlende Belege älterer Archive von einer ausdrücklich leeren Menge. Er bewahrt deren Verlauf. Neue Lerndaten benötigen die Positivnachweise der Ausgabe und der Messung (`verified_five_minute_actuals`).
- Für Bias, Shademap, Quantile und die zugehörigen Schutzmechanismen müssen
  der archivierte Konfigurationshash und die Modellkennung zur aktuellen
  Berechnungsgrundlage passen, sofern sie vorliegen. Erkennt der Store einen
  Wechsel zwischen zwei bekannten Konfigurationsfingerprints, merkt er sich
  dies auch über einen Neustart. Ab dann brauchen ältere Ausgaben für diese
  Lernschritte einen passenden Konfigurationshash. Eine vorhandene ungültige
  Identität sperrt das Training. Beim Start und im Nachtjob werden bestehende
  Drifteinträge und die Ursache einer temporären Trainingssperre gegen die
  zugehörigen archivierten Ausgaben geprüft. Nachweislich unpassende Beiträge
  werden aus dem aktuellen Driftzustand entfernt. Ein übersprungener Tag
  bleibt für das Training offen. Das Scoreboard kann die damals ausgegebene
  Kurve bei passender Messbasis weiterhin bewerten. Die η-Kalibrierung
  verwendet ihre eigenen gepaarten AC-/DC-Messwerte.
- **Stunden-Schnittmenge:** Eine Site-Stunde entsteht nur aus der Schnittmenge,
  in der **jeder konfigurierte Messkanal** einen Wert trägt. Einzelne fehlende
  Ports werden weder als partieller Site-Wert summiert noch als 0-Wh-Label
  trainiert; unerwartete Altkanäle im Store werden ignoriert.
- **Tagesabdeckung** zählt ausschließlich Recorder-Stunden, deren UTC-Schlüssel
  zu einer geometrisch erwarteten Tageslichtstunde dieses lokalen Tages gehört.
  Nachtzeilen können eine Tageslichtlücke nicht auffüllen.
- **Idempotent, datums-gekeyt:** ein Tag wird nie doppelt trainiert; der Job ist
  gefahrlos mehrfach ausführbar.
- **Nachholfenster:** alle `NIGHTLY_CATCHUP_MAX_DAYS` (3) abgeschlossenen
  lokalen Tage bis einschließlich gestern, ältester zuerst. Auch ältere
  Lücken vor einem neueren erfassten Tag werden erneut geprüft. Actuals,
  DC-Training und Inverterkalibrierung haben unabhängige Datumsmarker; eine
  erfolgreiche Teilstufe bedeutet nicht, dass alle anderen erledigt sind. Fehlende Messstunden werden innerhalb des Fensters erneut angefragt. Vor dem Recorder-Abgleich prüft der Nachtjob den vorhandenen verifizierten Messstand auf Produktion vor der effektiven Ausgabezeit. Diese Chronologie kann auch aus älteren Messstunden ohne gespeicherte Entitätsbindung folgen. Der bestätigte Beleg bleibt bei späterem Austausch der Messdaten erhalten. Ein vollständigerer Nachtrag kann Scoreboard und Drift berichtigen. Bereits vorgenommene Lern- und η-Schritte werden dadurch nicht wiederholt.
  Die Gesundheitsdiagnostik bleibt chronologisch: nachgelieferte ältere
  Ist-Werte überschreiben keinen bereits gespeicherten neueren Befund.
- **Ausfall jenseits des Fensters bleibt ungelernt.** Für ältere fehlende
  Tage ist ein Bootstrap (§12) erforderlich. Auf frischen Installationen
  kann das feste Fenster vor den Installationsbeginn reichen (§10).
- **Zeitstempel-Semantik der Ist-Werte (kritisch):** numerische `start`-Werte
  einer Statistikzeile werden **nach Größenordnung** disambiguiert
  (`_actuals._EPOCH_MS_THRESHOLD`: darüber Millisekunden = WebSocket-Format,
  darunter Sekunden = In-Process-`statistics_during_period`). Die Fehldeutung
  Sekunden-als-Millisekunden faltet alle Stunden eines Tages auf **einen**
  1970-Schlüssel, worauf das Tages-Vollständigkeitsgate jeden Tag verwirft und
  **jedes** nächtliche Lernen still verhungert (Day-ahead-Bias, Shademap,
  Quantile, Scoreboard, Drift-Monitor gleichzeitig). Dieselbe Prüfung gilt
  gleichlautend für `scripts/backfill.py` und den In-Process-Re-Bootstrap
  (§12.2); sie ist regressionsgetestet (§21).
- Jeder Teilschritt ist so gekapselt, dass ein einzelner Fehlschlag weder den
  Rest abbricht noch Home Assistant beeinträchtigt.

Der Nachtjob verwendet die effektive Ausgabezeit der eingefrorenen Kurve. Ausgaben nach 06:00 Uhr Ortszeit oder nach Beginn einer bereits produzierenden Zielstunde bleiben im Archiv. Bei gebrochenem UTC-Offset belegt auch der erste positive Mess- oder Prognosewert im führenden Ortsmitternachtsfragment den Produktionsbeginn. Diese Ausgaben sind für Day-ahead-Lerner, Quantile, Drift und Scoreboard ungeeignet. Belegt ein Messnachtrag eine verspätete Ausgabe, entfernt der Nachtjob Score, Drift-Messwerte und den datierten Verlustbeleg. Der Beleg bleibt an Datum und effektiven Ausgabezeitpunkt gebunden, auch wenn später eine andere Messquelle verwendet wird. Bei Altarchiven mit unentscheidbarem Produktionsbeginn im Ortsmitternachtsfragment bleiben neue Lern- und Score-Schritte zurückgestellt. Eine Ausgabe bis Ortsmitternacht oder mit nachweislich energiefreiem Prognoserand vor der Ausgabe kann weiterhin bewertet werden. Der Nachweis stammt aus der lückenlos archivierten Randprognose oder aus der Energiebilanz vollständig belegter Orts-Tages- und innerer UTC-Stundenwerte für RAW und korrigiert. Im älteren Archivformat belegen ein vollständig abgedeckter Ortstag und der erste positive Viertelstundenbeginn im führenden Fragment gemeinsam den Nullertrag davor. Sonnenhöhe, eine Zeitmarke ohne vollständige Abdeckung und Zeitmarken außerhalb des führenden Fragments liefern keinen solchen Nachweis. Ungeklärte Randprognosen erzeugen keinen bleibenden Verspätungsbeleg. Bereits gespeicherte Wertungen, verbrauchte Lernschritte und bestehende Abschaltungen bleiben bei unentscheidbarer Evidenz erhalten. Das Kalibrieren des Wechselrichterwirkungsgrads verwendet ausschließlich gepaarte AC/DC-Messungen.

### §9.8 Schutzmechanismen

<a id="req-lrn-0082"></a>
**REQ-LRN-0082** · Unplausible Messungen und Produktionsausfall sperren das Training, anhaltende Drift kann die betroffene Schicht abschalten und zurücksetzen.

[REQ-DIA-0005](requirements/DIA.md#req-dia-0005) [REQ-EVA-0002](requirements/EVA.md#req-eva-0002) [REQ-EVA-0003](requirements/EVA.md#req-eva-0003) [REQ-LRN-0065](requirements/LRN.md#req-lrn-0065) [REQ-LRN-0066](requirements/LRN.md#req-lrn-0066) [REQ-LRN-0067](requirements/LRN.md#req-lrn-0067) [REQ-LRN-0068](requirements/LRN.md#req-lrn-0068) [REQ-LRN-0069](requirements/LRN.md#req-lrn-0069) [REQ-LRN-0070](requirements/LRN.md#req-lrn-0070) [REQ-LRN-0071](requirements/LRN.md#req-lrn-0071) [REQ-LRN-0110](requirements/LRN.md#req-lrn-0110) [REQ-LRN-0113](requirements/LRN.md#req-lrn-0113) [REQ-LRN-0117](requirements/LRN.md#req-lrn-0117) [REQ-MSR-0008](requirements/MSR.md#req-msr-0008) [REQ-STO-0002](requirements/STO.md#req-sto-0002)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0005 · Persistente Driftwarnung**

Die automatische Abschaltung muss ein persistentes und an den Entry gebundenes Repair-Issue erzeugen.

**Abnahme** Nach Abschalten des Day-ahead-Lerners und anschließendem Neustart bleibt das Issue mit historischem Fast-Key für den betroffenen Entry sichtbar. (UC-0010)

**REQ-EVA-0002 · Drift als Stunden-MAE**

Der Drift-Monitor muss einen rollierenden Stunden-MAE für RAW, Slow-only und korrigiert über vollständige relevante Tageslichtstunden berechnen.

**Abnahme** Zwei Stundenfehler plus 100 Wh und minus 100 Wh ergeben einen mittleren absoluten Fehler von 100 Wh und einen Tagesbias von null. (UC-0010)

**REQ-EVA-0003 · Vollständige Prognosefehler**

Der Drift-Monitor muss vollständige Stunden mit positiver Messung auch bei Modellwert null berücksichtigen.

**Abnahme** Eine Stunde mit 0 Wh Prognose und 90 Wh gemessener Produktion trägt 90 Wh absoluten Fehler bei. (UC-0010)

**REQ-LRN-0065 · Schutz vor falschen Labels**

Ein eingefrorener positiver Messwert, verletzte Energie-Monotonie, Messkanalausfall oder ein unplausibler Stundenwert muss den ganzen Tag für beide geometrischen Lerner sperren.

**Abnahme** Ein Tag mit einem konfigurierten Kanal ohne verwertbare Tagesabdeckung verändert weder Shademap noch Day-ahead-Bias. (UC-0010)

**REQ-LRN-0066 · Eingefrorene Werte und Lücken**

Die Erkennung eingefrorener Stundenwerte muss bei jeder fehlenden UTC-Stunde eine neue Serie beginnen.

**Abnahme** Zwei durch eine Lücke getrennte gleiche positive Serien unterhalb des Grenzwerts lösen gemeinsam keine Freeze-Markierung aus. (UC-0010)

**REQ-LRN-0067 · Datierte Verlustserie**

Die automatische Drift-Abschaltung muss auf belegten Verlusturteilen für aufeinanderfolgende lokale Kalendertage beruhen.

**Abnahme** Eine Lücke im Verlustkalender unterbricht die Serie und ein alter undatierter Zähler reicht nicht zur Abschaltung. (UC-0010)

**REQ-LRN-0068 · Schichtbezogene Drift**

Ein Verlust soll nur der Schicht zugerechnet werden, deren Kurve ihre eigene Referenz relativ und absolut ausreichend verfehlt.

**Abnahme** Verliert korrigiert gegen Slow-only, während Slow-only RAW übertrifft, verschlechtert sich allein die Day-ahead-Verlustfolge. (UC-0010)

**REQ-LRN-0069 · Automatischer Rücksetzpunkt**

Eine automatisch abgeschaltete Schicht muss den letzten belegten Zustand vor der Verlustserie wiederherstellen und den Quantilring leeren.

**Abnahme** Beim ausgelösten Rollback entspricht die abgeschaltete Schicht dem Snapshot vor dem ersten Verlusttag und der Quantilring ist leer. (UC-0010)

**REQ-LRN-0070 · Persistente Kollapssperre**

Ein Anlagenkollaps muss den Tag für persistente geometrische Lerner, Quantile, Drift und Score sperren.

**Abnahme** Bei nahezu null auf allen Messkanälen und hoher Prognose bleiben diese Zustände unverändert, auch nach einem Neustart vor Tagesende. (UC-0010)

**REQ-LRN-0071 · Manueller gemeinsamer Rollback**

Die Rollback-Aktion muss Bias, Shademap und Quantilzustand auf denselben gespeicherten Stand zurücksetzen.

**Abnahme** Nach Aufruf entsprechen diese drei Zustände dem gewählten Ring-Snapshot und Eta, Intraday sowie Laufzeitschalter behalten ihre aktuellen Werte. (UC-0010)

**REQ-LRN-0110 · Begrenzte Drift-Evidenz**

Die Drift-Auswertung muss die gespeicherten Tagesfehler auf das festgelegte Rückblickfenster beschränken.

**Abnahme** Nach mehr ausgewerteten Tagen als DRIFT_WINDOW_DAYS enthält der Zustand höchstens DRIFT_WINDOW_DAYS Einträge. (UC-0010)

**REQ-LRN-0113 · Rollback ohne Rücksetzpunkt**

Ein manueller Lerner-Rollback muss ohne vorhandenen Rücksetzpunkt einen Fehler melden.

**Abnahme** Der Aufruf bei leerem Snapshot-Ring löst ValueError aus. (UC-0010)

**REQ-LRN-0117 · Positive eingefrorene Messreihe**

Die Frozen-Erkennung muss eine hinreichend lange gleichbleibende positive Stundenfolge verwerfen.

**Abnahme** Eine genügend lange Folge bei 180 W gilt als eingefroren, eine gleich lange Nullfolge oder variierende Folge bleibt davon unberührt. (UC-0010)

**REQ-MSR-0008 · Gültige Live-Einzelleistung**

Die Live-Summenbildung muss negative, nicht endliche oder über dem doppelten Kanal-Wp liegende Portwerte als fehlend behandeln.

**Abnahme** Bei einem 400-Wp-Kanal wird ein Wert von 801 W ausgeschlossen und ein gültiger Wert von 800 W bleibt verwendbar. (UC-0010)

**REQ-STO-0002 · Sicheres Laden der Lernzustände**

Die Lerner müssen beschädigte Zustandswerte auf neutrale Vorgaben validieren und klemmen.

**Abnahme** Ein beschädigter Eintrag erzeugt beim Setup neutrale Werte und der Entry startet weiter. (UC-0010)

</details>

- **Label-Gates im Trainer:** eingefrorene Sensoren (derselbe positive Wert über
  `LABEL_FROZEN_MIN_REPEATS` aufeinanderfolgende UTC-Stunden), verletzte
  Energie-Monotonie, **Messkanal-Dropout** (ein
  konfigurierter Kanal ohne verwertbare Zeilen oder mit reißender
  Tagesabdeckung) und die **Plausibilitätsgrenze** aus §10 (Stundenwert >
  `CHANNEL_PLAUSIBILITY_MAX_WP_FRAC` × Kanal-Wp) verwerfen den **ganzen Tag**
  für **beide** geometrischen Lerner. Eine teilgemessene oder falsch skaliert
  messende Anlage darf nie gegen das Vollmodell trainieren.
  Recorder, Bootstrap und physikalisches Replay beginnen die Zählung gleicher
  Stundenwerte nach jeder Lücke neu. Die Sichtbarkeit dieser Verwürfe regelt §10.
- **Live-Plausibilitätsgate:** ein einzelner numerischer Kanalwert unter 0 W,
  nicht endlich oder oberhalb
  `CHANNEL_INSTANT_PLAUSIBILITY_MAX_WP_FRAC` (2,0) × Kanal-Wp wird vor der
  Summenbildung als fehlender Kanal behandelt. Die bewusst weitere
  Momentangrenze lässt kurze Cloud-Edge-Spitzen zu, blockiert aber physikalisch
  unmögliche Geräteframes. Bei der einmaligen Intraday-Rekonstruktion gilt
  dieselbe Grenze je Port für jedes Fünfminutenmaximum. Auch doppelte oder
  verworfene Zeilen gelangen weder organisch noch nach einem Reload in den
  schnellen Lerner.
- **Drift-Monitor:** rollierende 7-Tage-**Stunden-MAE** über die verfügbaren
  vollständigen Tageslichtstunden, separat für RAW, Slow-only und korrigiert.
  Eine Stunde zählt, sobald Modell oder Messung positive Produktion trägt; ein
  vollständiger Prognose-Miss (`Ist > 0`, Prognose 0) bleibt damit sichtbar.
  Gegenläufige
  Stundenfehler dürfen sich nicht wie bei einem bloßen Tagesenergiefehler
  aufheben. Nur ein Alt-Store ohne Stunden-Istwerte fällt sichtbar auf den
  absoluten Tagesenergiefehler zurück (`hourly_basis = 0`); der signierte
  Tagesbias bleibt daneben als Diagnose erhalten. Das Dashboard zeigt deshalb
  **beide** rollierenden Fenstermittel getrennt: `drift_mae_corrected` als
  stets nichtnegative Fehlergröße der Stundenform und
  `drift_bias_corrected` als Richtung des korrigierten Tagesenergiefehlers
  (positiv = Überprognose, negativ = Unterprognose). Der Bias ersetzt den MAE
  nicht, weil sich gegenläufige Fehler in ihm aufheben können. Verliert eine persistierte
  Schicht `DRIFT_LOSS_STREAK_DAYS` Tage in Folge, wird sie
  **automatisch abgeschaltet** und ein HA-Repair-Issue gesetzt
  (`fast_learner_auto_disabled` als historischer Issue-Key für **Day-ahead** /
  `slow_learner_auto_disabled`, je Config-Entry
  gescoped und **persistent**, damit die Warnung einen Neustart überlebt wie das
  Abschalt-Flag). Die Serie verwendet datierte Urteile für aufeinanderfolgende lokale Kalendertage. Nachgelieferte Messungen werden ihrem Zieltag zugeordnet. Eine Datumslücke unterbricht die Serie. Der Rollback richtet sich nach dem ersten tatsächlichen Verlusttag der belegten Serie. Ein alter undatierter Zähler allein löst keine Abschaltung aus. Ein Verlusttag wird der **schuldigen Schicht** zugeordnet —
  Slow: Schattenkarte vs. Physik; Day-ahead: korrigiert vs.
  Schattenkarten-Kurve — mit **unabhängigen Streaks**, sodass eine unschuldige
  Schicht nicht mitabgeschaltet wird. Alt-Snapshots ohne Schattenkarten-Kurve
  erlauben nur ein Day-ahead-vs.-RAW-Urteil; sie erzeugen **kein** erfundenes
  Slow-Urteil. Intraday ist transient, nachts neutral und besitzt deshalb
  keinen persistierten Drift-Streak. Ein
  „schlechterer Herausforderer" muss die Referenz sowohl relativ als auch über
  einem absoluten Wh-Boden schlagen, damit sieben bedeutungslose Wh keine
  Schicht abschalten. Beim Abschalten wird der **Pre-Streak-Zustand automatisch
  wiederhergestellt** (`restore_layer_snapshot`). Weil sich damit die servierte
  Kurvenbasis ändert, wird der Quantilring geleert; beim Abschalten von Slow
  wird zusätzlich die θ-Kovarianz zur schnellen Anpassung wieder geöffnet. Das
  Wiedereinschalten bleibt eine ausdrückliche Betreiberhandlung im Options-Flow.
- **Kollaps-Detektor:** liegen alle Kanäle nahe 0, während die Prognose hoch ist
  (Schnee auf den Modulen, Total-Dropout), werden **beide** geometrischen Lerner
  für den Tag eingefroren; Quantilring, Drift-Monitor und Scoreboard werden für
  diesen Nicht-Label-Tag ebenfalls nicht aktualisiert. Nur der geclampte
  Intraday-Skalar reagiert. Das
  Freeze-Datum ist persistiert, sodass ein Neustart mitten am Tag die Sperre
  nicht aufhebt.
- **Optionsschalter** für Slow, Fast und Day-ahead-Bias sowie separat für
  Quantile (§11.2). η hat keinen eigenen Optionsschalter.
- **Snapshot-/Rollback-Ring** `LEARNER_SNAPSHOT_RING` (bewusst größer als
  `DRIFT_LOSS_STREAK_DAYS`, damit ein Rollback stets auf einen Stand **vor** dem
  Streak zugreift; `DRIFT_ROLLBACK_SNAPSHOTS` ist ein Legacy-Alias und **nicht**
  die wirksame Ringtiefe). Ein Snapshot je nächtlichem Lauf;
  `rollback_learners` setzt Bias, Shademap **und** Quantilzustand gemeinsam
  zurück (§16.2). Intraday, η und die Optionsschalter bleiben außerhalb
  dieses Snapshots.
- **Validate-and-clamp beim Laden:** jede Lerner-Sektion geht durch ihr
  `from_dict`, das kaputte Werte auf neutrale Defaults klemmt. Ein korrupter
  Store ergibt neutrale Faktoren, **nie** einen Setup-Crash.

## §10 Lern-Sichtbarkeit: Messkanal-Präsenz, Verwurfssträhne, Anlaufphase

<a id="req-dia-0025"></a>
**REQ-DIA-0025** · Fehlende Kanäle, wiederholte Verwürfe und unplausible η-Verhältnisse werden ursachenbezogen gemeldet, ohne Anlauf- oder Nachholeffekte doppelt zu zählen.

[REQ-DIA-0006](requirements/DIA.md#req-dia-0006) [REQ-DIA-0007](requirements/DIA.md#req-dia-0007) [REQ-DIA-0008](requirements/DIA.md#req-dia-0008) [REQ-DIA-0009](requirements/DIA.md#req-dia-0009) [REQ-DIA-0036](requirements/DIA.md#req-dia-0036) [REQ-DIA-0037](requirements/DIA.md#req-dia-0037) [REQ-DIA-0038](requirements/DIA.md#req-dia-0038) [REQ-DIA-0039](requirements/DIA.md#req-dia-0039) [REQ-LRN-0072](requirements/LRN.md#req-lrn-0072) [REQ-MSR-0009](requirements/MSR.md#req-msr-0009) [REQ-UX-0007](requirements/UX.md#req-ux-0007)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0006 · Messkanalpräsenz beim Start**

Die Integration muss nach abgeschlossenem HA-Start je fehlender konfigurierter DC-Quelle Ebene und Entity-ID im Repair-Issue melden.

**Abnahme** Eine weder im State noch in der Registry vorhandene Quelle löst das Issue aus und eine registrierte unavailable-Quelle löst es nicht aus. (UC-0014)

**REQ-DIA-0007 · Ursachenbezogene Verwurfssträhne**

Die Integration muss wiederholte nächtliche Vollverwürfe unter der jeweils zutreffenden Ursache als Repair-Issue melden.

**Abnahme** Bei fünf Wiederholungen eines Verwurfs derselben Ursache erscheint das Issue ab der definierten Schwelle und verschwindet nach dem ersten angenommenen Tag. (UC-0014)

**REQ-DIA-0008 · AC-Verhältnisse außerhalb des Bandes**

Der η-Wächter muss aufeinanderfolgende ausgelieferte Tage mit einem rohen Tagesmedian außerhalb des zulässigen Bands als eigenes Issue melden.

**Abnahme** Drei Fälle werden getrennt geprüft, nämlich Überschreiten der definierten Zähltage, Zurücksetzen durch einen Tag im Band und Löschen des alten Befunds bei Quellenwechsel. (UC-0014)

**REQ-DIA-0009 · Lerngesundheit im Download**

Der Diagnosedownload muss den letzten Verwurfgrund samt Strähne und die Präsenz der DC- und optionalen AC-Kanäle ausweisen.

**Abnahme** Bei fehlender AC-Quelle und einem dokumentierten DC-Verwurf zeigt der Download beide Befunde und es entsteht kein AC-Präsenz-Issue. (UC-0014)

**REQ-DIA-0036 · Präsenzprüfung nach HA-Start**

Die Präsenzprüfung muss nach HA-Start stattfinden, beim Unload einen noch ausstehenden Listener entfernen und bei Fehler einen unbekannten Befund veröffentlichen.

**Abnahme** Der Test startet HA einmal vor und einmal nach Anlageeinrichtung und entfernt einen wartenden Eintrag vor der Prüfung. (UC-0014)

**REQ-DIA-0037 · Aktueller Tagesverwurfsgrund**

Die DC-Statistikprüfung muss den konkreten Verwurfsgrund mit betroffenen Modulen und in einer späteren erfolgreichen Auswertung keinen alten Verwurf melden.

**Abnahme** Ein fehlender Kanal meldet Modul und fehlende Stunde, ein anschließend geeigneter Tag hat kein dropout-Objekt. (UC-0014)

**REQ-DIA-0038 · Fehlertolerante Ursachenbuchführung**

Fehler beim Fortschreiben der Lern-Gesundheit müssen als Warnung behandelt werden und ein fehlender Storezugriff darf kein Issue erzeugen.

**Abnahme** Ein fehlschlagender Setter erzeugt einen Warnlog, ein nicht verfügbarer Health-Store erzeugt keine Reparaturkarte. (UC-0014)

**REQ-DIA-0039 · Chronologische Ursachenbuchführung**

Die Ursachenbuchführung muss nachträgliche Befunde vor dem jüngsten maßgeblichen Tag auslassen.

**Abnahme** Ein älterer DC-Verwurf überschreibt keine neuere Annahme, eine ältere Annahme löscht keinen neueren DC-Verwurf und ein alter Eta-Ausreißer belebt keine gelöschte Warnung. (UC-0014)

**REQ-LRN-0072 · Anlaufschutz für Meldungen**

Die Verwurfssträhne darf nur einmal je neuem Tag mit einer zuvor ausgelieferten Prognose wachsen.

**Abnahme** Weder ein Vorinstallationstag ohne Archiv noch die zweite Prüfung desselben verworfenen Archivtages erhöht den Zähler. (UC-0014)

**REQ-MSR-0009 · Stündliche Kanalplausibilität**

Eine volle Stunde oberhalb von 125 % der konfigurierten Kanalleistung muss den ganzen Tag für Lernen und Scoring verwerfen.

**Abnahme** Bei zwei sonst gleichen vollständigen Tagen bleibt genau 125 % zulässig und 126 % ergibt den Grund implausible_channel. (UC-0014)

**REQ-UX-0007 · Vorrang der Präsenzkarte**

Das Präsenz-Issue muss während einer Messkanallücke die Anzeige einer zusätzlichen Strähnenkarte unterdrücken.

**Abnahme** Eine gezählte Verwurfsnacht entfernt eine bereits stehende Strähnenkarte bei fehlender Quelle und lässt den Strähnenzähler weiterlaufen. (UC-0014)

</details>

Die Label-Gates (§9.8) sind richtig — ein Teiltag oder ein eingefrorener Kanal
darf nie Grundwahrheit werden. Ihre Konsequenz darf aber nicht **unsichtbar**
bleiben: `_actuals._actuals_from_stats` verwirft den ganzen Tag für **beide**
Lerner, sobald **ein** konfigurierter Kanal unbrauchbar ist. Meldete das System
das nur als Log-Warnung, sähen Status und Entitäten dabei völlig normal aus —
eine Statuslüge. Zwei Gates machen es sichtbar; beide sind reine **Meldewege**
und verändern weder Physik noch Lernentscheidung.

**(a) Messkanal-Präsenz (Sofort-Check).** Beim Setup des Config-Entries und nach
jeder Konfigurationsänderung (die den Entry neu lädt) wird geprüft, ob jede in
den Ebenen konfigurierte `actual_entity` in dieser HA-Instanz überhaupt
**existiert** (State **oder** Entity-Registry-Eintrag; eine bloß `unavailable`
Entität gilt als vorhanden — das ist ein Gerätefehler, kein
Konfigurationsfehler, und Sache von (b)). Fehlt mindestens eine, wird das
persistente Repair-Issue `actual_entity_missing` gesetzt, das **Ebene und
Entity-ID** nennt und zum Reconfigure mit den eigenen Wechselrichter-Sensoren
auffordert; sind wieder alle vorhanden, wird es gelöscht.

Der Check hängt **nicht** am `config_fingerprint`-Abgleich: dieser läuft in
`async_prime_from_store` vor dem ersten Refresh und beim Kaltstart
typischerweise, bevor die Wechselrichter-Integration ihre Entitäten registriert
hat (Fehlalarm bei jedem Neustart). `actual_entity` ist zudem bewusst **kein**
Fingerprint-Feld (ein Sensor-ID-Tausch darf die Bias-Zellen nicht neu ansäen).
Während HA noch startet, wird der Check auf `EVENT_HOMEASSISTANT_STARTED`
vertagt.

**(b) Verwurfssträhne (nächtlich).** Wird das nächtliche Training
`LEARNING_STALLED_STREAK_DAYS` Tage in Folge **komplett** verworfen, wird ein
Repair-Issue gesetzt, das die **Ursache** nennt — je Gate ein eigenes Issue,
weil die drei Fälle verschiedene Gegenmittel haben:

- `learning_stalled_dead_channel` — Kanal ohne verwertbare LTS-Zeilen ⇒
  Entity-ID / Recorder-Ausschluss prüfen;
- `learning_stalled_frozen_channel` — eingefrorener Sensor ⇒ Gerät neu starten;
- `learning_stalled_low_coverage` — Tagesabdeckung reißt ⇒ Recorder-Lücke,
  Purge oder Modulausfall mitten am Tag.

Je Gate hält `_actuals` den Grund maschinenlesbar fest (`DROPOUT_REASON_*` plus
betroffene Ebene und Entity-ID); die Zuordnung Grund → Issue
(`ISSUE_LEARNING_STALLED_BY_REASON`) ist über `DROPOUT_REASONS` vollständig. Der
Zustand liegt **persistiert** in der Store-Sektion `learning_health` (§16.1) und
überlebt Neustarts. Beim ersten wieder angenommenen Tag: Strähne auf 0, alle
drei Issues gelöscht.

**Keine Fehlalarme in der Anlaufphase (verbindlich).** Eine neue, korrekt
konfigurierte Anlage hat naturgemäß erst einmal keine vollständigen LTS-Tage,
und das Nachholfenster reicht bei leerem Store zwangsläufig in die Zeit **vor**
der Installation zurück (§9.7). Ein verworfener Tag zählt daher nur dann auf die
Strähne, wenn er **strukturell** ist — operationalisiert als: die Integration hat
für diesen Tag eine Prognose **ausgeliefert** (Eintrag im Issued-Ring, §16.2).
Nur dann liefen wir, nur dann hätten die Kanäle geloggt haben müssen. Tage vor
unserer Zeit zählen nie. Die Strähne ist zusätzlich **tagesidempotent**: nur ein
Tag **neuer** als der zuletzt gezählte zählt hoch (ein verworfener Tag wird nicht
erfasst und daher jede Nacht erneut gelesen).

**Eine Karte je Ursache (verbindlich).** Ein kopierter Auslieferungs-Default
(§7.8) löst (a) sofort aus und würde eine Arbeitswoche später zusätzlich (b)
auslösen — zwei Karten, eine Wurzel, ein Handgriff. Solange
`actual_entity_missing` steht, zählt die Strähne daher weiter und bleibt im
Diagnose-Dump sichtbar, setzt aber **keine** eigene `learning_stalled_*`-Karte.
Es geht nichts verloren: die Präsenzkarte nennt genau die Kanäle, über die das
Dead-Channel-Gate stolpert, und die Unterdrückung endet, sobald die Kanäle
auflösen — eine Strähne mit wirklich anderer Ursache erscheint also weiterhin.

Der Vorrang gilt in **beide** Richtungen, auch wenn die Präsenzlücke erst
**nachträglich** auftritt: steht bereits eine `learning_stalled_*`-Karte und
verschwindet danach ein Messkanal (Tippfehler beim Reconfigure, umbenannte oder
gelöschte Wechselrichter-Entität, Reload), dann räumt die nächste gezählte
Verwurfsnacht die stehende Strähnenkarte **weg** und lässt allein die
Präsenzkarte stehen. Das ist gewollt und keine Regression: die Präsenzkarte
nennt ab diesem Moment die spezifischere Ursache und den konkreten Handgriff,
während die Strähnenkarte nur noch die Folge beschriebe. Die Strähne selbst
wird dabei **nicht** zurückgesetzt — sie zählt weiter und bleibt im
Diagnose-Dump lesbar, so dass die Karte nach Behebung der Präsenzlücke sofort
wieder erscheinen kann, wenn der Verwurf eine andere Wurzel hat.

**Der AC-Zähler ist bewusst kein Repair-Issue.** `ac_actual_entity` ist optional,
selbst-gatend (fehlt oder lügt der Zähler, bleibt η auf dem konfigurierten Wert
und das DC-Lernen ist unberührt) und **nie** ein Lern-Blocker. Eine zweite
Repair-Karte neben der blockierenden verwässerte genau das Signal, das Handlung
erfordert; ein fehlender AC-Zähler erscheint daher im Diagnose-Dump
(`actual_channels.ac_missing`) und einmal im Log.

**η-Plausibilitätswächter (`eta_out_of_band`).** Die Folge auffälliger Tage gehört
zur aktuellen Messquelle einschließlich ihrer Polarität. Ein Quellenwechsel oder das
Entfernen des Zählers beendet die dazugehörige Warnung. Kein Repair-Issue ist der
**fehlende** AC-Zähler — sehr wohl aber der **dauerhaft unplausibel messende**:
liegt der nächtliche **Median der rohen AC/DC-Verhältnisse** eines Tages (vor
dem Plausibilitätsband ausgewertet, §9.6) außerhalb von [`INVERTER_CAL_MIN`,
`INVERTER_CAL_MAX`] (0,90–0,99), verwirft die Kalibrierung diese Stunden zwar
korrekt, aber das Muster beweist eine falsch skalierte **Messung** (zu hoch
lesende DC-Kanäle, ein AC-Zähler mit Hauslast) — keinen Wechselrichter-Fehler.
Zählt das `INVERTER_CAL_OUT_OF_BAND_STREAK_DAYS` Tage in Folge, wird das
persistente Repair-Issue `eta_out_of_band` gesetzt (Platzhalter: Strähne,
Median, Band, letzter Tag); der erste Tag mit Median im Band setzt die Strähne
auf 0 und löscht das Issue wieder. Gezählt wird mit demselben Vertrag wie die
Verwurfssträhne: nur Tage, für die eine Prognose ausgeliefert wurde
(Anlaufschutz), tagesidempotent, persistiert in `learning_health`
(`eta_oob_streak`, `eta_oob_last_day`, `eta_oob_last_median`, §16.1); ein Tag
ohne auswertbares Verhältnis zählt weder hoch noch zurück. Reine Sichtbarkeit:
Kalibrierung, Physik und Lernentscheidungen ändern sich dadurch nicht.

**Kanal-Plausibilitätsgrenze (falsch skalierte Messung).** Ein über eine
**volle Stunde** anhaltender Messwert oberhalb von
`CHANNEL_PLAUSIBILITY_MAX_WP_FRAC` (1,25) × der konfigurierten Wp des Kanals
ist physikalisch unmöglich — selbst Cloud-Edge-Überhöhungen sind
Sub-Stunden-Phänomene — und beweist eine falsch skalierte **Messung** (der
Klassiker: kW statt W), keine Rekordproduktion. `_actuals._actuals_from_stats`
verwirft einen solchen Tag **ganz** für Lernen **und** Scoring (Grund
`implausible_channel`, neben den Label-Gates aus §9.8); der Bootstrap-Kern
(`core.bootstrap_build._process_day_impl`, nur der Stunden-Pfad) wendet
dieselbe Grenze an, damit ein fehlskalierter Kanal weder live noch im
Backfill Shademap-τ sättigt oder dem RLS-θ ein ~1000×-Defizit einlernt.
Die 1,25-Reserve hält legitime Über-Wp-Spitzen trainierbar; die Grenze greift
oberhalb, nicht bei 1,25 × Wp. Sichtbarkeit bewusst **ohne** vierte
Repair-Karte: die nächtliche WARNING nennt Ebene, Entity-ID und Gegenmittel
(Einheit/Skalierung der Entität prüfen), der Verwurfgrund landet persistiert
in `learning_health` und damit im Diagnose-Dump — eine fehlskalierte Entität
ist ein Konfigurationsfehler mit eindeutigem Handgriff, kein Strähnenmuster.

**Sichtbarkeit im Diagnose-Dump (§14.6).** Beide Gates schreiben in die bereits
vorhandenen Accessoren, nicht in einen dritten Sonderweg:
`store_stats()['learning_health']` (letzte Verwurfsursache, betroffene Ebenen,
Strähnenlänge, Schwelle, letzter angenommener Ist-Tag, dazu die
η-Wächter-Strähne `eta_oob_*`) und
`learner_state_summary()['actual_channels']` (Anzahl konfigurierter Kanäle,
fehlende Kanäle, AC-Zähler-Status). Fern-Diagnose ist damit ohne Log-Zugriff
möglich.

## §11 Unsicherheit: Quantilbänder P10/P50/P90 und Ensemble-Hüllkurve

<a id="req-unc-0014"></a>
**REQ-UNC-0014** · Historische Fehler bilden Quantilbänder, die optionale Ensembleprognose darf nur die äußeren Grenzen erweitern.

[REQ-UNC-0002](requirements/UNC.md#req-unc-0002) [REQ-UNC-0003](requirements/UNC.md#req-unc-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UNC-0002 · Zusammenspiel der Bänder**

Die Integration muss empirisch gelernte Quantilbänder mit einer optionalen Erweiterung der äußeren Bandgrenzen durch das Wetterensemble bereitstellen.

**Abnahme** Ein weiteres Ensembleintervall kann P10 senken und P90 erhöhen, während ein engeres Intervall die gelernten Grenzen erhält. (UC-0011)

**REQ-UNC-0003 · Unverschobener Median**

Die Ensemblefusion muss das empirische P50 unverändert weitergeben.

**Abnahme** Ein verschobener empirischer Median bleibt nach Fusion mit nicht symmetrischen Ensemblefaktoren numerisch gleich. (UC-0011)

</details>

### §11.1 Verfahren: empirische historische Simulation

<a id="req-unc-0015"></a>
**REQ-UNC-0015** · Je Zelle liefern datumsgefensterte Verhältnisse von Messung zu ausgegebener Korrektur erst bei genügend Stichproben und Tagen eine empirische Spreizung.

[REQ-UNC-0004](requirements/UNC.md#req-unc-0004) [REQ-UNC-0005](requirements/UNC.md#req-unc-0005) [REQ-UNC-0006](requirements/UNC.md#req-unc-0006) [REQ-UNC-0007](requirements/UNC.md#req-unc-0007) [REQ-UNC-0008](requirements/UNC.md#req-unc-0008) [REQ-UNC-0020](requirements/UNC.md#req-unc-0020) [REQ-UNC-0024](requirements/UNC.md#req-unc-0024) [REQ-UNC-0025](requirements/UNC.md#req-unc-0025) [REQ-UNC-0026](requirements/UNC.md#req-unc-0026) [REQ-UNC-0027](requirements/UNC.md#req-unc-0027) [REQ-UNC-0028](requirements/UNC.md#req-unc-0028) [REQ-UNC-0030](requirements/UNC.md#req-unc-0030)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UNC-0004 · Empirischer Fehlerquotient**

Die Quantilmultiplikatoren müssen aus den historischen Quotienten von Messung und ausgelieferter Korrektur derselben Wetter- und Tageszelle stammen.

**Abnahme** Die aus einer kleinen handberechneten Quotientenreihe interpolierten Perzentile und der Median entsprechen den empirischen Referenzwerten. (UC-0011)

**REQ-UNC-0005 · Gemeinsames Datumsfenster**

Training und Ausgabe müssen das Datumsfenster für alle Quantilzellen einschließlich unberührter Zellen und zukünftiger Stichproben anwenden.

**Abnahme** Beim historischen Bezugsdatum fallen alte und zukünftige Werte sowohl in der Diagnose als auch bei der Bandausgabe aus. (UC-0011)

**REQ-UNC-0006 · Mindestanzahl unabhängiger Tage**

Eine Quantilzelle darf erst mit der vorgegebenen Anzahl Stichproben und nachweisbarer unterschiedlicher Tage ein gespreiztes Band liefern.

**Abnahme** Eine ausreichend große Stichprobe aus nur einem Tag kollabiert neutral und dieselben Quotienten auf genügend Tage verteilt erzeugen eine Spreizung. (UC-0011)

**REQ-UNC-0007 · Tagescap und Legacy-Evidenz**

Der Quantiltrainer muss die Beiträge pro Datum deckeln und undatierte Altstichproben über die Untergrenze aus Stichprobenzahl geteilt durch Tagescap berücksichtigen.

**Abnahme** Wiederholte Einlieferung desselben Datums überschreitet den Cap nicht und die effektive Tageszahl dreier undatierter Stichproben bei einem Cap von zwei beträgt zwei. (UC-0011)

**REQ-UNC-0008 · Gemessene Modellteilmenge**

Das Nachttraining muss den korrigierten Archivwert auf die gemessenen Ebenen begrenzen.

**Abnahme** Eine teilgemessene Anlage verwendet nur die gebundenen Ebenen und ein Altsnapshot ohne Modulaufschlüsselung erzeugt für sie keine Stichprobe. (UC-0011)

**REQ-UNC-0020 · Gültiger Quantilzellschlüssel**

Der Quantiltrainer muss nichtleere unbekannte Wetterklassen und Tagesabschnitte ablehnen.

**Abnahme** Bei einem unbekannten Tagesabschnitt entsteht trotz vorhandener Messung kein Quantilbin. (UC-0011)

**REQ-UNC-0024 · Ortsdatierte Bandbereitschaft**

Die Bereitschaftsdiagnose muss positive Slots dem Ortsdatum zuordnen und für datierte Evidenz nur die verschiedenen gespeicherten Tage im gültigen Fenster zählen.

**Abnahme** Ein nach Berliner Mitternacht liegender Slot zählt zum Berliner Folgetag und mehrfaches Auftreten desselben Evidenzdatums erhöht die Zahl nicht. (UC-0011)

**REQ-UNC-0025 · Randfälle der Perzentile**

Der Perzentilhelfer muss bei leerer Stichprobe neutral bleiben und ein Prozent außerhalb des Bereichs an der nächsten Grenze auswerten.

**Abnahme** Die leere Reihe ergibt eins, Werte unter 0 und über 100 ergeben Minimum beziehungsweise Maximum. (UC-0011)

**REQ-UNC-0026 · Gültige Quantilstichprobe**

Das Quantiltraining muss ungültige Samples und Samples an oder unter der Mindestenergie auslassen.

**Abnahme** Eine ansonsten gültige Stunde oberhalb der Modellschwelle erzeugt eine Probe, eine schwächere oder numerisch ungültige Stunde erzeugt keine. (UC-0011)

**REQ-UNC-0027 · Begrenzte Quantilfehler**

Das Quantiltraining muss den Quotienten aus gemessener und korrigierter Stundenenergie an den Fehlergrenzen klemmen.

**Abnahme** Ein Quotient oberhalb der Obergrenze landet genau auf der Obergrenze. (UC-0011)

**REQ-UNC-0028 · Seitenwirkungsfreies Quantiltraining**

Das Quantiltraining muss beim Fortführen des Rings den Eingabezustand unverändert lassen.

**Abnahme** Eine zusätzliche Probe erscheint nur im Rückgabewert und ein Aufruf ohne Probe liefert einen äquivalenten Ring. (UC-0011)

**REQ-UNC-0030 · Nachtsampling mit belegter Ausgabe**

Das nächtliche Quantiltraining darf nur bei aktivem Lerner, zum Tag passendem Archiv und gemeinsamen Mess- und Prognosestunden neue Stichproben ablegen.

**Abnahme** Abgeschaltetes Training, fremder Archivtag, fehlendes Archiv und leere Schnittmenge lassen den Zustand jeweils unverändert. (UC-0011)

</details>

Ein **Ring stündlicher relativer Fehler** (`gemessen / korrigierte Prognose`),
gekeyt nach der Taxonomie aus §8 (Wolkenklasse × Tagesabschnitt). Zur
Prognosezeit liefert `quantiles.bands_for_bin` die empirischen
P10/P50/P90-**Multiplikatoren** des Bins (`QUANTILE_P_LOW` / `QUANTILE_P_HIGH`).

- Der Ring ist **global datumsfensterbasiert**: jedes Sample trägt das ISO-Datum
  seines Trainingstags, das Fenster ist `QUANTILE_RING_DAYS`. Jeder
  Trainingsschritt trimmt **alle** Bins, nicht nur die gerade berührten; beim
  Servieren wird zusätzlich gegen das lokale Prognose-Datum (`as_of_date`)
  gefenstert. Ein unberührtes altes Bin kann deshalb nie unbegrenzt weiter ein
  scheinbar trainiertes Band ausgeben. Ein zusätzlicher Zähl-Cap ist nur
  Backstop.
- **Per-Tag-Cap** `QUANTILE_MAX_SAMPLES_PER_DAY_PER_BIN`, weil die Stunden eines
  Tages stark korreliert sind. Undatierte Legacy-Aufrufe behalten den FIFO-Vertrag;
  bestehende Daten werden nicht nachträglich gekürzt oder künstlich datiert.
  Der gemeinsame Trainer berücksichtigt bereits
  gespeicherte Samples desselben Tages auch über mehrere Aufrufe hinweg;
  unbekannte Wetterklassen/Tagesabschnitte werden verworfen.
- **Servier-Gate:** ein Band spreizt nur, wenn der Bin **beides** erfüllt —
  `n ≥ QUANTILE_MIN_SAMPLES` **und** Evidenz aus `days ≥ QUANTILE_MIN_DAYS`
  **verschiedenen Tagen**. Beides kommt aus demselben `ring_evidence`-Gate, das
  auch die Diagnose speist, damit Anzeige und Verhalten nicht auseinanderlaufen.
- **Altzustand ohne Datumsstempel.** Ein Ring aus der Zeit vor dem Datumsfenster
  enthält Samples ohne ISO-Datum. Diese zählen **nicht** als null Tage, sondern
  über eine beweisbare Untergrenze mit: `quantiles.ring_evidence` liefert
  `effective_days = |verschiedene Datumsstempel| + ⌈ungestempelt /
  QUANTILE_MAX_SAMPLES_PER_DAY_PER_BIN⌉` — die wenigsten Tage, auf die sich so
  viele per-Tag-gedeckelte Samples verteilt haben können. Ohne diese Regel
  bliebe ein voll trainierter Alt-Ring dauerhaft unter dem Gate und alle Bänder
  kollabiert.
- **Cold Start:** ein Bin unter dem Gate kollabiert auf P50
  (p10 == p50 == p90) — **keine Fake-Spreizung und kein Fake-Shift**.
- Nur Stunden, deren korrigierte Prognose `QUANTILE_MIN_FORECAST_WH`
  überschreitet, werden gesampelt, und der relative Fehler wird geklemmt, damit
  eine Dämmerungsstunde nahe null keinen 100×-Multiplikator einschleust.
- Das Verfahren ist eine **reine empirische historische Simulation**;
  ausdrücklich **keine** adaptive konforme Nachführung.

Diagnose und Ausgabe filtern datierte Stichproben mit denselben beiden Fenstergrenzen. Das lokale Bezugsdatum ist die Obergrenze. Das Fenster schließt jüngere, aus Sicht dieses Datums zukünftige Stichproben aus.

Trainiert wird nächtlich aus der **ausgelieferten korrigierten** Stundenkurve
gegen die gemessene (§9.7); der Rahmen ist damit derselbe wie beim Servieren.
Die modellierte Seite wird dabei — im nächtlichen Live-Training wie im
Bootstrap-Seed (§12.6) — wie der Bias auf die gemeterten Ebenen beschränkt
(Teilmengen-Regel, §9.1/§9.5); fehlt auf einer teilgemeterten Anlage die
per-Ebenen-Aufschlüsselung des Snapshots (Alt-Snapshot), wird der Tag nicht
trainiert.

### §11.2 Servieren

<a id="req-unc-0016"></a>
**REQ-UNC-0016** · DC- und AC-Bänder beachten getrennte Obergrenzen, die AC-Punktprognose bleibt eigenständig und der Tageswert P10 entfernt positive Intraday-Verstärkung.

[REQ-API-0002](requirements/API.md#req-api-0002) [REQ-UNC-0009](requirements/UNC.md#req-unc-0009) [REQ-UNC-0010](requirements/UNC.md#req-unc-0010) [REQ-UNC-0019](requirements/UNC.md#req-unc-0019) [REQ-UNC-0021](requirements/UNC.md#req-unc-0021) [REQ-UNC-0022](requirements/UNC.md#req-unc-0022) [REQ-UNC-0023](requirements/UNC.md#req-unc-0023) [REQ-UNC-0029](requirements/UNC.md#req-unc-0029)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0002 · Punktwert und empirischer Median**

Die öffentliche Ausgabe muss die AC-Punktprognose vom empirischen DC-P50 getrennt behandeln.

**Abnahme** Eine AC-Punktprognose außerhalb des empirischen Intervalls wird unverändert ausgegeben und die Antwort enthält kein separates AC-P50. (UC-0011)

**REQ-UNC-0009 · Elektrische Bandgrenzen**

Die Bandausgabe muss die korrigierte Kurve multiplizieren und die DC- und AC-Ergebnisse an ihren getrennten elektrischen Obergrenzen deckeln.

**Abnahme** Ein hoher P90-Faktor wird auf die jeweilige Obergrenze geklemmt und eine Änderung des AC-Ausgabefelds allein lässt die DC-Bänder unverändert. (UC-0011)

**REQ-UNC-0010 · Intraday-Entlastung des Tages-P10**

Das tägliche AC-P10 muss pro Slot bei Aufwärtskorrektur den Quotienten skalarfreier und servierter Punktleistung anwenden und bei Abwärtskorrektur das servierte Band erhalten.

**Abnahme** Ein Intraday-Faktor über eins hebt die P10-Tagesaggregation gegenüber der entsprechenden skalarfreien Basis nicht an, während P90 der servierten Kurve folgt. (UC-0011)

**REQ-UNC-0019 · Optionale AC-Quantilkurven**

Bei aktiven Quantilen muss die Engine die AC-Quantilwerte je Slot und UTC-Stunde zur berechneten AC-Punktkurve ausrichten.

**Abnahme** Die AC-Bandwerte sind bei aktiver Bandausgabe mit den Slot- und Stundenschlüsseln ausgerichtet und bei inaktiver Ausgabe leer. (UC-0011)

**REQ-UNC-0021 · Slotweise Bandanwendung**

Alle Quantilkurven müssen dieselben Stützstellen wie die korrigierte Kurve behalten und dort den jeweils vorliegenden Faktor anwenden.

**Abnahme** Ein korrigierter Slot von 400 W ergibt bei Faktoren 0,5, 1 und 1,5 die Kurvenwerte 200, 400 und 600 W, ein Slot ohne Faktoreintrag bleibt unverändert. (UC-0011)

**REQ-UNC-0022 · Stündliche Bandenergie**

Die stündlichen Quantilwerte müssen die Bandwattwerte der zugehörigen Viertelstunden integrieren.

**Abnahme** Vier Slots derselben Stunde ergeben je Quantil ein gemeinsames Stundenlabel und die Summe ihrer Wattwerte mal 0,25 h. (UC-0011)

**REQ-UNC-0023 · Bereitstellung separater Bandfelder**

Ohne Bänder müssen deren Ergebnisfelder leer bleiben und Bandfaktoren dürfen die zentrale korrigierte Punktkurve nicht verändern.

**Abnahme** Ein leerer Bänder-Hook liefert leere Bandfelder, ein gesetzter Hook ändert keine zentralen Watt- und Energiewerte. (UC-0011)

**REQ-UNC-0029 · AC-Tagesbandsensoren**

Die AC-Bandsensoren müssen die Energie der zugehörigen AC-Bandkurve für heute summieren und ohne verwertbare heutige Bandwerte unbekannt bleiben.

**Abnahme** 400 Wh geeignete Bandenergie ergeben 0,4 kWh, fehlende oder ausschließlich andere Kalendertage betreffende Bänder ergeben None. (UC-0011)

</details>

Die Multiplikatoren werden **je Stunde bzw. je Slot** auf die korrigierte Kurve
angewandt. Die DC-Bänder werden an der physischen DC-Obergrenze gedeckelt
(Summe `ac_limit_w / eta_inv` der Gruppen plus korrigierte Watt der
ceiling-freien Ebenen), die AC-Bänder separat an der AC-Obergrenze (Summe der
Gruppen-`ac_limit_w` plus AC der ceiling-freien Ebenen, §6.4).

**Punktprognose und Median sind verschieden.** `ac_watts` ist die zentrale
AC-Punktprognose, kein empirisches P50. Sie kann außerhalb des empirischen
P10/P90-Intervalls liegen. Für AC wird kein eigenes P50 ausgegeben; das
öffentliche DC-P50 in `get_forecast` bleibt der empirische Median. Band und
Punktprognose werden nicht künstlich ineinander geklemmt.

**Asymmetrische Intraday-Behandlung.** Die servierte Band-Kurve behält den
Intraday-Skalar, aber das **Tages-P10-Aggregat** darf durch einen Hoch-Skalar
nicht steigen: je Slot werden die servierten AC-P10-Band-Watt mit
`min(1, skalarfrei / serviert)` skaliert — *serviert* und *skalarfrei* kommen
dabei aus der **zentralen AC-Punktprognose** desselben Slots
(`_dayahead.DayAhead._slot_strips`), nicht aus dem Band selbst. Ein
Intraday-Faktor > 1 dividiert sich damit heraus (das Tages-P10 fällt auf seinen
Day-ahead-Wert zurück), ein Faktor ≤ 1 behält das bereits herunterkorrigierte
Band. Das **Tages-P90** behält den Skalar (eine Aufwärtskorrektur darf die
optimistische Flanke weiten).

**Ausgabe:** über `get_forecast` (plane-agnostische Gesamt-P10/P50/P90 in 15 min
und stündlich), über optionale Tages-P10/P90-Sensoren und über die
`wh_period`-Bandattribute auf den Energie-Sensoren (§14.4). Enable-Flag Default
**AN**, Kill-Switch im Options-Flow.

### §11.3 Ensemble-Wetter-Bänder (opt-in, Standard AUS)

<a id="req-unc-0017"></a>
**REQ-UNC-0017** · Das optionale Wetterensemble erweitert die äußeren Quantile per Hüllkurve und lässt den Median und die Verfügbarkeit unverändert.

[REQ-DIA-0033](requirements/DIA.md#req-dia-0033) [REQ-REL-0002](requirements/REL.md#req-rel-0002) [REQ-UNC-0011](requirements/UNC.md#req-unc-0011) [REQ-WTH-0023](requirements/WTH.md#req-wth-0023) [REQ-WTH-0036](requirements/WTH.md#req-wth-0036) [REQ-WTH-0037](requirements/WTH.md#req-wth-0037) [REQ-WTH-0038](requirements/WTH.md#req-wth-0038) [REQ-WTH-0039](requirements/WTH.md#req-wth-0039) [REQ-WTH-0040](requirements/WTH.md#req-wth-0040) [REQ-WTH-0041](requirements/WTH.md#req-wth-0041)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0033 · Bandherkunft nach Begrenzung**

Die Bandherkunft darf nur tatsächlich ausgeweitete gerundete Grenzen im jeweiligen DC- oder AC-Ausgabebereich als Ensemblebeitrag zählen.

**Abnahme** Bei bereits geklemmter AC-Grenze bleibt die AC-Herkunft learned, selbst wenn die entsprechende DC-Grenze als ensemble zählt. (UC-0011)

**REQ-REL-0002 · Ensembleausfall und Opt-in**

Die standardmäßig ausgeschaltete Ensemblefunktion muss bei Abruffehler ohne Verlust der gelernten Ausgabe fortfahren.

**Abnahme** Bei ausgeschalteter Option ist die Ausgabe bitidentisch zum gelernten Pfad und ein fehlgeschlagener Abruf hinterlässt keinen Ensemblezustand. (UC-0011)

**REQ-UNC-0011 · Ensemble als Hüllkurve**

Das optionale Wetterensemble muss per Hüllkurve nur die äußeren Grenzen des gelernten Bands erweitern können.

**Abnahme** Ein engeres Ensemble ändert keine Grenze, ein breiteres Ensemble erweitert die betroffenen Grenzen und das P50 bleibt identisch. (UC-0011)

**REQ-WTH-0023 · Ensemblestrahlung je Stunde**

Der Abruf muss die Kontrollstrahlung und gültige gestörte Member der Ensemble-API zu stündlichen Bandfaktoren verarbeiten.

**Abnahme** Bei Referenzstrahlung und einer bekannten Reihe gültiger Member ergeben sich die handberechneten Typ-7-Perzentilfaktoren. (UC-0011)

**REQ-WTH-0036 · Robuste Ensemblefaktoren**

Stündliche Ensemblefaktoren dürfen nur bei hinreichender Referenzstrahlung und gültigen Membern entstehen und müssen auf null bis drei begrenzt bleiben.

**Abnahme** Fehlende oder zu niedrige Referenzstrahlung und zu wenige Member ergeben keinen Eintrag, ein übergroßer Memberquotient erhöht P90 nicht über drei. (UC-0011)

**REQ-WTH-0037 · Deterministischer Stundenmittelwert**

Als Ensemble-Nenner muss die Ausgabe den Mittelwert der vier deterministischen GHI-Viertelstunden derselben UTC-Stunde verwenden.

**Abnahme** Vier GHI-Werte mit Mittel 500 W pro Quadratmeter ergeben den Stundenwert 500. (UC-0011)

**REQ-WTH-0038 · Ensemble-Cachekadenz**

Die Integration muss den Ensembleabruf bis zur separaten Ensemblefrist aussetzen und einen erneuerten Payload mit Zeitpunkt und Stundenfaktoren im Speicher bereitstellen.

**Abnahme** Ein frischer Cache unterbindet den Abruf, ein überalterter wird einmal abgerufen und Diagnosealter und Abdeckung sind ablesbar. (UC-0011)

**REQ-WTH-0039 · Separater Ensemble-Endpunkt**

Die Ensembleanfrage muss die regionale gestörte GHI-Reihe am Ensemble-Endpunkt anfordern.

**Abnahme** Die erfasste HTTP-Anfrage nutzt ENSEMBLE_URL und hourly=shortwave_radiation. (UC-0011)

**REQ-WTH-0040 · Validierte Ensembleantwort**

Der Ensembleparser muss vor der Verarbeitung ein gültiges Stundenobjekt mit Zeitachse und gleich langen Memberreihen verlangen.

**Abnahme** Fehlender Stundenblock, leere Zeitachse, fehlende Member und falsch lange Memberreihen erzeugen jeweils FetchError. (UC-0011)

**REQ-WTH-0041 · UTC-Intervallstart des Ensembles**

Der Ensembleparser muss Stundenendstempel zu zeitzonenbewussten UTC-Intervallstarts verschieben.

**Abnahme** Der auf 05 Uhr lautende Stempel liefert den Schlüssel 04 Uhr UTC mit der ursprünglichen Memberreihenfolge. (UC-0011)

</details>

Die gelernten Bänder sind pro Wetterklasse **im Mittel** gut kalibriert, aber
blind für die spezifische Unsicherheit **von heute**. Die
Open-Meteo-**Ensemble-API** (`ensemble-api.open-meteo.com/v1/ensemble`, Modell
`icon_seamless`: Kontrollmember unter dem nackten `shortwave_radiation`-Schlüssel
plus die gestörten `…_memberNN`) liefert gestörte Läufe, deren Streuung die
heutige Wetterunsicherheit **ist**.

**Formel (bewusst approximiert).** Pro Stunde bildet der Parser aus jedem
Member-GHI und dem deterministischen GHI (dem Stundenmittel der aktuellen
`WeatherSeries`, gleich verschlüsselt — Stundenstempel markieren das
Intervallende, also −1 h auf den Intervallstart) den **relativen** Faktor
`f_m = clamp(GHI_member / GHI_det, 0…3)`; `(f10, f90)` sind die
**Typ-7-Perzentile** 0,1/0,9 dieser Faktoren — dieselbe Perzentilwahl wie bei den
gelernten Bändern, damit beide dasselbe „80-%-Zentralintervall" meinen. Das ist
eine per-Slot-**Relativ**spreizung, **kein** Engine-Durchlauf je Member: die
Beam/Diffus-Rekomposition je Member wird bewusst weggelassen, weil die
Ensemble-Streuung die **Form** der Unsicherheit liefert, nicht eine absolute
Kurve. Ehrlich benannte Näherung: der GHI-Faktor wird auf das DC-Leistungsband
angewandt, als skaliere Leistung linear mit GHI — nur in erster Ordnung wahr.

Der deterministische GHI-Nenner benötigt alle vier GHI-Werte der UTC-Stunde. Fehlende Temperatur, DNI oder DHI ändern diesen Nenner nicht.

**Fusion per Envelope-Max (nie multipliziert).** Pro Slot gewinnt das breitere
Band: `p10 = min(gelernt.p10, f10)`, `p90 = max(gelernt.p90, f90)`, `p50` bleibt
der gelernte Median. **Warum nicht multiplizieren:** der gelernte Residuenring
enthält den Wetterfehler der Klasse bereits — ein Produkt zählte den
Wetteranteil **doppelt**; die Hüllkurve addiert nur die zusätzliche Spreizung,
die das Ensemble heute über die Klimatologie hinaus sieht. **Cold-Start-Gewinn:**
ist das gelernte Band noch die neutrale Identität, liefert das Ensemble die ganze
Spreizung um p50 = 1,0 — echte Wetterstreuung, bevor der Ring Evidenz hat.

**Betrieb.** Eigener Fetch auf ~3-h-Kadenz (Ensembles aktualisieren
~6-stündlich), **nur im Speicher** gecacht (nicht persistiert, kein
Store-Schema-Bump). Eine Stunde mit zu wenigen nutzbaren Membern oder
deterministischem GHI unter der Schwelle fällt auf das gelernte Band zurück.

**Nie tragend.** P50, Headline und Scoreboard bleiben **unberührt**;
jeder Ausfall degradiert **nahtlos** auf die gelernten Bänder. Das Ensemble ist
ein **Opt-in-Schalter, Standard AUS**, und ausdrücklich **keine Stufe der
Degradationsleiter** (§13).

Nur eine Erweiterung der unteren oder oberen Bandgrenze zählt als
Ensemble-Beitrag. Ein verfügbares Ensemble innerhalb des gelernten Bands
ändert dessen Herkunft nicht. Maßgeblich ist der ausgegebene Wert nach
Begrenzung und Rundung im jeweiligen Messbereich. Die AC-Bandsensoren
bewerten die AC-Grenzen separat. Erreicht der Wechselrichter bereits mit
dem gelernten P90 sein Limit, zählt eine reine DC-Erhöhung dort nicht.
Der Quellenstatus weist nach einem fehlgeschlagenen Abruf keine frühere
Bandbereitschaft als frisch aus.

**Herkunftsausweis.** Ein `band_source`-Attribut auf den P10/P90-Sensoren fasst
die heutigen Slots zusammen: `learned` (nur Ring), `envelope` (Ensemble hat
irgendwo geweitet) oder `ensemble` (gelernt überall kollabiert, Ensemble lieferte
die ganze Spreizung). Ergänzend liefert dasselbe Attribut sowie die
`get_forecast`-Antwort ein `band_source_by_day`: pro **lokalem Tag** die Zahl der
Slots je Herkunft (`bin`/`envelope`/`ensemble`/`neutral`) — so ist sichtbar,
welche Prognosetage tatsächlich ein trainiertes Band tragen, ohne eine
Slot-Karte in den Recorder zu schreiben (per `_unrecorded_attributes`
ausgenommen). **Kopplung:** `band_source` und `band_source_by_day` existieren
**nur, solange ein Band existiert** — ein quantiles-off- oder
Cold-Start-Zyklus liefert weder Band-Kurven noch eine Herkunftsangabe.

### §11.4 Nutzung durch Konsumenten

<a id="req-unc-0018"></a>
**REQ-UNC-0018** · P50 dient als Planungshilfe, P10 als konservative Reserve und P90 als Hinweis zur Lastverschiebung.

[REQ-UNC-0012](requirements/UNC.md#req-unc-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UNC-0012 · Externe Nutzung der Bänder**

Externe Verbraucher sollen P50 für die Planung, P10 als konservative Reserve und P90 als Hinweis zur Lastverschiebung heranziehen.

**Abnahme** Bei einer manuellen Prüfung des externen Verbrauchers sind diese drei Verwendungszwecke den drei Größen entsprechend zugeordnet. (UC-0011)

</details>

Für die AC-Planung dient die zentrale AC-Punktprognose. Ein empirisches P50
gibt es für DC (§11.2). P10 dient als konservative Reserve, P90 zur
Abschätzung möglicher Überschüsse. Die Messbasis muss jeweils übereinstimmen.

## §12 Bootstrap und Re-Bootstrap: Lernzustand aus Historie rekonstruieren

<a id="req-bst-0017"></a>
**REQ-BST-0017** · Bootstrap rekonstruiert Lernzustände aus historischer Strahlung und Messwerten, prüft deren Herkunft und erlaubt eine Vorschau vor Übernahme.

[REQ-BST-0002](requirements/BST.md#req-bst-0002)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0002 · Historische Rekonstruktion**

Der Bootstrap muss einen aus historischen Daten rekonstruierten Lernstand vor der eigentlichen Übernahme als Vorschau ausgeben können.

**Abnahme** Ein Aufruf im Vorschau-Modus nennt neue und erhaltene Lernbereiche und verändert den bisherigen Store nicht. (UC-0012)

</details>

### §12.1 Zweck und Verbindlichkeit

<a id="req-bst-0018"></a>
**REQ-BST-0018** · Vortagswetter hat Vorrang, eingeschränkte Herkunft darf bei erfüllten Schutzregeln nur das Geometrietraining stützen.

[REQ-BST-0003](requirements/BST.md#req-bst-0003) [REQ-BST-0004](requirements/BST.md#req-bst-0004) [REQ-BST-0033](requirements/BST.md#req-bst-0033) [REQ-BST-0038](requirements/BST.md#req-bst-0038) [REQ-BST-0039](requirements/BST.md#req-bst-0039) [REQ-BST-0045](requirements/BST.md#req-bst-0045) [REQ-BST-0046](requirements/BST.md#req-bst-0046) [REQ-BST-0047](requirements/BST.md#req-bst-0047) [REQ-BST-0048](requirements/BST.md#req-bst-0048) [REQ-SEC-0001](requirements/SEC.md#req-sec-0001)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0003 · Wetterherkunft je Fenster**

Der historische Abruf muss Previous-Runs priorisieren und bei fehlender Vortagsstrahlung fensterweise mit Herkunftshinweis auf historische Analysedaten ausweichen.

**Abnahme** Ein erfolgreicher Vortagsabruf zählt als as_issued und bei Ausfall beider Anbieterpfade liefert der Lauf einen Fehler. (UC-0012)

**REQ-BST-0004 · Herkunftsgate für Prognoselerner**

Der Bootstrap darf Bias und Quantile nur mit vollständig belegten Vortagsdaten aller erforderlichen Tageslichtstunden des betreffenden Tages trainieren.

**Abnahme** Ein ansonsten geeigneter Tag mit Analysewetter fließt ausschließlich in die Shademap ein, während ein gesonderter vollständig belegter Tag die Prognoselerner trainieren kann. (UC-0012)

**REQ-BST-0033 · Pflichtfelder historischer Wetterstunden**

Der historische Parser muss Zeilen ohne verwertbaren Zeitstempel, Temperatur oder Strahlung auslassen.

**Abnahme** Fehlt in einem zweistündigen Payload die Temperatur einer Stunde, bleibt nur die andere Stunde. Ein nicht zeichenförmiger Zeitstempel wird ebenfalls ausgelassen. (UC-0012)

**REQ-BST-0038 · Zeitlimit für historischen Abruf**

Der historische HTTP-Abruf muss das konfigurierte Zeitlimit an die Session übergeben.

**Abnahme** Die Testsession erhält den ursprünglichen Pfad und Parameter sowie ein ClientTimeout mit dem vorgesehenen Limit. (UC-0012)

**REQ-BST-0039 · Unvollständige Wetterherkunft**

Der Bootstrap muss fehlenden und unbestätigten Wetterkontext je Stunde in seiner Herkunftszusammenfassung unterscheiden.

**Abnahme** Bei zweimal fehlender Sichtweite weist die Zusammenfassung zwei Stunden fehlenden Kontext aus, nach Ersatzabruf erscheint die Herkunft mit unbestätigtem Kontext. (UC-0012)

**REQ-BST-0045 · Lesbares historisches Antwortformat**

Der historische Parser muss fehlende Stundenobjekte und ungültige Zeitachsen mit einem Validierungsfehler melden.

**Abnahme** Ein Payload ohne Stundenobjekt und einer ohne gültige Zeitliste erzeugen ValueError. (UC-0012)

**REQ-BST-0046 · Optionaler historischer Wetterkontext**

Der historische Parser muss verfügbare Schneehöhe und Sichtweite übernehmen und fehlenden Kontext als fehlend behandeln.

**Abnahme** Ein belegter Schneewert von 0,05 m bleibt erhalten. Eine Stunde ohne Sichtwert bleibt None, während ein vorhandener Wert 24000 m erhalten bleibt. (UC-0012)

**REQ-BST-0047 · Nichtnegative historische Strahlung**

Der historische Parser muss numerisch negative Strahlung auf null begrenzen.

**Abnahme** Eine Stunde mit drei negativen Strahlungseingängen liefert für GHI, DNI und DHI jeweils null. (UC-0012)

**REQ-BST-0048 · Numerisch gültiges historisches Wetter**

Die numerische Konvertierung muss unlesbare und nicht endliche Wetterwerte als fehlend behandeln.

**Abnahme** NaN, Inf und nichtnumerischer Text ergeben None, eine Zahl und numerischer Text ergeben denselben entsprechenden Zahlenwert. (UC-0012)

**REQ-SEC-0001 · Redigierte Abruffehler**

Fehler des historischen Wetterabrufs müssen ohne Standortdaten, Anfrage-URL und Anbieterinhalte bis zu Meldung, Log und verketteter Ausnahme weitergegeben werden.

**Abnahme** Ein fehlerhafter Anbieter liefert eine Antwort mit Koordinaten und Testinhalt und keines dieser Merkmale erscheint im ausgegebenen Fehler oder Log. (UC-0012)

</details>

Boolesche Wetterwerte gelten auch in historischen Antworten als fehlend.
Fehlt ein Strahlungswert oder die Temperatur, entfällt die Stunde. Fehlende
Kontextwerte werden in `missing_context` ausgewiesen und schließen die
Einstufung als `as_issued` aus. Numerische Nullen sind gültig.

Ein Bootstrap füllt Bias-, Shademap- und Quantilspeicher aus **Forecasts
as-issued** (Open-Meteo Previous-Runs) gegen die **gemessenen** Langzeitstatistiken
vor — er verkürzt die kalte Anlaufzeit um Monate. Verbindlichkeit: **Pflicht zu
versuchen, kein Blocker.** Subjekt ist dabei der **einzelne Bootstrap-Lauf**
(die Aktion aus §12.2 wie der CLI-Weg aus §12.3), nicht die laufende
Integration: der Lauf versucht zuerst die Previous-Runs-API; liefert sie für
ein Chunk-Fenster keine as-issued-Strahlung, fällt **dieses Fenster** mit einer
WARNING auf die Historical-Forecast-API zurück (Analyse statt as-issued, für
die geometrische Shademap weiterhin nützlich — das Antwortfeld
`weather_source` weist das aus). Schlägt auch der Fallback fehl, endet der Lauf
mit einem klaren Fehler (§12.2) statt mit Halbdaten — und die Integration selbst
blockiert zu keinem Zeitpunkt: ohne Bootstrap läuft sie einfach kalt an.

Der Abruf fragt Strahlung, Temperatur und Kontext zuerst mit `_previous_day1` an. Weist der Anbieter die Variablenkombination zurück, nutzt der Bootstrap Day-1-Strahlung mit separat gekennzeichnetem Kontext ohne bestätigten Vorlauf. Antwort und exportierte Bootstrap-Datei weisen die Herkunft und fehlende Werte je Kontextfeld für die Wetterstunden der tatsächlich zum Lernen verwendeten lokalen Tage aus. Vollständig verworfene Tage gehen in diese Herkunftsstatistik nicht ein. `as_issued` erfordert vollständig belegten Day-1-Kontext. `day1_partial_context`, `day1_radiation_unverified_context` und `analysis_fallback` kennzeichnen die jeweiligen Einschränkungen. Bei mehreren Herkünften enthält die Zusammenfassung `mixed` und die Stundenanzahlen.

Bei Fehlern des historischen Abrufs dürfen weder Anwendertext noch Logs
oder verkettete Ausnahmen die Anfrage-URL, Standortdaten oder Teile der
Antwort enthalten. Die Ablehnung der Variablenkombination (HTTP 400) bleibt
für den zweiten Abruf mit eingeschränktem Kontext erkennbar.

**Trainingsherkunft.** Für θ und operative Quantile benötigen alle
erforderlichen Tageslichtstunden des lokalen Tages vollständige
`as_issued`-Daten und Messwerte aller zugeordneten Module. Ein einziger Tag mit gemischter Herkunft entwertet keine
anderen Tage. Die Shademap darf auch geeignete Analyse- und eingeschränkte
Day-1-Daten bei belegter Schneelage und erfüllten Geometrieprüfungen nutzen.
`training_provenance` nennt die beitragenden Ortsdaten und Quellen je
Lerner (`shademap`, `bias`, `quantile`). Diese Day-1-Rekonstruktion ist
vom archivierten Ausgabezeitpunkt der HA-Prognose zu unterscheiden.

### §12.2 Standardweg: die Aktion `run_bootstrap`

<a id="req-bst-0019"></a>
**REQ-BST-0019** · run_bootstrap verwendet die aktuelle Anlage und den Recorder, sperrt parallele Läufe und importiert erst bei ausdrücklich deaktivierter Vorschau.

[REQ-BST-0005](requirements/BST.md#req-bst-0005) [REQ-BST-0006](requirements/BST.md#req-bst-0006) [REQ-BST-0040](requirements/BST.md#req-bst-0040) [REQ-BST-0041](requirements/BST.md#req-bst-0041) [REQ-BST-0052](requirements/BST.md#req-bst-0052) [REQ-REL-0003](requirements/REL.md#req-rel-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0005 · Trockenlauf als Standard**

Die Aktion run_bootstrap muss mit der Live-Anlage standardmäßig eine reine Vorschau liefern und darf nur mit ausdrücklich ausgeschaltetem Trockenlauf importieren.

**Abnahme** Ohne dry_run bleibt imported falsch und der Store unverändert, mit dry_run false wird der vorbereitete Payload übernommen. (UC-0012)

**REQ-BST-0006 · Lokaler Datumsbereich**

Der Datumsbereich für run_bootstrap muss in der HA-Zeitzone enden und eine explizit überlange Spanne ablehnen.

**Abnahme** Ohne Enddatum ergibt sich lokal gestern und eine explizite Spanne über 1826 Tage führt zur Validierungsfehlermeldung. (UC-0012)

**REQ-BST-0040 · Inklusive Wetterfenster**

Die Bootstrap-Aktion muss Mehrmonatsintervalle in lückenlose inklusive Abruffenster teilen.

**Abnahme** In einer mehr als drei Monate langen Spanne beginnt das zweite Fenster am Tag nach dem Ende des ersten und das letzte endet am geforderten Tag. (UC-0012)

**REQ-BST-0041 · Fehlende Bootstrap-Datengrundlage**

Die Bootstrap-Aktion muss bei fehlender historischer Mess- oder Wettergrundlage mit einer handlungsleitenden Validierungsmeldung abbrechen.

**Abnahme** Fehlender Recorder, fehlende Messquellen, leere Recorder-Daten oder fehlendes brauchbares Wetter liefern jeweils ServiceValidationError mit passender Ursache. (UC-0012)

**REQ-BST-0052 · Gültige Bootstrap-Datumsgrenzen**

Die Bootstrap-Aktion muss unlesbare Datumsangaben und ein Enddatum vor dem Startdatum ablehnen.

**Abnahme** Ein nicht parsebares Startdatum und ein invertierter Datumsbereich erzeugen eine zum Feld oder Bereich passende Validierungsmeldung. (UC-0012)

**REQ-REL-0003 · Exklusive Bootstrap-Arbeit**

Der Bootstrap muss Anlagenoperationen serialisieren und vor Abschluss bei Unload oder unverträglichem Zonenwechsel abbrechen.

**Abnahme** Ein zweiter Bootstrap unter besetztem Lock wird abgewiesen und ein vor der Übernahme gestoppter oder in eine andere Zeitzone verschobener Lauf schreibt keinen Lernstand. (UC-0012)

</details>

`balcony_solar_forecast.run_bootstrap` läuft **in-process** in den
Entwicklerwerkzeugen — ohne Long-Lived-Token, ohne `site.json`, und **immer mit
der Live-Config** dieser Installation (`coordinator._site`). Ein Site-Irrtum ist
damit strukturell ausgeschlossen. Die Datumswahl, alle Wetterfenster, Recorder-Abruf und
Berechnung verwenden dieselbe HA-Zeitzone. Ändert sich die konfigurierte
oder aktive lokale Zone während der Vorbereitung, bricht die Aktion vor
dem Import oder der Ausgabe eines Trockenlaufplans mit einem Fehler ab.

**Datenbeschaffung.** (a) Wetter über die integrationseigene aiohttp-Session
(`aiohttp_client.async_get_clientsession`) vom Previous-Runs-API mit
Historical-Forecast-Fallback, gechunkt in `BOOTSTRAP_WEATHER_CHUNK_DAYS`-Fenster
(~90 Tage), damit ein Mehrjahres-Request kein Provider-Limit reißt. (b) Actuals
über einen **In-Process-`statistics_during_period`-Read im Recorder-Executor**
(nicht die WebSocket-API) über die `actual_entity` der Ebenen — numerische
Zeilen-`start` sind hier Epoch-**Sekunden**; der Reduce nutzt deshalb dasselbe
`_actuals._stat_row_hour_key`-Muster mit dem Größentest aus §9.7.

**Ausführung und Lock.** Der reine Rekonstruktions-Kern (`accumulate_days`)
läuft im Executor mit INFO-Fortschrittslogs. `LearnerOperations` serialisiert
Nightly, Bootstrap, direkten Import, Reset und Rollback je Entry. Wartende
Operationen laufen danach weiter; ein zweiter `run_bootstrap` wird bei belegtem
Lock sofort mit `ServiceValidationError` abgewiesen. Der Import innerhalb
desselben Bootstrap-Tasks ist gezielt reentrant. Beim Unload/HA-Stop werden
laufende und wartende Operationen abgebrochen und abgewartet, bevor der Store
abschließend geschrieben wird. Ein noch auslaufender reiner Executor-Job kann
danach keinen Learnerzustand importieren; neue Operationen werden abgelehnt.

**Sicherheit: `dry_run` Default TRUE.** Der erste Aufruf holt, rekonstruiert und
liefert nur die Summary, **ohne** den Store zu berühren. Erst ein expliziter
`dry_run: false` importiert über denselben Pfad wie `import_bootstrap`
(`coordinator.async_import_bootstrap`: Rollback-Snapshot, Clamp/Cap, Quantile,
Refresh), sodass die importierte Shademap sofort die nächste servierte Kurve
formt.

**Antwort.** Die Aktion liefert **immer** die Summary
`{days_used, days_skipped, date_range, weather_source, hours_by_weather_source, hours_missing_context, training_provenance, bias_cells,
shademap_channels, shademap_bins, shademap_samples, quantile_bins,
quantile_samples, imported, duration_s}`; im Dry-Run zusätzlich ein `hint` auf
`dry_run: false`.

**Fehlerbilder** (kein Recorder, keine Actuals im Zeitraum, Open-Meteo-Fehler,
leerer oder invertierter Zeitraum, keine `actual_entity`, keine nutzbaren Tage)
werden als `ServiceValidationError` mit verständlicher Meldung zurückgegeben, nie
als Traceback.

**Default-Zeitraum:** `end` = gestern (lokal), `start` = heute −
`BOOTSTRAP_DEFAULT_MAX_DAYS`. Der Deckel ist großzügig, weil Tage ohne Actuals
übersprungen werden — ein zu weiter Start korrigiert sich selbst. Zwei
Leitplanken für **explizite** Angaben: ein zukünftiges `end_date` wird auf
gestern geklemmt (es kann noch keine Actuals tragen — ein Fehler würde einen
Tippfehler bestrafen), und eine Spannweite über `BOOTSTRAP_MAX_RANGE_DAYS`
(1826 Tage = 5 Kalenderjahre inkl. Schalttag) wird mit
`ServiceValidationError` **abgelehnt**: anders als die gedeckelte Default-Range
korrigiert sich eine explizite Mehrjahres-Range nicht billig selbst — ein
einzelner Service-Call würde stundenlang Wetter-Chunks holen und
rekonstruieren (die Aktion in den Entwicklerwerkzeugen kennt kein Timeout).
Stattdessen aufeinanderfolgende Bootstraps fahren.

### §12.3 Offline-/CI-Weg: `scripts/backfill.py`

<a id="req-bst-0020"></a>
**REQ-BST-0020** · Der CLI-Backfill verlangt eine Standortdatei oder eine ausdrückliche Beispielwahl und gibt der Datei Vorrang.

[REQ-BST-0007](requirements/BST.md#req-bst-0007)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0007 · Expliziter CLI-Standort**

Der CLI-Backfill muss vor Datenzugriff eine Standortdatei oder ausdrückliche Auswahl des Beispielstandorts verlangen.

**Abnahme** Bei fehlender Angabe endet der CLI-Aufruf mit Status 2 vor Netzverkehr und bei beiden Optionen gewinnt unverändert die Standortdatei. (UC-0012)

</details>

Der externe Einzeiler bleibt der Offline- und CI-Weg (Dev-Rechner, nicht auf der
HA-Box).

- **`--site` ist Pflicht** (Site-Objekt in der `SiteConfig.from_dict`-Form, wie
  der Config-Flow es speichert). Ohne `--site` bricht der Lauf **vor dem ersten
  Fetch** mit einer handlungsleitenden Meldung ab (**Exit-Code 2**), die den
  Aktions-Weg, den Export der Live-Config und das Opt-in nennt. Ein stiller
  Rückfall auf `DEFAULT_SITE` existiert nicht.
- **`--use-default-site`** ist das ausdrückliche Opt-in auf `const.DEFAULT_SITE`
  (Demo, Tests, CI) und protokolliert eine deutliche WARNING mit den bekannten
  Abweichungen aus §7.8.
- Werden **beide** angegeben, gewinnt `--site`.

### §12.4 Gemeinsamer HA-freier Kern

<a id="req-bst-0021"></a>
**REQ-BST-0021** · HA und CLI rekonstruieren lokale Tage mit gleicher Physik und verwenden für jeden Tag nur den zuvor bekannten Lernstand.

[REQ-BST-0008](requirements/BST.md#req-bst-0008) [REQ-BST-0009](requirements/BST.md#req-bst-0009) [REQ-BST-0010](requirements/BST.md#req-bst-0010) [REQ-BST-0011](requirements/BST.md#req-bst-0011) [REQ-BST-0012](requirements/BST.md#req-bst-0012) [REQ-BST-0025](requirements/BST.md#req-bst-0025) [REQ-BST-0026](requirements/BST.md#req-bst-0026) [REQ-BST-0028](requirements/BST.md#req-bst-0028) [REQ-BST-0031](requirements/BST.md#req-bst-0031) [REQ-BST-0032](requirements/BST.md#req-bst-0032) [REQ-BST-0034](requirements/BST.md#req-bst-0034) [REQ-BST-0035](requirements/BST.md#req-bst-0035) [REQ-BST-0036](requirements/BST.md#req-bst-0036) [REQ-BST-0037](requirements/BST.md#req-bst-0037) [REQ-BST-0042](requirements/BST.md#req-bst-0042) [REQ-BST-0049](requirements/BST.md#req-bst-0049) [REQ-LRN-0118](requirements/LRN.md#req-lrn-0118)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0008 · Gemeinsamer Rekonstruktionskern**

HA und CLI müssen bei denselben Eingaben byte-identische Bootstrap-Daten aus dem gemeinsamen HA-freien Kern erzeugen.

**Abnahme** Dieselben Standort-, Mess- und Wetterdaten ergeben über Aktionskern und CLI byte-identische JSON-Daten. (UC-0012)

**REQ-BST-0009 · Walk-forward ohne spätere Labels**

Die historische Tagesprognose muss vor jeder Lernmutation mit dem nur aus früheren Tagen verfügbaren Lernstand berechnet werden.

**Abnahme** Eine Änderung der Messung am zweiten Tag ändert dessen vorab erzeugte Grundlage nicht und kann erst den Lernstand nach dem Tag verändern. (UC-0012)

**REQ-BST-0010 · UTC-Intervallzuordnung**

Der Bootstrap muss den Endstempel historischer Strahlung der vorherigen Recorder-Stunde zuordnen und doppelte lokale Herbststunden getrennt halten.

**Abnahme** Zwei UTC-Stunden mit gleicher lokaler Uhrzeit bleiben getrennte Schlüssel und ein Wetter-Endstempel um elf UTC verbindet sich mit Recorder-Beginn um zehn UTC. (UC-0012)

**REQ-BST-0011 · Tageshygiene vor Mutation**

Ungültige, doppelte, eingefrorene oder unzureichend belegte Modulstunden müssen einen Bootstrap-Tag vor jeder Lernmutation verwerfen.

**Abnahme** Ein Tag mit doppelter Stunde oder zu geringer Tageslichtabdeckung hinterlässt keine neue Lernzelle und kann nach gültiger Korrektur angenommen werden. (UC-0012)

**REQ-BST-0012 · Laufbezogene Idempotenz**

Ein bereits erfolgreich verarbeiteter lokaler Tag darf denselben Akkumulator nicht ein zweites Mal trainieren.

**Abnahme** Zwei erfolgreiche Einlieferungsversuche desselben lokalen Tags ergeben denselben Zustand wie nur der erste. (UC-0012)

**REQ-BST-0025 · Begrenzte Shademap-Startbelegung**

Der Bootstrap-Export muss die Beobachtungszahl je Shademap-Zelle auf das konfigurierte Startmaximum begrenzen.

**Abnahme** Ein gesättigter Bin behält seine gelernte Transmittanz und wird mit dem Standardlimit oder einem niedrigeren benutzerdefinierten Limit exportiert. (UC-0012)

**REQ-BST-0026 · Gültiges UTC-Abdeckungsfenster**

Die historische Rekonstruktion muss ungültige Zeitfenster zur Abdeckungsprüfung ablehnen.

**Abnahme** Bei einem leeren, zweitägigen oder zeitzonenlosen Zeitfenster signalisiert die Intervallbildung einen ValueError. (UC-0012)

**REQ-BST-0028 · Tagesfortschritt**

Die Rekonstruktion muss je geprüftem Kalendertag den Fortschrittscallback einmal mit laufender Nummer und Gesamtzahl aufrufen.

**Abnahme** Drei geprüfte Tage ergeben die Meldungen (1, 3), (2, 3) und (3, 3), einschließlich verworfener Tage. (UC-0012)

**REQ-BST-0031 · Formtreue Tagesdisaggregation**

Der Rekonstruktionskern muss vorhandene Stundenwerte übernehmen und ersatzweise eine vorhandene gemessene Tagessumme proportional auf positive Modellstunden verteilen.

**Abnahme** 800 Wh und positive Modellanteile im Verhältnis 1 zu 3 ergeben 200 und 600 Wh, eine modellierte Nullstunde und fehlende Messdaten liefern kein Label. (UC-0012)

**REQ-BST-0032 · Tagesweise Messzuordnung**

Der Bootstrap muss Wetterstunden nach lokalem Datum gruppieren und die Messreihen auf die Stunden der aktuellen Tagesgruppe begrenzen.

**Abnahme** Zwei Kalendertage bleiben getrennt und die ausgewählte Tagesgruppe enthält nur ihre passenden Messstunden. (UC-0012)

**REQ-BST-0034 · Deckungsgleiche Bias-Basis im Bootstrap**

Der Bootstrap-Bias muss die korrigierte Energie der gemessenen Teilmenge als Modellbasis verwenden.

**Abnahme** Ein passend gemessener Teil einer Anlage hält die gelernten Faktoren nahe eins. (UC-0012)

**REQ-BST-0035 · Statische Mischstunde im Bootstrap**

Der Bootstrap darf eine Stunde mit statischem Horizontübergang innerhalb der Stunde für die Shademap nicht verwenden.

**Abnahme** Ein den statischen Rand kreuzendes Stundenintervall erzeugt keinen Shade-Bin. (UC-0012)

**REQ-BST-0036 · Schneefilter im Bootstrap**

Der Bootstrap muss Schneestunden beim Geometrietraining auslassen.

**Abnahme** Ausschließlich verschneite sonst geeignete Stunden erzeugen keinen Shade-Bin. (UC-0012)

**REQ-BST-0037 · Deterministische Rekonstruktion**

Der Bootstrap-Kern muss für dieselben Eingaben und denselben Erzeugungszeitpunkt denselben serialisierten Lernzustand liefern.

**Abnahme** Zwei unabhängige Rekonstruktionen mit identischer Eingabe ergeben dasselbe JSON. (UC-0012)

**REQ-BST-0042 · Gemeinsame Stundenphysik**

Die Bootstrap-Stundenkurve muss Slow-only-Zelltemperatur aus der tatsächlichen POA und die ungegatete Beam-Referenz wie der Live-Pfad berechnen.

**Abnahme** Eine per Hand vorgegebene Referenz mit aktiver Shademap ergibt Quotient und Theta eins, und eine statisch opake Stunde hat passende ungegatete Live- und Bootstrap-Referenzwerte. (UC-0012)

**REQ-BST-0049 · Geometrietraining nur aus Stundenmessung**

Der Bootstrap darf die Shademap ausschließlich mit tatsächlich gemessenen Stundenwerten trainieren.

**Abnahme** Bei gleicher Tagesenergiemenge trägt die echte Stundenmessreihe zum Geometrietraining bei, während die proportional disaggregierte Tagessumme keinen Shade-Bin erzeugt. (UC-0012)

**REQ-LRN-0118 · Bootstrap-Geometrie der Messkanäle**

Der Bootstrap muss geeignete Stundenmessungen als geometrische Evidenz je zugeordnetem Modul speichern.

**Abnahme** Ein geeigneter klarer Tag erzeugt plausible Shade-Bins in den gemessenen Frontmodulen, während ein ungemessener Nachbar keinen eigenen Bin erhält. (UC-0012)

</details>

Die Referenz für Tagesklarheit und Produktionsausfall berücksichtigt die
elektrische Begrenzung der gesamten Gruppe einschließlich ungemessener
Module. Erst danach wird die DC-Energie der tatsächlich gemessenen Teilmenge
summiert. Unbegrenzte Werte bleiben für die physikalische Ursachenanalyse
erhalten. Temperaturumrechnung, Begrenzung und Ausschluss von Mischstunden
verwenden dieselben fachlichen Regeln in Stunden- und Viertelstundenrechnung.
Bias und Quantile verwenden eine Stunde nur, wenn die vier Viertelstundenstarts
demselben solaren Tagesabschnitt angehören (`learning_inputs.solar_hour_part`).
Wechsel der Wolkenklasse innerhalb einer Stunde sind mit historischem
Stundenwetter nicht erkennbar.

Historische Open-Meteo-Strahlungswerte sind Mittel der vorausgehenden Stunde:
`parse_hourly_payload` verschiebt ihren Endstempel um eine Stunde auf den
UTC-Intervallstart. Wolkenschichten, Sichtweite und Schneehöhe werden am Anfang dieses Intervalls nachgeschlagen. Sonnenpositionen werden am Mittelpunkt dieser Stunde
berechnet. Tagesgruppen, Ist-Zuordnung und Quantil-Evidenzdatum verwenden die
übergebene lokale Zeitzone (ohne Angabe UTC); UTC-Stundenidentitäten bleiben
auch bei Sommerzeitwechseln getrennt.

Numerisch ungültige DC-Stunden (NaN/Inf, negative, boolesche oder unlesbare
Werte), mehrere vorhandene Recorder-Mittelwerte je Kanal und UTC-Stunde
(auch identische), fehlende gemeterte Kanäle, eingefrorene positive Stundenfolgen und
Kollapstage verwerfen den gesamten Bootstrap-Tag vor jeder Lernmutation.
Bias, Shademap, Quantile und Evidenzmarker bleiben unverändert. Eine gültige
Nullstunde allein ist kein Fehler. Der Kollapsvertrag entspricht dem
Live-Trainer (§9.8); gültige Wetterabweichungen bleiben Bias-/Quantillabels.
`core.measurement_quality` ist die gemeinsame numerische/Frozen-/Kollapsgrenze.
Pro gemetertem Kanal müssen mindestens 75 % (aufgerundet) der übergebenen
Wetterstunden mit positivem Sonnenhöhen-Mittelpunkt ein gültiges DC-Label haben.
Dieser niedrigschwellige Einzeltagkern bezieht seine Abdeckung auf den
übergebenen Wetterinput. Die produktiven HA-/CLI-Aufrufer aktivieren zusätzlich
`accumulate_days(require_complete_day=True)`: Jede geometrische Tageslichtstunde
des vollständigen lokalen Tages muss Wetterdaten tragen; auf jedem Messkanal
müssen mindestens 75 % dieser vollständigen Tageslichtstunden vorhanden sein.
`core.daylight` ist dafür die gemeinsame UTC-Stundengrenze mit dem Live-Reader;
auch bei nichtganzzahligen UTC-Offsets liegt der Sonnenmittelpunkt bei UTC :30.
Ein bereits erfolgreich
verarbeiteter lokaler Tag wird innerhalb desselben Akkumulators nicht erneut
trainiert; verworfene Tage können mit korrigierten Eingaben erneut versucht werden.
Der Idempotenzmarker ist laufbezogen und wird nicht als neue Store-Sektion persistiert.

Beide Wege teilen denselben Kern: `core/bootstrap_build.py` (Rekonstruktions-
und Akkumulationsmathematik) und `core/openmeteo_backfill.py` (Previous-Runs- /
Historical-Forecast-Fetch, `PREVIOUS_RUN_LEAD_DAY` = 1, also der ~24 h vor der
Gültigkeit prognostizierte Wert). Die emittierten Bootstrap-Dicts sind
**byte-identisch** — das ist regressionsgetestet (§21).

Der Kern spiegelt die Live-Physik: dieselben `core/`-Funktionen, dieselben
Tageshygiene-Gates wie der nächtliche Trainer (§9.8), dieselbe
beam-referenzierte Transmittanz gegen die **ungegatete** Beam-Referenz (§9.1),
und **Speicherung immer je Ebene** (§9.2), auch für gruppierte Ebenen. Liegen
echte stündliche Ist-Werte vor, werden sie wie im Live-Pfad nur auf der
Schnittmenge aller gemeterten Kanäle verwendet; ein Port-Gap ist weder ein
partieller Site-Wert noch ein 0-Wh-Label. Sonst wird eine Tagessumme formerhaltend
über die Tageslichtstunden verteilt. Ersatzzahlen aus der Tagessumme
können bei geeigneter Wetterherkunft Bias und Quantile stützen. Die
Schattenkarte erfordert echte Stundenmessungen, weil eine Tagessumme
keinen Zeitpunkt der Verschattung belegt.

Die Rekonstruktion ist eine **Walk-forward-Simulation**. Für jeden historischen
Tag werden Shademap und θ **vor** dessen Labels eingefroren; daraus entsteht
zuerst die physisch gruppengeclampte Slow-only-Kurve. Gegen diese vorab
ausgegebene Kurve trainiert θ, und die Quantilresiduen verwenden dieselbe
Slow-only-Kurve plus das **vor dem Tag** bekannte θ und den anschließenden
zweiten Gruppen-Clamp. Die thermische Umrechnung verwendet die tatsächliche
Slow-only-POA, keine Skalierung der bereits temperaturkorrigierten Rohleistung.
`core.plane_physics` ist die gemeinsame Physik von Live und Bootstrap. Erst danach dürfen die
Labels des Tages den Zustand für den Folgetag verändern. Damit korrigiert θ
keinen bereits von der Shademap erklärten Verlust doppelt und das Quantilziel
fließt nicht in seine eigene Prognose ein. Der Bootstrap-RLS-Schritt delegiert
an denselben Live-Trainer und übernimmt damit insbesondere dessen
Tagesabschnitts-Energie-Gate.

### §12.5 Import-Semantik

<a id="req-bst-0022"></a>
**REQ-BST-0022** · Ein Import prüft Ziel, Signatur, Herkunft und Speicherbarkeit und ersetzt erst nach bestätigter Sicherung die zugelassenen Lernbereiche.

[REQ-BST-0013](requirements/BST.md#req-bst-0013) [REQ-BST-0014](requirements/BST.md#req-bst-0014) [REQ-BST-0015](requirements/BST.md#req-bst-0015) [REQ-BST-0024](requirements/BST.md#req-bst-0024) [REQ-BST-0027](requirements/BST.md#req-bst-0027) [REQ-BST-0030](requirements/BST.md#req-bst-0030) [REQ-BST-0043](requirements/BST.md#req-bst-0043) [REQ-BST-0044](requirements/BST.md#req-bst-0044) [REQ-BST-0051](requirements/BST.md#req-bst-0051) [REQ-BST-0053](requirements/BST.md#req-bst-0053) [REQ-BST-0054](requirements/BST.md#req-bst-0054) [REQ-SEC-0002](requirements/SEC.md#req-sec-0002) [REQ-STO-0003](requirements/STO.md#req-sto-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0013 · Validierter Ersatz von Lernzustand**

Ein Import muss zugelassene Lernbereiche als ganze Bereiche ersetzen und eine vorhandene Quantilhistorie bei fehlendem Quantilabschnitt erhalten.

**Abnahme** Ein zulässiger Payload mit leeren Bias-Zellen und ohne Quantilabschnitt löscht die Bias-Zellen und bewahrt die bisherigen Quantile. (UC-0012)

**REQ-BST-0014 · Signatur und Trainingsherkunft**

Der Import muss eine abweichende Standortsignatur oder einen Widerspruch der Trainingsbelege vor einer Übernahme ablehnen.

**Abnahme** Ein Payload für eine andere Geometrie und ein Payload mit widersprüchlicher Trainingsherkunft verändern weder Lernzustand noch Rücksetzring. (UC-0012)

**REQ-BST-0015 · Vollständige Importvorschau**

Die Importvorschau muss dieselben Eingaben wie die Übernahme prüfen und Ziel, Zeitraum und Abschnittsentscheidungen mit Zählungen liefern.

**Abnahme** Eine Vorschau und anschließende Übernahme desselben Payloads liefern dieselben Abschnittsentscheidungen, wobei nur die Übernahme speichert. (UC-0012)

**REQ-BST-0024 · Unterstützte Importversion**

Die Importprüfung muss eine nicht unterstützte oder nicht ganzzahlige Schemaversion vor der Übernahme zurückweisen.

**Abnahme** Eine Datei mit unbekannter ganzzahliger Version scheitert an der Schemaprüfung. Das bisherige Lernwissen bleibt erhalten. (UC-0012)

**REQ-BST-0027 · Tolerante Shademap-Nutzlast**

Der interne Shademap-Konverter muss unabhängig von der strikten Importprüfung fehlerhafte Kanäle einzeln verwerfen und gültige Zellen mit begrenzter Transmittanz und Belegung behalten.

**Abnahme** Ein gültiger Kanal bleibt neben einem Nicht-Dict-Kanal erhalten und eine insgesamt ungültige Form ergibt einen leeren Shademap-Zustand. (UC-0012)

**REQ-BST-0030 · Kernfelder des Bootstrap-Exports**

Der Bootstrap-Export muss die Schemaversion, Erzeugungszeit, Standortsignatur und serialisierten Lerner enthalten.

**Abnahme** Der Export einer bekannten Bias-Zelle und eines Shade-Bins ergibt die gültige Schemaversion und nach Laden dieselben Lernwerte. (UC-0012)

**REQ-BST-0043 · Begrenzte importierte Shademap-Evidenz**

Der Import muss die Zahl gutgeschriebener Proben je Shade-Bin deckeln und Lernparameter auf ihre gültigen Grenzen begrenzen.

**Abnahme** Eine übergroße Probenzahl und ein unzulässiger Tau-Wert landen auf den jeweiligen Höchstwerten und ein regulärer Bin bleibt unverändert. (UC-0012)

**REQ-BST-0044 · Import belegter Öffnungstage**

Der Shademap-Import muss gültige Öffnungsevidenz opaker Zellen mit ihrem Datum erhalten.

**Abnahme** Ein importierter Bin mit bekannten Evidenztagen enthält nach erneutem Serialisieren dieselben Tage. (UC-0012)

**REQ-BST-0051 · Kanonische Bootstrap-Standortsignatur**

Die Bootstrap-Standortsignatur muss relevante Geometrie abbilden und Änderungen der Darstellung, Quell-ID und gleichwertige Reihenfolgen unverändert lassen.

**Abnahme** Eine andere Modulorientierung ändert die Standortsignatur. Umgruppierte Reihenfolgen, reine Labeländerungen und eine andere Mess-Entity-ID lassen sie gleich. (UC-0012)

**REQ-BST-0053 · Strikte Struktur vor Bootstrap-Übernahme**

Der Import muss unspeicherbare Daten oder fehlerhafte Lernabschnitte vor Änderung der Lerner und des Rücksetzrings ablehnen.

**Abnahme** Ein fehlender erforderlicher Block, ein ungültiger Samplewert oder ein in HA unspeicherbarer Schlüssel lässt alle vorhandenen Lernabschnitte und Rücksetzpunkte unverändert. (UC-0012)

**REQ-BST-0054 · Erhalt der Prognoselerner bei unbestätigter Herkunft**

Der Bootstrap-Import muss Bias und Quantile bei unbestätigter Trainingsherkunft standardmäßig erhalten, auch wenn der vorbereitete Payload entsprechende Abschnitte enthält.

**Abnahme** Ein Payload mit geeigneter Shademap und unbestätigten Bias- und Quantilabschnitten ersetzt die Geometrie und übernimmt keine Prognoselerner. (UC-0012)

**REQ-SEC-0002 · Stabile Import-Zielbindung**

Der direkte Dateiimport muss durchgehend an dieselbe registrierte Coordinator-Instanz gebunden bleiben.

**Abnahme** Ein Reload während des Dateilesens führt beim Import zu einem Validierungsfehler ohne Übernahme in die neu geladene Anlage. (UC-0012)

**REQ-STO-0003 · Bestätigte atomare Übernahme**

Der Import darf den neuen Lernzustand erst nach bestätigter Sicherung mitsamt Rücksetzpunkt sichtbar machen.

**Abnahme** Ein erzwungener Schreibfehler und eine während des Imports fällige Routinepersistenz lassen die alten Lerner und bisherigen Rollback-Einträge unverändert. (UC-0012)

</details>

`import_bootstrap` bindet die Zielanlage vor dem Lesen der Datei. Nach dem
Einlesen muss dieselbe Coordinator-Instanz registriert sein, auch wenn nur
eine Anlage vorhanden war. Ein Reload beendet den Import ohne Übernahme.

Mit `dry_run: true` führt die Aktion dieselbe Prüfung ohne Übernahme,
Sicherung oder Neuberechnung durch. Die Vorschau zeigt Zielanlage, belegten
Zeitraum sowie Entscheidung und Anzahl der Einträge vor und nach dem Import
je Lernbereich. Die Antwort enthält `result.target`, `result.date_range`
und `result.sections` mit `action` (`replace` oder `preserve`), `before`
und `after`. Fehlen Datumsbelege, bleibt der Zeitraum unbekannt.
Bei `import_bootstrap` bleibt der Standard `false`. Bei `run_bootstrap`
ist er weiterhin `true`.

Ein Import **ersetzt** jeden zugelassenen Lernbereich als Ganzes. Die
validierten Einzelwerte werden nicht mit den bisherigen Zellen vermischt.

- `bias_state.cells` und `shademap_state.channels` sind Pflichtstrukturen.
  Explizit leere Maps unterscheiden sich von fehlenden oder beschädigten
  Abschnitten. Widersprüche zwischen belegten Trainingstagen, zugehörigen
  Daten und Wetterquellen führen zur Ablehnung. Wenn vorhanden, wird auch `quantile_state.bins` vorab geprüft.
  Fehlt der Quantilabschnitt, bleibt der vorhandene Ring erhalten.
- Bei rein geometrischen Belegen bleiben Bias und Quantile unverändert.
  Nur bei einer Altdatei mit unbekannter Trainingsherkunft erlaubt
  `allow_unverified_training: true` die ausdrückliche Übernahme ihrer
  Prognoselerner. Standard ist `false`. Belegte Analysewerte werden dadurch
  nicht zu Vortagsprognosen. Die Diagnose unterscheidet unbestätigte Importe
  von belegten Trainingsdaten.
- Vorschau und Import prüfen auch die Speicherbarkeit der Daten mit dem
  JSON-Encoder von HA, einschließlich Zählern und Schlüsseln. Bei einem
  Schreibfehler oder einer bis zum HA-Stopp aufgeschobenen Sicherung
  bleibt die Übernahme aus. Die alten Lerner und der Rücksetzring bleiben
  bis zur positiven Schreibbestätigung gültig. Ein bereits bestätigter
  Schreibvorgang bleibt auch bei Abbruch des Aufrufers wirksam.
- Alle Prüfungen erfolgen vor dem Rollback-Snapshot (§16.2). Bei Ablehnung
  ändern sich weder Lerner noch Rücksetzpunkte. Das tolerante Laden lokaler
  Speicherstände bleibt unabhängig von der Importprüfung.
- **Site-Signatur-Prüfung:** `bootstrap_build.site_signature` ist ein
  semantischer Digest über Standort, vollständige Ebenengeometrie und
  Horizonte, Shade-Pools, elektrische Gruppen samt Mitgliedschaft/Grenze/η,
  Albedo, bifazialen Gain sowie Klassifikator- und Bootstrap-Schemaversion.
  Mess-Entity-IDs und reine Gruppennamen bleiben draußen. So kann ein für eine
  andere Feature-Geometrie gebauter Payload den Lernzustand nicht still
  überschreiben. Ein Payload ohne Signatur wird akzeptiert, aber protokolliert.
- **n-Cap:** backfillte Shademap-Bins erhalten ihr `n` auf `BOOTSTRAP_MAX_BIN_N`
  gedeckelt, weil ihre Samples stundengeglättet sind — die feineren
  15-min-Live-Daten sollen sie schnell überschreiben.
- Unbekannte Schema-Versionen und beschädigte Strukturen werden abgewiesen.
  Fachliche Grenzwerte gültiger numerischer Inhalte werden weiterhin geklemmt.

### §12.6 Quantil-Seeding

<a id="req-bst-0023"></a>
**REQ-BST-0023** · Historische Quantile verwenden die erneut begrenzte Vorabprognose der gemessenen Module und dieselben Tages- und Fenstergrenzen wie der Nachtlauf.

[REQ-BST-0016](requirements/BST.md#req-bst-0016) [REQ-BST-0029](requirements/BST.md#req-bst-0029) [REQ-UNC-0013](requirements/UNC.md#req-unc-0013)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-BST-0016 · Walk-forward-Quantilseeding**

Das Bootstrap-Seeding muss die vorab korrigierte und erneut elektrisch begrenzte Prognose der gemessenen Module als Quantilreferenz verwenden.

**Abnahme** Bei einem Beispiel mit aktiver Gruppenbegrenzung entspricht der gespeicherte Quotient der Messung dividiert durch die von Hand erneut begrenzte gemessene Teilprognose. (UC-0012)

**REQ-BST-0029 · Quantilabschnitt im Export**

Der Bootstrap-Export muss den Quantilzustand auch bei leerem Ring enthalten.

**Abnahme** Ein neuer leerer Akkumulator ergibt einen vorhandenen und als leer lesbaren Quantilabschnitt. (UC-0012)

**REQ-UNC-0013 · Gemeinsame Seeding-Grenzen**

Das Backfill-Seeding muss dieselben Tagescaps und das auf den letzten Backfill-Tag bezogene Datumsfenster wie der Live-Quantiltrainer anwenden.

**Abnahme** Ein überfüllter historischer Tag bleibt beim Tagescap und eine außerhalb des Fensters liegende Stichprobe fehlt im Ausgabezustand. (UC-0012)

</details>

Der Quantilspeicher wird über **denselben** `quantiles.train_quantiles` befüllt
wie live: pro Stunde `relerr = gemessen / korrigiert` mit
`korrigiert = Gruppen-Clamp(θ_vor_Tag · Slow-only_vor_Tag)` in die Bins der Taxonomie aus §8,
also genau gegen die Prognose, die vor Kenntnis dieses Tages ausgegeben worden
wäre. Das Training ist datumsgefenstert auf
`QUANTILE_RING_DAYS` relativ zum **letzten Backfill-Tag**, mit denselben Ring-
und Per-Tag-Caps wie live (§11.1). Ohne dieses Seeding blieben am Tag 0 nur die
overcast-Bins trainiert und alle anderen Bänder wochenlang auf P50 kollabiert.

## §13 Degradationsleiter (nie still)

<a id="req-sys-0010"></a>
**REQ-SYS-0010** · Mit zunehmendem Wetteralter wechselt die Ausgabe von frisch über Cache und reine Physik zu nicht verfügbar und weist den Zustand sichtbar aus.

[REQ-DIA-0010](requirements/DIA.md#req-dia-0010) [REQ-REL-0004](requirements/REL.md#req-rel-0004) [REQ-REL-0005](requirements/REL.md#req-rel-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0010 · Fehlerstatus und Provenienz**

Nach einem fehlgeschlagenen Update muss die Diagnose alte Kurven ausblenden und den tatsächlich gültigen Quellenstatus ausweisen.

**Abnahme** Ein fehlgeschlagener Refresh hinterlässt keine aktuelle AC- oder DC-Kurve, während ein abgebrochener neuer Lauf die veröffentlichte Herkunft nicht überschreibt. (UC-0014)

**REQ-REL-0004 · Sichtbare Degradation**

Die Ausgabe muss abhängig vom Wetteralter zwischen frischem Stand, Cache, Physik und nicht verfügbar unterscheiden.

**Abnahme** Ein simuliertes fortschreitendes Cachealter erzeugt in Reihenfolge alle Altersstufen und nach Überschreiten der letzten Grenze keine verfügbare Kurve. (UC-0014)

**REQ-REL-0005 · Physik ohne gelernte Korrektur**

Die reine Physikstufe muss die Lernkorrekturen trotz vorhandener gelernter Parameter deaktivieren.

**Abnahme** Gelernte servierreife Bias-Zellen ändern die ausgegebene Kurve in der Physikstufe nicht. (UC-0014)

</details>

```
frische Prognose
  → Last-Good-Cache (Store, bis `MAX_PAYLOAD_AGE_HOURS` = 24 h alt)
  → Reine-Physik-Kurve aus dem letzten gültigen Wetterbild
    (bis `MAX_PHYSICS_FALLBACK_AGE_HOURS` = 72 h alt)
  → unavailable
```

Die beiden Altersgrenzen sind **Konstanten** in `const.py` (die Staffelung
rechnet `coordinator._status_for_age`), keine betreiberkonfigurierbaren
Schalter. Konsumenten entscheiden selbst über ihre Fallbacks; die Integration
erfindet keine Werte.

**Jede Stufe ist sichtbar:** das `status`-Feld der Coordinator-Daten, der
`source_status`-Sensor, der `binary_sensor` „degraded" und — wo angebracht — ein
Repair-Issue. `get_forecast` liefert bei fehlgeschlagenem Coordinator-Update leere Kurven,
der Energy-Hook liefert `None`. Diagnostics meldet das aktuelle Alter und den
aktuellen Fehler ohne den alten Forecast als verfügbar auszuweisen.

Für eine verfügbare Kurve beziehen sich `source_status`, `degraded`,
`weather_age_seconds` und `last_error` im Diagnosedownload auf die
veröffentlichte Ausgabe. Das Alter läuft seit dem damals verwendeten Abruf
weiter. `last_fetch_age_min` zeigt getrennt das Alter des letzten guten
Wetterabrufs. Es kann bereits null sein, während die vorherige Kurve noch
angezeigt wird, etwa nach einem abgebrochenen Rechenlauf.

Die Prognose-Entitäten gehen ehrlich auf `unavailable`, statt
stille Altwerte zu halten; Diagnose-Entitäten bleiben **immer** verfügbar, damit
„wir sind degradiert" auch dann lesbar ist, wenn die Prognose selbst fehlt.

Im Status `physics_fallback` verwendet die Prognose ausschließlich Anlagenphysik und konfigurierten Wechselrichterwirkungsgrad. Die Anzeige kennzeichnet zurückgehaltene Korrekturen als `frozen` und meldet die tatsächlich angewandten neutralen Faktoren. Gelernte Korrekturen und Ensemblebänder entfallen. Nach einem fehlgeschlagenen Update melden die DC-Diagnoseentitäten den numerischen Zustand `unknown`.

**Alterung wird nie zurückgesetzt.** Behält der Coordinator einen reicheren
gespeicherten Payload gegenüber einem ärmeren neuen, bleibt der Altersanker
stehen und nur der Scheduler wird zurückgesetzt — sonst servierte eine anhaltende
Teil-Degradation beliebig altes Wetter für immer als „frisch".

Das **Ensemble-Wetter** (§11.3) ist ausdrücklich **keine Stufe dieser Leiter**:
sein Fehlen weitet lediglich die Bänder nicht und ist nie ein Degradationsgrund.

## §14 Konsumenten-Schnittstellen: Entitäten, Attribute, Diagnostics

<a id="req-api-0017"></a>
**REQ-API-0017** · HA liefert getrennte AC- und DC-Prognosen, Messwerte, Zeitreihen und Diagnosen mit erkennbarem Ausgabestatus.

[REQ-API-0003](requirements/API.md#req-api-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0003 · Öffentliche Prognosebasis**

Die Integration muss ihre veröffentlichte Leistungs- und Energieprognose als AC-Ausgabe und davon getrennte DC-Diagnosewerte bereitstellen.

**Abnahme** Die AC-Stundenwerte im Energy-Hook stimmen mit der AC-Kurve überein und separate DC-Sensoren lesen den DC-Schlüssel. (UC-0007)

</details>

### §14.1 Prognose-Sensoren (AC) und die Heute-Headline

<a id="req-fct-0007"></a>
**REQ-FCT-0007** · Die AC-Tagesprognose erfordert vollständige Ortstage und entfernt für heute den Intraday-Faktor, die optionale Projektion ergänzt die Messung zeitanteilig.

[REQ-FCT-0004](requirements/FCT.md#req-fct-0004) [REQ-FCT-0005](requirements/FCT.md#req-fct-0005) [REQ-FCT-0006](requirements/FCT.md#req-fct-0006)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-FCT-0004 · Vollständige AC-Kalendertage**

Die AC-Tagesenergie muss alle Viertelstunden zwischen den beiden Ortsmitternachten umfassen und bei einer Lücke unbekannt bleiben.

**Abnahme** An einem Zeitumstellungstag entsprechen die Viertelstunden dem tatsächlichen Ortstag und eine entfernte Viertelstunde macht die Tagessumme unbekannt. (UC-0006)

**REQ-FCT-0005 · Skalarfreie Heute-Headline**

Die Heute-Headline muss die Korrekturen von Shademap und Day-ahead-Bias mit separaten Gruppendeckeln ohne Intraday-Skalar aggregieren.

**Abnahme** Eine Änderung des Intraday-Faktors allein ändert bei gleicher Geometrie die Momentanleistung und lässt die Heute-Headline auf beiden Basen unverändert. (UC-0006)

**REQ-FCT-0006 · Zeitanteilige Tagesprojektion**

Bei anhaltender Erzeugung im Dunkeln gemäß §15.2 muss die Projektion mit dem Status `unexpected_dark_ac` aussetzen. Die optionale Tagesprojektion muss sonst vollständige vorzeichenrichtige AC-Messung, überbrückte Recorder-Lücke und den geschätzten Rest des lokalen Tags lückenfrei verbinden.

**Abnahme** Eine Berechnung mit bekannten Fünfminutenwerten und Ausgabe in einer Viertelstunde weist bekannte Teilwerte ohne Doppelzählung aus und ein Messrückstand über 15 Minuten macht sie unbekannt. (UC-0006)

</details>

`energy_production_today` / `_tomorrow` / `_d2` (kWh) und `power_production_now`
(W) melden die **AC**-Kurve (betreiberseitiger Standard hinter den
Wechselrichtern). Dazu Diagnose-Sensoren für Baseline-MAE, Degradationsstatus
und Lernstatus.

Eine Leistung ist bei unbekanntem aktuellem Wetterslot unbekannt. Eine öffentliche Stundenenergie setzt bekannte Viertelstunden zu :00, :15, :30 und :45 UTC voraus. Eine vollständig bekannte Nachtstunde liefert 0 Wh. Ausgerichtete Servicereihen enthalten `null` an einzelnen Lücken. Zeitreihen mit Zeitstempeln als Schlüssel lassen unbekannte Werte aus. Ein Tagesgesamtwert erfordert alle Viertelstunden zwischen zwei lokalen Mitternachten, auch an Tagen der Zeitumstellung.

Die Heute-Headline summiert die Viertelstundenenergien mit Shademap und Day-ahead-Bias. Die Engine berechnet zu diesem Zweck die Leistung ohne transienten Intraday-Skalar und begrenzt jede Wechselrichtergruppe auf ihren eigenen Deckel. Die Summierung erfolgt getrennt auf DC- und AC-Basis. So bleibt die ungenutzte Kapazität eines zweiten Wechselrichters der eigenen Gruppe vorbehalten. Die servierte Momentanleistung und die `wh_period`-Kurven enthalten weiterhin die Intraday-Korrektur. Die Tages-P10-Anpassung aus §11.2 verwendet die zugehörige skalarfreie AC-Punktprognose.

`power_production_now` trägt das je Gruppe konfigurierte η_inv sowie — sobald
kalibriert — das gelernte η als Attribut.

**Dynamischer Tagesertrag.** Bei konfiguriertem AC-Zähler zeigt
`day_projection_ac` den zum lokalen Tagesende erwarteten Nettoertrag in kWh
(mindestens null). Die Tagesübersicht verwendet die von HA zum Zustand
gelieferte Einheit (z. B. Wh nach Einheitenwechsel, sonst nativ kWh).
Die Teilwerte bleiben in Wh. Die bisherige Tagesprognose bleibt eigenständig.
`measured_wh` summiert vorzeichenrichtig vollständige Fünfminutenwerte ab
Ortsmitternacht bis `measured_until`. Bis zum Ausgabezeitpunkt `as_of`
überbrückt `estimated_gap_wh` die Verzögerung des Recorders. `remaining_wh`
ist der erwartete Ertrag ab Ausgabe bis zur nächsten Ortsmitternacht.
Beide Schätzungen verwenden zeitanteilig die ausgelieferte AC-Kurve
einschließlich der kurzfristigen Korrektur. Keine doppelte Belegung an den
Grenzen, auch an 23- oder 25-Stunden-Tagen. Ohne frische, vollständige
Tagesprognose, bei internen Messlücken, einem Quellenwechsel während des
Abrufs oder mehr als 15 Minuten Rückstand bleibt der Wert unbekannt.
Die Projektion wird weder zum Lernen noch zur Bewertung herangezogen.

Bei anhaltender scheinbarer Erzeugung im Dunkeln (§15.2) bleibt die Projektion unbekannt. Das Attribut `status` und die Diagnose `day_projection_status` melden `unexpected_dark_ac`. Die Live-Leistung bleibt sichtbar.

### §14.2 DC-Diagnosesensoren

<a id="req-dia-0026"></a>
**REQ-DIA-0026** · Separate Diagnosewerte zeigen die DC-Punktleistung und die DC-Tagesenergie, die AC-Umrechnung weist ihre η-Quelle aus.

[REQ-DIA-0011](requirements/DIA.md#req-dia-0011) [REQ-DIA-0012](requirements/DIA.md#req-dia-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0011 · DC-Diagnosewerte**

Die DC-Diagnosesensoren müssen die DC-Punktleistung und die DC-Tagesenergie separat veröffentlichen.

**Abnahme** Bei unterschiedlichen AC- und DC-Werten entsprechen Leistung und Energie der DC-Diagnose den DC-Schlüsseln. (UC-0014)

**REQ-DIA-0012 · Wirkungsgradherkunft**

Die Momentanleistung muss den angewandten η-Wert samt Herkunft config oder learned ausweisen.

**Abnahme** Ohne AC-Zähler ist die Quelle config und allein vorhandene gelernte, aber nicht angewandte Werte ändern diese Quelle nicht. (UC-0014)

</details>

`power_production_now_dc` und `energy_production_today_dc` / `_tomorrow_dc` /
`_d2_dc` machen das modellinterne **DC** sichtbar; DC bleibt Lern- und
Scoreboard-Grundwahrheit (§6.5). Die η-Attribute lauten `inverter_efficiency`,
`inverter_efficiency_learned` und `inverter_efficiency_source`
(`config | learned`) — ohne AC-Zähler ist η ein wortwörtliches Config-Echo und
sagt das.

### §14.3 Ist-Messung

<a id="req-msr-0015"></a>
**REQ-MSR-0015** · Ereignisgesteuerte Sensoren normieren gültige W- und kW-Leistungsquellen, summieren DC und berücksichtigen das konfigurierte AC-Vorzeichen.

[REQ-MSR-0010](requirements/MSR.md#req-msr-0010) [REQ-MSR-0011](requirements/MSR.md#req-msr-0011) [REQ-MSR-0012](requirements/MSR.md#req-msr-0012) [REQ-MSR-0013](requirements/MSR.md#req-msr-0013) [REQ-MSR-0017](requirements/MSR.md#req-msr-0017) [REQ-MSR-0018](requirements/MSR.md#req-msr-0018) [REQ-MSR-0019](requirements/MSR.md#req-msr-0019) [REQ-MSR-0021](requirements/MSR.md#req-msr-0021) [REQ-SEC-0013](requirements/SEC.md#req-sec-0013)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-MSR-0010 · Ereignisgesteuerte DC-Summe**

Die DC-Messsumme muss konfigurierte gültige Leistungsquellen bei deren Zustandsänderung unabhängig vom Forecast-Zyklus aktualisieren.

**Abnahme** Eine Änderung einer gemeldeten Modulquelle aktualisiert die Summe auch bei fehlgeschlagenem Coordinator und ein unmöglicher Wert wird als verworfen gezählt. (UC-0008)

**REQ-MSR-0011 · Leistungseinheiten und Transportfrische**

Die Live-Messauswertung muss W und kW normieren und die Transportfrische bevorzugt aus last_reported bestimmen.

**Abnahme** Gleiche physikalische Werte in W und kW ergeben dieselbe Leistung, kWh wird verworfen und ein frisch gemeldeter konstanter Wert gilt als transportfrisch. (UC-0008)

**REQ-MSR-0012 · Vorzeichenkorrigierte AC-Messung**

Die AC-Ist-Leistung muss aus genau dem konfigurierten Anlagenzähler mit dessen optionaler Vorzeichenkorrektur stammen.

**Abnahme** Bei gemeldetem Minuswert und gesetzter Inversion ergibt sich die entsprechende positive AC-Leistung ohne DC-Quellanteile. (UC-0008)

**REQ-MSR-0013 · Eindeutige Recorder-Stunden**

Die Recorder-Auswertung muss für Leistungsstunden arithmetische Mittel in kompatiblen Einheiten und eindeutige UTC-Stunden je Kanal verlangen.

**Abnahme** Doppelte Recorder-Zeilen sperren die betroffene UTC-Stunde und eine Energiestatistik liefert keinen Leistungswert. (UC-0008)

**REQ-MSR-0017 · Ereignisunabhängige AC-Anzeige**

Der AC-Messsensor muss nur bei konfiguriertem AC-Zähler eingerichtet werden und seine Verfügbarkeit aus dem Zählerzustand unabhängig vom Prognoseerfolg bestimmen.

**Abnahme** Ohne Quelle fehlt die Entität, bei gesunder Quelle sind 42 W trotz Prognosefehler verfügbar und bei ausgefallener Quelle ist der Wert unbekannt. (UC-0008)

**REQ-MSR-0018 · DC-Summe für gemessene Ebenen**

Die Einrichtung darf die DC-Summenentität nur bei mindestens einer aktiven Modul-Messbindung anlegen.

**Abnahme** Eine Anlage ohne Quellen erhält keine Summe, bei teilweise gemessener Anlage verwendet die Summe nur die konfigurierten Quellen. (UC-0008)

**REQ-MSR-0019 · Stabile DC-Messentität**

Die DC-Summenentität muss ihre Entry-bezogene Kennung und die Home-Assistant-Metadaten für Leistung in Watt liefern.

**Abnahme** Ein Entry abc123 führt zur Kennung abc123_measured_dc_power_total und einem Leistungssensor in W mit Zustandstyp measurement. (UC-0008)

**REQ-MSR-0021 · Start und Ausfall der DC-Summe**

Die Diagnose muss die Wartezeit bis zur ersten gültigen Leistung von späteren vollständigen Meldepausen trennen.

**Abnahme** Eine gemeldete Null beendet die Startphase. Eine spätere Unterbrechung wird gezählt und kein veralteter Leistungswert ausgegeben. (UC-0008)

**REQ-SEC-0013 · Private Einzelmessquellen der DC-Summe**

Die Attribute der DC-Summe dürfen nur öffentliche Kanalzahlen und keine Identitäten oder modulbezogenen Grenzwerte enthalten.

**Abnahme** Selbst beim Ausschluss eines unplausiblen Messwerts sind nur Gesamt-, Melde- und Verwurfzahl sichtbar. (UC-0008)

</details>

Live-Leistung in W und kW wird auf Watt normiert; Energieeinheiten wie kWh
sind keine Leistungsquellen. Recorder-Anfragen verlangen die Power-Einheit W.
AC-Vorzeichenkorrektur ist davon getrennt. Transportfrische richtet sich nach
`last_reported` (Fallback `last_updated`); ein frisch gemeldeter konstanter
Wert ist kein Transportausfall. Die stündliche Frozen-Labelprüfung bleibt
eine gesonderte Entscheidung (§9.8).

- `measured_dc_power_total` (W, `MEASUREMENT` ⇒ Langzeitstatistik) ist die
  **ereignisgesteuerte Summe** der `actual_entity`-Sensoren aller Ebenen: sie
  abonniert die Quellsensoren direkt und rechnet bei jeder Änderung neu,
  **unabhängig vom Prognosezyklus**. Sie bleibt verfügbar, solange mindestens
  eine Quelle meldet (Grundwahrheit muss auch bei degradierter Prognose
  weiterlaufen), und wird **nur erzeugt, wenn** mindestens eine Ebene eine
  `actual_entity` konfiguriert hat. Nicht-endliche, negative oder oberhalb der
  momentanen Kanalgrenze aus §9.8 liegende Quellen werden nicht summiert;
  `channels_rejected` zählt die aktuell verworfenen Kanäle.
- `measured_ac_power` (W, `MEASUREMENT`) ist die Live-Lesung des **einzelnen**
  Gesamt-AC-Zählers (`ac_actual_entity`, mit optionalem Vorzeichen-Invert) — das
  AC-Pendant zur DC-Summe und der zeittreue Partner der AC-Prognose; **nur
  erzeugt, wenn** ein AC-Zähler konfiguriert ist, sodass das Dashboard einen
  gleichwertigen **AC-gegen-AC**-Vergleich zeigen kann.

Die globalen Zustandsattribute des Summensensors melden Kanalzahlen. Die Karte erhält die lesbaren Einzelquellen mit ihren Namen und zugehörigen Plausibilitätsgrenzen (`1,25 × Wp`) über den benutzerspezifischen Lesezugriff in §18.4.

Die Diagnose `dc_reporting` unterscheidet seit Einrichtung der Summenentität `waiting_for_sources`, `reporting` und `no_sources`. Sie nennt die erste Wartezeit in Sekunden (`initial_wait_s`), die Zahl späterer vollständiger Unterbrechungen (`gaps`) und die zuletzt abgeschlossene Dauer (`last_gap_s`). Auch Nachtabschaltungen können Meldepausen sein.

### §14.4 Volle Kurve

<a id="req-api-0018"></a>
**REQ-API-0018** · Kurven und Metadaten gehören zur veröffentlichten Generation, AC und DC sind getrennt und Revisionen werden pro Zieltag gezählt.

[REQ-API-0004](requirements/API.md#req-api-0004) [REQ-API-0022](requirements/API.md#req-api-0022) [REQ-API-0024](requirements/API.md#req-api-0024) [REQ-API-0028](requirements/API.md#req-api-0028) [REQ-API-0029](requirements/API.md#req-api-0029) [REQ-DIA-0013](requirements/DIA.md#req-dia-0013) [REQ-DIA-0035](requirements/DIA.md#req-dia-0035) [REQ-STO-0004](requirements/STO.md#req-sto-0004) [REQ-UNC-0031](requirements/UNC.md#req-unc-0031)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0004 · Veröffentlichte Zeitreihen**

Die öffentliche Prognoseantwort muss Kurven und Metadaten derselben veröffentlichten Generation mit ausdrücklich getrennter AC- und DC-Basis liefern.

**Abnahme** Im Export mit abweichenden DC- und AC-Kurven sind RAW, Wettermaske und Ausgabedaten dieser einen Generation zugeordnet. (UC-0007)

**REQ-API-0022 · Leere Prognoseantwort**

Die Prognoseantwort muss einen aufgelösten Eintrag ohne verfügbare Daten mit leeren Reihen und unbekanntem Ausgabezeitpunkt darstellen.

**Abnahme** Ein vorhandener Coordinator ohne Prognose liefert leere Modul-, Slot- und Stundenreihen und issued_at None. (UC-0007)

**REQ-API-0024 · Optionale Herkunft der Erfassung**

Die explizite Erfassungsantwort muss die zum ausgegebenen Ergebnis gehörenden Messbindungshashes, Modellidentität und bestätigten Nacht-Nullslots enthalten.

**Abnahme** Die Standardantwort enthält keine Erfassungsmetadaten. Auf Wunsch bleiben Messbindung und Modellstatus an das ausgegebene Ergebnis gebunden, und eine Wetterlücke ist kein Nacht-Nullslot. (UC-0007)

**REQ-API-0028 · Gekoppelte Bandfelder der Prognoseantwort**

Die Prognoseantwort darf Bandkurven und deren Herkunft nur zusammen mit einer vorhandenen Bandausgabe publizieren.

**Abnahme** Bei vorhandenem Band stehen ausgewählte Viertelstundenenergie und Herkunft im Export. Ohne Band fehlen beide Angaben. (UC-0007)

**REQ-API-0029 · Berechnungszeit der Sensor-Kurve**

Energie-Prognosesensoren müssen für verfügbare Tageskurven den Zeitstempel ihrer Berechnung ausgeben und ihn vom Recorder ausschließen.

**Abnahme** Bei getrennten Berechnungs- und Ausgabezeiten trägt der Sensor die Berechnungszeit. Bei einer Altlast ohne Zeitstempel, ohne Tageskurve oder nach fehlgeschlagenem Update fehlt das Attribut. (UC-0007)

**REQ-DIA-0013 · Tagesbezogene Revisionen**

Der Kurven-Audit muss Änderungen oberhalb der Prüfschwelle je lokalem Zieltag zählen.

**Abnahme** Beim Tageswechsel folgt der bisherige Heute-Zähler seinem Kalendertag in den Gestern-Bestand, wobei nur eine ausreichend große Änderung hochzählt. (UC-0007)

**REQ-DIA-0035 · Bandzeitreihen außerhalb des Recorders**

Die veröffentlichten umfangreichen Bandkurvenattribute müssen von der Recorder-Aufzeichnung ausgeschlossen sein.

**Abnahme** Die Attribut-Ausschlussliste des Energiesensors enthält DC- und AC-Bandzeitreihen. (UC-0007)

**REQ-STO-0004 · Kurvenattribute im Recorder**

Die Integration muss große Zeitreihenattribute der Energiesensoren von der regulären Recorder-Aufzeichnung ausnehmen.

**Abnahme** Die Liste unrecorded_attributes enthält die Kurvenfelder einschließlich wh_period und das betreffende Sensorobjekt bleibt über seinen Zustand lesbar. (UC-0007)

**REQ-UNC-0031 · Bandenergie je Viertelstunde**

Die öffentliche Bandzeitreihe muss Engine-Leistungswerte in Viertelstundenenergie umrechnen.

**Abnahme** Die über dieselbe Viertelstunde ausgegebenen 100, 200 und 300 W ergeben 25, 50 und 75 Wh. (UC-0011)

</details>

Bei verfügbarer Tageskurve tragen die Energie-Prognosesensoren die UTC-Berechnungszeit `computed_at` als optionales Live-Attribut. Der Recorder schließt es wie die Kurven aus.

In der Antwort von `get_forecast` bezeichnet `issued_at` aus Gründen der
Abwärtskompatibilität weiterhin den Berechnungszeitpunkt. `published_at` ist
der zugehörige Ausgabezeitpunkt. `raw_hourly_wh` enthält die unveränderte
DC-Referenz je UTC-Stunde. `invalid_weather_slots` kennzeichnet 15-Minuten-Slots
mit unvollständigen Wetterdaten. Mit `include_capture_metadata: true` liefert der
Dienst zusätzlich SHA-256-Kennungen für die aktuelle und die beim Rechnen verwendete
Zuordnung der DC-Messkanäle zum Konfigurationseintrag. Damit kann eine Auswertung
falsch gepaarte Messungen erkennen. Bei vollständigem Herkunftsnachweis
enthält `forecast_series` den Softwarestand `integration_version`, Modellvertrag
`model_contract`, Konfigurationshash `config_sha256` und Ausgabestatus `status`
der veröffentlichten Rechengeneration. Dieser Vergleichshash
(`series_config_sha256` im Archiv) erfasst ungerundete Standortdaten,
Zeitzone, aktive Lernregeln und Schalter einschließlich Bändern und Ensemble.
Laufende Lernwerte, Intraday-Faktor und Wetter sind keine Seriengrenzen.
Der gerundete Fingerprint für die Wiederanlernentscheidung bleibt separat.
Das Aufnahmeprogramm trennt bei
Änderungen die Reihen einschließlich ihrer geplanten Fehlstellen. Eine spätere
Konfigurationsänderung darf alte Ausgaben nicht neu kennzeichnen.
`night_zero_slots` weist physikalisch bestätigte
Nacht-Nullen aus. `band_evidence_by_slot` bezeichnet, soweit vorhanden, die Herkunft
des zugehörigen Bandes je Viertelstunde.

15-min-`watts`- und `wh_period`-Attribute auf den Energie-Sensoren (per
`exclude_attributes` bzw. `_unrecorded_attributes` vom Recorder ausgeschlossen,
weil sie bulkig und je Zyklus neu sind), dazu die P10/P90-Bandkurven als
zusätzliche Attribute, und die Aktion `get_forecast` (15-min und stündlich,
P10/P50/P90 sobald vorhanden) nach dem Muster von `weather.get_forecasts`.

**DC- und AC-Basis der Kurven-Attribute (Achtung beim Vergleich):** der
**State** der Energie-Sensoren ist **AC** (§14.1). Die 15-min-`watts`-/
`wh_period`-Attribute und die 15-min-Bandattribute `wh_period_p10` /
`wh_period_p90` bleiben die **DC**-Modellkurve (Lern- und Scoreboard-Wahrheit,
§6.5). Die servierte **AC**-Kurve liegt als `wh_period_ac` /
`wh_period_ac_p10` / `wh_period_ac_p90` vor: gleiche 15-min-Bucket-Struktur
und dieselben ISO-Keys wie die DC-Geschwister, Werte aus der servierten
AC-Kurve (je-Gruppe-η plus AC-Clamp am Gruppenlimit). Bis die η-Kalibrierung
vertraut ist (§10), steht das konfigurierte η — die AC-Attribute werden
trotzdem immer ausgeliefert, sobald Kurvendaten existieren; die Band-Paare
bleiben leer, solange keine Bänder ausgegeben wurden. **Summen-Invariante:**
für `_tomorrow` und `_d2` gilt Σ(`wh_period_ac` des Tages) == State
(±1 Wh Rundung); `_today` weicht bei aktivem Intraday-Skalar bewusst ab — die
Kurve behält den Nowcast-Skalar, die Headline rechnet ihn heraus (§14.1).
Wer ein DC-Kurven-Attribut gegen den Sensor-State plausibilisiert, misst die
~8 %-DC/AC-Differenz als Fehler (§6.5) — der Vergleich gehört gegen
`wh_period_ac`.

**Publikations-Audit (`curve_audit`):** weil die bulkigen Kurven-Dicts
recorder-frei sind, hält ein kompakter, aufgezeichneter Diagnose-Sensor die
Prüfgrößen vor. State: Anzahl signifikanter Revisionen (>
`HEADLINE_REVISION_THRESHOLD_KWH` = 0,5 kWh) der drei publizierten
AC-Tageswerte am laufenden lokalen Tag, Summe über die Tages-Offsets.
Attribute: je lokalem Tag d0/d1/d2 die Kurvensummen beider Basen (`dc_wh` =
Σ `wh_period`, `ac_wh` = Σ `wh_period_ac`) samt publiziertem `state_kwh`, das
angewandte Standort-η mit Quelle (`learned` oder `config`, bei unterschiedlichen Gruppenwerten `null` mit `mixed_config`), die
Revisionszähler von heute und gestern je Offset sowie die letzte Revision mit
Provenienz (`at`, `date`, `day_offset`, `old_kwh`, `new_kwh`,
`payload_refreshed` — letzteres genau dann wahr, wenn der Zählzyklus zugleich
das Wetter-Payload ersetzt hat: echte Modell-Revision statt Lerner-Rauschen).
Gezählt wird pro **Ziel-Kalenderdatum** — der Mitternachts-Rollover eines
Tageswerts ist keine Revision. Nach einem Wechsel der HA-Zeitzone dient
die erste erfolgreiche Ausgabe als neue Vergleichsbasis, da sich die
UTC-Grenzen des Zieltags verschieben können. Bereits erfasste Ereignisse
und der reguläre Tageswechsel bleiben erhalten.
Der Zählerstand wird persistiert (additive
Store-Sektion, kein Schema-Bump, §16; die Vergleichs-Baseline bleibt bewusst
flüchtig, damit ein Neustart keine Revision fabriziert) und steht im
Diagnostics-Dump unter `store.curve_audit`.

### §14.5 Energy-Dashboard-Hook

<a id="req-api-0019"></a>
**REQ-API-0019** · Das Energy-Dashboard erhält ausschließlich aktuelle vollständige AC-Stunden in Wh oder bei fehlender Prognose keine Kurve.

[REQ-API-0005](requirements/API.md#req-api-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0005 · Energy-Dashboard-Stunden**

Der Energy-Hook muss ausschließlich servierte vollständige AC-Stunden in Wh liefern.

**Abnahme** Eine Nachtstunde mit vier gültigen Nullvierteln liefert 0 Wh, eine angebrochene Stunde fehlt und ohne aktuelle Prognose antwortet der Hook mit None. (UC-0007)

</details>

`async_get_solar_forecast(hass, config_entry_id)` liefert
`{"wh_hours": {iso_hour: wh, …}}` aus der servierten **AC**-Stundenkurve. Ohne
Prognose liefert der Hook `None` statt einer alten Kurve — das Dashboard zeigt
dann keinen Overlay statt eines stillen Altwerts (§13).

### §14.6 Diagnose-Dump (Config-Entry-Diagnostics)

<a id="req-dia-0027"></a>
**REQ-DIA-0027** · Der redigierte Diagnosedownload dokumentiert Lernstand, Bandbereitschaft und den nur beobachtenden Panelindikator aus dem passenden Rechenstand.

[REQ-DIA-0014](requirements/DIA.md#req-dia-0014) [REQ-DIA-0015](requirements/DIA.md#req-dia-0015) [REQ-DIA-0016](requirements/DIA.md#req-dia-0016) [REQ-DIA-0024](requirements/DIA.md#req-dia-0024) [REQ-DIA-0031](requirements/DIA.md#req-dia-0031) [REQ-DIA-0032](requirements/DIA.md#req-dia-0032) [REQ-DIA-0034](requirements/DIA.md#req-dia-0034) [REQ-DIA-0042](requirements/DIA.md#req-dia-0042) [REQ-EVA-0060](requirements/EVA.md#req-eva-0060) [REQ-SEC-0003](requirements/SEC.md#req-sec-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0014 · Quantilbereitschaft aus dem Servierstand**

Die Quantildiagnose muss trainierte und positive Slots je Prognosetag mit demselben Gate wie die Bandausgabe zählen.

**Abnahme** Nacht-Nullslots zählen nicht zum Nenner und ein zugelassener konstanter Ring zählt als trainiert auch bei kollabiertem Band. (UC-0014)

**REQ-DIA-0015 · Echte Speicher- und Lernzähler**

Der Diagnosedump muss die tatsächlichen Store-Füllstände und Lernzellzahlen getrennt ausweisen.

**Abnahme** Nach einem vorgegebenen Eintrag in ausgewählte Ringe und Lerner entspricht jede gemeldete Anzahl dem jeweiligen Bestand. (UC-0014)

**REQ-DIA-0016 · Beobachtender Panelindikator**

Der Panelindikator muss gemeinsame Leistungsmuster gegen die zur Messzeit gültige Prognosegeneration beobachten, ohne die Prognose zu verändern.

**Abnahme** Ein kohärentes Rampenmuster mit ausreichender Vielfalt erscheint in der Diagnose, lässt aber Prognose und Lerner unverändert und der Verlust einer Quelle startet die Vergleichsreihe neu. (UC-0014)

**REQ-DIA-0024 · Messbasis der Diagnose**

Die Prognosezusammenfassung im Diagnosedownload muss den Tagesertrag für Wechselstrom und Gleichstrom getrennt ausweisen.

**Abnahme** Eine Ausgabe mit unterschiedlichen Tagesenergien enthält pro Tag eigene DC- und AC-Werte in kWh. (UC-0014)

**REQ-DIA-0031 · Robuste Orientierungskohorten**

Der Panelindikator muss nahezu gleiche Panelnormalen derselben Orientierungskohorte zuordnen.

**Abnahme** Eine bekannte Menge Modulausrichtungen bildet dieselben drei Kohorten unabhängig von der Eingabereihenfolge und ungültige Geometrie zählt nicht. (UC-0014)

**REQ-DIA-0032 · Lebenszyklus des Panelindikators**

Der Panelindikator darf seine Messquellen nur einmal abonnieren und muss sein Abonnement beim Stopp lösen.

**Abnahme** Zwei Startaufrufe und ein Stopp ergeben genau eine Registrierung und eine Abmeldung. (UC-0014)

**REQ-DIA-0034 · Verfügbarkeit einzelner Diagnoseblöcke**

Der Diagnosedownload muss fehlende oder fehlerhafte Auskunftsgeber blockweise als nicht verfügbar melden.

**Abnahme** Ohne Coordinator weist die Antwort coordinator_missing aus, bei einzelnen Getterfehlern bleiben andere Blöcke abrufbar. (UC-0014)

**REQ-DIA-0042 · Ausgabe und Diagnose des Vorlaufvergleichs**

Die Diagnose muss die letzte zusammengehörige Serie der letzten 14 abgeschlossenen Ortstage zusammenfassen. Die nur lesende Adminaktion `review_forecast_leads` muss den separaten Export eines abgeschlossenen Tages erlauben.

**Abnahme** Fehlende Tage sind sichtbar. Tage aus einer anderen Zeitzone bestimmen nicht die Diagnoseserie. Das Ändern der Antwort verändert das Archiv nicht. Ohne Adminrechte bleibt der Handler gesperrt. Die Diagnose enthält weder Einzelbeobachtungen noch Messquellenschlüssel. (UC-0014)

**REQ-EVA-0060 · Aktualität und Ausschlüsse des DC-Betriebsfensters**

Der Tages-MAE-Sensor und die Diagnose müssen die Fensterfehler je Datum sowie gleich gewichtete Mittelwerte, Stundenabdeckung, Datenalter und Ausschlüsse über höchstens 14 abgeschlossene Ortskalendertage ausweisen.

**Abnahme** Zwei zugelassene Fenster mit −10 und +100 Wh ergeben 55 Wh MAE und +45 Wh Bias. Fehlt der Quellennachweis zu einer älteren Ausgabe, erscheint auch ohne gespeicherten Bericht `unverified_binding`. Teilvergleiche und zurückgezogene oder abgelaufene Tage zählen weder zum Mittel noch zum Bezugsdatum. Ohne zugelassene Fenster bleiben Fehler und Alter unbekannt. (UC-0013)

**REQ-SEC-0003 · Redigierter Download**

Der Diagnose-Export muss Standortkoordinaten auf oberster Ebene und in verschachtelten Daten redigieren.

**Abnahme** Ein Download mit Koordinaten auf beiden Ebenen enthält weder die Rohkoordinate noch eine verschachtelte Kopie. (UC-0014)

</details>

`quantile_readiness` nennt bekannte datierte Evidenztage sowie je Prognosetag
die Zahl positiver Slots, trainierter Slots, deren Anteil und `cold`/`partial`/
`trained`. Nacht-/Nullslots erhöhen den Nenner nicht. Die Bereitschaft folgt dem
Serving-Gate; ein trainierter konstanter Residualring kann deshalb auch bei
kollabiertem Band als trainiert zählen. `weather_status` bleibt separat. Datierte
Tage werden nicht als statistisch unabhängige Wetterepisoden bezeichnet. Der
Quellenstatus-Sensor zeigt diesen Block auch während des Lernanlaufs.
Die Prognoseaktion und der Diagnosedownload geben denselben Stand aus.
Die Speicherdiagnose nennt `classifier_version` und `classifier_backup_at`.
Das vollständige Backup bleibt im lokalen Store.

Der Block `panel_weather` enthält einen ausschließlich beobachtenden
Panel-/Wetterindikator: Zustand, Grund, Zahl nutzbarer Panels, elektrischer
Gruppen und Ausrichtungen, gemeinsamen Rampenquotienten, Prognoseresiduum,
Forecast-Wetterklasse und Messzeit. Es wird kein beobachteter Wolkenanteil
behauptet. `unknown` gilt unter anderem bei ungültiger Zeit, veralteten oder
zeitlich inkohärenten Kanälen, fehlender Prognose und unzureichender Vielfalt.

`panel_weather.persistent_damping` meldet anhaltende lokale Abschwächung
auch bei vorhergesagtem Sonnenschein. Nur bei der Wetterklasse `fog`
und der prognostizierten Wetterlage `forecast_regime: visibility_fog`
kennzeichnet zusätzlich `fog_likely` einen lokalen Nebelverdacht.
Tiefe Wolken allein reichen dafür nicht aus. Der Quotient
aus Messung und Referenz muss in jeder nutzbaren Wechselrichtergruppe
zehn Minuten durchgehend über 0,05 und unter 0,8 liegen. Eine gemeinsame
Aufhellung, eine Lücke über 90 Sekunden, unzureichende Messqualität oder
eine neue Referenz beginnen die Prüfung neu. Ändert sich die statische
Direktstrahlungsdurchlässigkeit an den drei Zeitpunkten fünf Minuten vor,
bei und fünf Minuten nach der Messung um mindestens 0,1, entfällt das
Modul für diesen Vergleich. Abregelung und tiefe Wolken bleiben mögliche
Ursachen. Das Signal allein bewirkt keine weitere Leistungskorrektur.

Der Adapter liest aktuelle konfigurierte W-/kW-Leistungsquellen im
Minutentakt; `last_reported` beurteilt die Transportfrische auch bei
unverändertem Wert. Höchstens 31 Frames bleiben im RAM. Mindestens drei
unterschiedliche Quellen, zwei elektrische Gruppen und zwei Ausrichtungsklassen
sind nötig. Der Adapter liefert Azimut und Neigung; der Kern bildet deterministische
Klassen nach Flächennormalen. Innerhalb einer Klasse liegen alle Paare weniger
als 30° auseinander. Nahe Winkel an Rundungsgrenzen oder unterschiedliche
Azimute horizontaler Flächen erzeugen keine künstliche Vielfalt. Sättigung, schwache Referenzleistung und ungünstiger Sonnenstand
schließen Kanäle aus. Orientierungen innerhalb einer Gruppe und anschließend
Gruppen tragen gleiches Gewicht. Referenz ist interpoliertes Slow-only × θ
ohne Intraday. θ und Wetterreferenz bleiben an dieselbe Berechnungsgeneration
gebunden; ein laufendes Update tauscht diese Referenz nicht vorzeitig aus. Nach Neustart, geänderter Wetter- oder Leistungsreferenz oder einer Änderung der nutzbaren
Quellen samt Gruppen/Geometrie beginnt der Fünf-Minuten-Rampenvergleich neu.
Ein Kanalverlust wird dadurch nicht als gemeinsame Leistungsrampe interpretiert. Gemeinsame Änderungen bleiben als
Wolken-/Abregelungsmehrdeutigkeit gekennzeichnet. Weder RAW noch servierte
Kurve, Bias, Shademap oder Quantile werden durch den Indikator verändert.
Unload beendet den Zeitlistener; Rohframes gehen nicht in Recorder oder Store.

- `store`-Block mit **echten Füllständen** aus `coordinator.store_stats()`:
  `issued_days`, `actuals_days`, `hourly_actuals_days`, `snapshot_ring`,
  `snapshot_ring_capacity`, `schema_version`, `learning_health`,
  `curve_audit` (die persistierten Revisionszähler aus §14.4).
- `learners.state`-Block mit **echten Zählungen** aus
  `coordinator.learner_state_summary()`: `bias_cells`, `quantile_bins`,
  `shademap_channels`, `shademap_bins` je Kanal sowie `actual_channels`
  (`configured`, `missing`, `ac_configured`, `ac_missing`).
- `store.learning_health` (`discard_streak`, `last_discard_reason`,
  `last_discard_modules`, `last_discard_day`, `last_accepted_day`,
  `streak_threshold`) beantwortet „warum lernt diese Installation nichts?",
  `learners.state.actual_channels` beantwortet „existieren die Messkanäle
  überhaupt?" — beides ohne Log-Zugriff (§10).
- `forecast`-Block trennt `daily_kwh_dc` und `daily_kwh_ac` (statt eines
  mehrdeutigen `daily_kwh`).
- `quantiles`-Block führt je Bin `n`, `days` und `trained` (= exakt das
  Servier-Gate aus §11.1).
- `scoreboard`- und `ensemble`-Blöcke sind konstruktionsbedingt koordinatenfrei,
  laufen aber dennoch durch den Redactor.
- `scoreboard.dc_operating_window` und das gleichnamige recorderfreie Attribut
  am Tages-MAE-Sensor zeigen den Energiefehler im gemeinsamen DC-Betriebsfenster
  (§15.2). `by_date` unterscheidet gewertete Tage, Teilvergleiche und
  Ausschlüsse. `latest`, `days_behind` und `stale` beziehen sich nur auf
  gewertete Fenster. Die Aktualität des strengen Tageswerts bleibt separat.
  Eine fehlende historische Quellenzuordnung erscheint auch ohne
  gespeicherten Stundenbericht unter `dc_review_exclusions`.
- Der `day_ahead_bias_status`-Sensor führt je Zelle zusätzlich `clamped: true`,
  wenn θ am Bandrand (`DAY_AHEAD_BIAS_MIN`/`MAX`) klebt.

`forecast_leads` enthält Aktivierung und Speichergrenze. Bei eingeschaltetem
Scoreboard folgen je Ortstag der letzten 14 abgeschlossenen Tage der Status
und für die jüngste in der aktuellen Anlagenzeitzone belegte Serie die Fehler nach
§15.2. `missing_capture` und `different_series` zählen nicht als gemessene Tage.
Der Diagnosedownload enthält keine Einzelausgaben oder Bindungsschlüssel des
Vorlaufarchivs. Einzelne Tage sind über die Adminaktion in §19 abrufbar.

### §14.7 Statusehrlichkeit

<a id="req-dia-0028"></a>
**REQ-DIA-0028** · Lernstatus, angewandte Faktoren und Bandquelle unterscheiden wirksame, kalte, gesperrte und unbekannte Zustände.

[REQ-DIA-0017](requirements/DIA.md#req-dia-0017) [REQ-DIA-0018](requirements/DIA.md#req-dia-0018) [REQ-DIA-0019](requirements/DIA.md#req-dia-0019) [REQ-DIA-0030](requirements/DIA.md#req-dia-0030)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0017 · Nur tatsächlich wirksame Lerner**

Die Lernstatussensoren müssen kalte, abgeschaltete, eingefrorene oder wirksame Schichten anhand der tatsächlich angewandten Ausgabe unterscheiden.

**Abnahme** Eine aktivierte, leere Shademap und ein nicht servierreifer Bias melden cold_start und erscheinen nicht als aktive Korrekturquelle. (UC-0014)

**REQ-DIA-0018 · Gelernte und angewandte Faktoren**

Die Biasdiagnose muss gelernte Zellwerte von den auf der aktuellen Kurve freigegebenen Faktoren unterscheiden.

**Abnahme** Eine nicht servierreife Zelle zeigt bei gesunder Prognose den Anwendungsfaktor 1 und bei fehlgeschlagener Prognose bleibt ihr Lernwert mit applied null sichtbar. (UC-0014)

**REQ-DIA-0019 · Bandquelle nur bei Band**

Die Sensordiagnose darf eine Bandquelle ausschließlich bei ausgegebenem Band melden.

**Abnahme** Bei deaktiviertem Band fehlt band_source im Zustand und nach Aktivierung erscheint die Herkunft des tatsächlich ausgegebenen Bands. (UC-0014)

**REQ-DIA-0030 · Verfügbare Intraday-Skalaranzeige**

Der Intraday-Skalar-Sensor muss einen vorhandenen Wert auf drei Dezimalstellen runden und ohne Faktor einen unbekannten Zustand liefern.

**Abnahme** Ein Faktor von 1,23456 ergibt bei verfügbarer Quelle 1,235, ein fehlender Faktor ergibt None. (UC-0014)

</details>

Ein Diagnose-Sensor behauptet nie eine Wirkung, die er nicht hat.

- Die Lernstatus-Sensoren melden ausschließlich Werte aus
  `LEARNER_STATUS_VALUES`: `active` (schaltet **und** formt die Kurve gerade),
  `off` (Kill-Switch), `disabled_by_drift`, `frozen` (Kollaps-Detektor oder
  Physik-Fallback) und
  `cold_start` — aktiviert, aber **ohne** gelernten Zustand. `active` wäre dort
  eine Statuslüge.
- Ein aktivierter Shademap-Kanal ohne **ein einziges Bin** und ein aktivierter
  Day-ahead-Lerner ohne mindestens eine servierreife θ-Zelle (`n >=
  RLS_MIN_SAMPLES`) melden `cold_start`, nicht `active`.
- `correction_source` benennt die tatsächlich wirkende Kombination präzise:
  `none`, `intraday`, `day_ahead`, `shademap`, die jeweiligen Zweierkombinationen
  oder `shademap+day_ahead+intraday`; eine konfigurierte, aber kalte Schicht
  erscheint dort nicht.
- Unbekannte Werte melden `None`, nie einen erfundenen Status.
- `bias_cells` zeigt je Zelle das gelernte `theta`, die Stützmenge `n` und
  den für die ausgegebene Prognose freigegebenen Zellfaktor `applied` vor der
  Mischung entlang der Sonnenzeit. Kalte Zellen und ausgeschaltete, durch Drift
  abgeschaltete oder eingefrorene Bias-Korrekturen geben `applied: 1.0` aus.
  Fehlt eine aktuelle Prognose, melden aktive Diagnosen und Intraday-Faktor
  unbekannt. Die zuletzt angezeigten Lernwerte bleiben bei `applied: null`
  sichtbar. Ohne gelernte Zellen stehen `bias_cells: {}` und `cells_n: 0`.
- `band_source` erscheint **nur, solange ein Band existiert** (§11.3).
- Scoreboard-Sensoren melden `None` statt einer fabrizierten Null, wenn das
  Fenster keine gewerteten Tage hat (§15).

## §15 Metriken und Skill-Scoreboard

<a id="req-eva-0031"></a>
**REQ-EVA-0031** · Das Scoreboard bewertet archivierte Ausgaben auf der dazugehörigen Messbasis und weist AC, DC und ergänzende Vergleiche getrennt aus.

[REQ-EVA-0004](requirements/EVA.md#req-eva-0004)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-EVA-0004 · Getrennte Scoreboard-Basen**

Das Scoreboard muss ausgegebene Prognosen getrennt auf ihrer belegten AC- und DC-Messbasis vergleichen.

**Abnahme** Eine nicht belegte DC-Stunde verhindert keine sonst zulässige AC-Wertung und eine fehlende archivierte AC-Kurve wird für den Score nicht aus DC rekonstruiert. (UC-0013)

</details>

### §15.1 Metrikdefinitionen

<a id="req-eva-0032"></a>
**REQ-EVA-0032** · Tages-MAE und Stunden-MAE bewerten Energiefehler. Der DC-nRMSE gewichtet belegte Stunden gleich und bezieht den quadratischen Mittelwert der Fehler auf die installierte Leistung der gemessenen Module für eine Stunde.

[REQ-EVA-0005](requirements/EVA.md#req-eva-0005) [REQ-EVA-0006](requirements/EVA.md#req-eva-0006) [REQ-EVA-0007](requirements/EVA.md#req-eva-0007) [REQ-EVA-0008](requirements/EVA.md#req-eva-0008) [REQ-EVA-0034](requirements/EVA.md#req-eva-0034)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-EVA-0005 · Absoluter Tagesenergiefehler**

Die Primärmetrik muss den absoluten Fehler der DC-Tagesenergie in kWh verwenden.

**Abnahme** Bei 3 kWh Prognose und 2 kWh Messung für einen Tag beträgt der Tagesfehler 1 kWh. (UC-0013)

**REQ-EVA-0006 · Taglicht-Stundenfehler**

Der Stunden-MAE muss nur Stunden mit materieller Energie auf mindestens einer der beiden Seiten einbeziehen.

**Abnahme** Das Ergänzen vollständig leerer Nachtstunden ändert den Stunden-MAE nicht und eine einseitig positive Stunde trägt ihren vollen Absolutfehler bei. (UC-0013)

**REQ-EVA-0007 · Kapazitätsbezogener DC-nRMSE**

Der DC-nRMSE muss die gemeinsamen Stunden gleich gewichten und den quadratischen Fehler auf die installierte Leistung der gemessenen Module für eine Stunde normieren.

**Abnahme** Zwei Stundenfehler von 0 und 100 Wh bei 500 Wp gemessener Kapazität ergeben gerundet 14,14 % unabhängig von ungemessener Zusatzkapazität. (UC-0013)

**REQ-EVA-0008 · Wetterstratifizierung**

Die Fehleraufschlüsselung muss Tage nach clear, mixed, overcast und fog ausweisen.

**Abnahme** Ein Satz Tage mit vier expliziten Wetterklassen erscheint in vier getrennten Strata und Saisonangaben erzeugen kein zusätzliches Wetterstratum. (UC-0013)

**REQ-EVA-0034 · Dominante Tageswetterklasse**

Die Scoreboard-Schichtung muss die Tageswetterklasse aus passendem archiviertem Stundenkontext ableiten, bei Altformat ohne Energiekurve nach Stundenzahl.

**Abnahme** Fremddatums- und ungültige Zeitstempel werden ignoriert, bei reiner Altformat-Klassifikation gewinnt das häufigste Stundenlabel. (UC-0013)

</details>

- **Tages-kWh-Fehler** ist die **Primärmetrik**: der absolute Fehler der
  Tagesenergie gegen die gemessene Summe. Der DC-Tagesring des Scoreboards
  (`DayScore`) führt kWh,
  die DC-Stundenwerte und der AC-Tagesvergleich führen Wh.
- **Taglicht-Stunden-MAE** ist die berichtete **Zweitmetrik**: mittlerer
  absoluter Stundenfehler, **eingeschränkt auf Tageslichtstunden** (die
  Vereinigung wird auf Stunden beschränkt, in denen mindestens eine Seite
  materiell von 0 verschieden ist — Nacht- und Dämmerungszeilen dürfen den
  Mittelwert nicht verdünnen).
- **DC-nRMSE** misst den quadratischen Stundenfehler in Prozent der
  installierten Leistung der gemessenen Module. Für jede gemeinsame
  vollständige Stunde ist der Fehler die ausgegebene korrigierte Energie
  minus Messung in Wh DC. Die Berechnung lautet
  `100 × √(Σ Fehler² / n) / (Σ Wp × 1 h)`. Jeder Stundenvergleich zählt
  gleich viel, auch wenn die einzelnen Tage unterschiedlich viele
  vergleichbare Stunden haben. Ohne Stundenpaare entfällt die Kennzahl.
- **Stratifizierung** nach `clear`, `mixed`, `overcast` und `fog` (§8).
  Winter bezeichnet eine Saison und bildet keine weitere Wetterklasse.
- **Zielkorridor:** Day-ahead nRMSE ≤ ~10 % kWp, Tages-kWh-MAE ≤ ~15 % an
  Mischtagen. Nebel bleibt die härteste Klasse; dort hilft vor allem der
  Intraday-Skalar plus breite Bänder.

### §15.2 Scoreboard-Berechnung

<a id="req-eva-0033"></a>
**REQ-EVA-0033** · Zeitgerechte Ausgaben, passende Quellen und belegte Intervalle entscheiden einzeln über DC- und AC-Wertung, Randzeiten, Parallel- und Zählervergleiche.

[REQ-API-0007](requirements/API.md#req-api-0007) [REQ-EVA-0009](requirements/EVA.md#req-eva-0009) [REQ-EVA-0010](requirements/EVA.md#req-eva-0010) [REQ-EVA-0011](requirements/EVA.md#req-eva-0011) [REQ-EVA-0012](requirements/EVA.md#req-eva-0012) [REQ-EVA-0013](requirements/EVA.md#req-eva-0013) [REQ-EVA-0014](requirements/EVA.md#req-eva-0014) [REQ-EVA-0015](requirements/EVA.md#req-eva-0015) [REQ-EVA-0016](requirements/EVA.md#req-eva-0016) [REQ-EVA-0017](requirements/EVA.md#req-eva-0017) [REQ-EVA-0018](requirements/EVA.md#req-eva-0018) [REQ-EVA-0019](requirements/EVA.md#req-eva-0019) [REQ-EVA-0020](requirements/EVA.md#req-eva-0020) [REQ-EVA-0021](requirements/EVA.md#req-eva-0021) [REQ-EVA-0022](requirements/EVA.md#req-eva-0022) [REQ-EVA-0023](requirements/EVA.md#req-eva-0023) [REQ-EVA-0024](requirements/EVA.md#req-eva-0024) [REQ-EVA-0025](requirements/EVA.md#req-eva-0025) [REQ-EVA-0037](requirements/EVA.md#req-eva-0037) [REQ-EVA-0038](requirements/EVA.md#req-eva-0038) [REQ-EVA-0039](requirements/EVA.md#req-eva-0039) [REQ-EVA-0055](requirements/EVA.md#req-eva-0055) [REQ-EVA-0056](requirements/EVA.md#req-eva-0056) [REQ-EVA-0057](requirements/EVA.md#req-eva-0057) [REQ-EVA-0058](requirements/EVA.md#req-eva-0058) [REQ-EVA-0059](requirements/EVA.md#req-eva-0059) [REQ-EVA-0061](requirements/EVA.md#req-eva-0061) [REQ-EVA-0062](requirements/EVA.md#req-eva-0062) [REQ-EVA-0063](requirements/EVA.md#req-eva-0063) [REQ-MSR-0014](requirements/MSR.md#req-msr-0014) [REQ-MSR-0023](requirements/MSR.md#req-msr-0023)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0007 · Lesende Prüfung eines geschlossenen Tags**

Die Admin-Aktion review_dc_day muss genau einen geschlossenen lokalen Tag exklusiv und ohne Speicherung prüfen.

**Abnahme** Ein gültiger Aufruf liefert result und beobachtete Teilintervalle ohne Store-Schreibzugriff, ein Tag in der laufenden Zukunft oder eine unpassende Messbindung ergibt keine Tageswertung. (UC-0013)

**REQ-EVA-0009 · Zeitgerechte ausgegebene Referenz**

Die Nachtwertung muss die eingefrorene korrigierte Ausgabe gegen passende Messung bewerten und nur eine spätestens um lokal 06 Uhr nachweisbar verfügbare Ausgabe zulassen.

**Abnahme** Eine Ausgabe um 06 Uhr kann zulässig sein, während fehlendes issued_at oder ein erst danach liegendes gültiges computed_at keinen Score erlaubt. (UC-0013)

**REQ-EVA-0010 · Dauerhaftes Verspätungsveto**

Ein bestätigtes Verspätungsveto muss DC- und AC-Wertung der betroffenen archivierten Ausgabe gemeinsam dauerhaft zurückziehen.

**Abnahme** Ein belegter Vorlaufverstoß zieht beide Wertungen auch bei pausiertem Scoreboard zurück und bleibt nach Neustart und Verdrängung der Ausgabe wirksam. (UC-0013)

**REQ-EVA-0011 · Zeitzone der archivierten Ausgabe**

Die Nachtwertung muss die Nachholung bei abweichender nachgewiesener Ausgabezeitzone aussetzen und vorhandene Messungen und Wertungen erhalten.

**Abnahme** Ein Wechsel der HA-Zone überspringt den betroffenen Nachtwertungstag ohne Vetoeintrag und die ursprüngliche Zone ermöglicht danach wieder eine Bewertung. (UC-0013)

**REQ-EVA-0012 · Belegte lokale DC-Tagesenergie**

Die DC-Tageswertung muss vollständige Tageslichtmessung aller gebundenen Kanäle auf zur Ausgabe passender Modellbasis verlangen.

**Abnahme** Eine fehlende Pflichtstunde verhindert die Tageswertung und bei jeder Pflichtstunde belegten Messungen einer Teilanlage werden die archivierten Werte genau dieser Module verglichen. (UC-0013)

**REQ-EVA-0013 · Ungültige Tageskurven**

Die Wertung muss nicht endliche, negative oder teilweise numerisch beschädigte Tagesprognosen und Messungen ohne neuen Tageswert ablehnen.

**Abnahme** Eine korrigierte Kurve mit einem ungültigen Eintrag führt zu keiner Wertung, während ein vollständig fehlendes korrigiertes Archivfeld eine gültige alte RAW-Kurve zulässt. (UC-0013)

**REQ-EVA-0014 · Vollständiger AC-Tagesvergleich**

Der separate AC-Vergleich muss die exakte archivierte AC-Kurve und die vollständige vorzeichenrichtige Messung desselben Quellenhashs und lokalen Tags verwenden.

**Abnahme** Ein lokaler DST-Tag mit vollständigen vier Prognosevierteln und zwölf eindeutigen Messwerten je UTC-Stunde bleibt wertbar, eine einzige fehlende Messung oder ein Quellenwechsel sperrt die AC-Wertung. (UC-0013)

**REQ-EVA-0015 · Begrenzte AC-Nachttoleranz**

Der AC-Vergleich darf positive Vorab-Nettoenergie nur bis insgesamt 3 Wh bei Sonnenhöhe von höchstens minus 7° an sämtlichen betroffenen Messmittelpunkten als Nachtrauschen zulassen.

**Abnahme** Eine identische positive Vorabmessung unter 3 Wh bleibt nachts in der Energiebilanz und sperrt bei Tageslicht die Wertung. (UC-0013)

**REQ-EVA-0016 · Eigenständige DC-Stundenwertung**

Die DC-Stundenprüfung muss auch bei unvollständigem Tag die gemeinsamen gültigen UTC-Stunden separat auswerten.

**Abnahme** Ein Tag unter 75 % Abdeckung liefert für fünf gültige gemeinsame Stunden ausschließlich einen Stundenbericht und keinen Tageswert oder eine Lernfreigabe. (UC-0013)

**REQ-EVA-0017 · DC-nRMSE nur für belegte Kapazität**

Die Stundenwertung muss für den DC-nRMSE eine passende archivierte Quellenbindung, Konfigurationsidentität und gemessene Kapazität voraussetzen.

**Abnahme** Nach Änderung der gemessenen Kapazität bleibt die Stunden-MAE früherer geeigneter Werte erhalten, während Tage ohne passende Kapazitätsbasis aus dem aktuellen nRMSE entfallen. (UC-0013)

**REQ-EVA-0018 · Randenergieschätzung mit Schlafbeleg**

Eine DC-Randenergieschätzung darf nur ohne innere Pflichtlücke und bei konsistenten Schlafgrenzen auf allen Messkanälen ausgewiesen werden.

**Abnahme** Ein sonst identischer partieller Tag mit innerer Lücke zeigt nach Neuauswertung kein estimated_day_wh, während die beobachtete Randenergie unverändert als Messbeobachtung erscheint. (UC-0013)

**REQ-EVA-0019 · Passiver M4-M8-Parallelversuch**

Der Parallelversuch muss aus derselben veröffentlichten Generation eine zusätzliche M4-M8-Kurve bei erkannter Referenzgeometrie berechnen, ohne deren produktive Ausgabe zu verändern.

**Abnahme** Bei passender Geometrie werden die fünf Dreiminutenmitten je Viertelstunde des Kandidaten aus denselben Wetterdaten berechnet und ein fehlerhafter Kandidatenlauf lässt die reguläre Prognose bestehen. (UC-0013)

**REQ-EVA-0020 · Gemeinsame Stunden des Parallelversuchs**

Der stündliche Parallelvergleich muss nur gemeinsame Mess- und Prognosestunden der beiden Module derselben Konfiguration berücksichtigen.

**Abnahme** Fehlt eine der beiden Messungen, trägt diese Stunde zu keinem Variantenfehler bei. Wechsel der Wetterlage innerhalb einer Klasse schließen die Stunde nur aus der Wettergliederung des Parallelversuchs aus. Im Gesamtvergleich zählen vollständig gepaarte Stunden weiter. (UC-0013)

**REQ-EVA-0021 · Geometrischer Viertelstundenplan**

Das Archiv des Wandversuchs muss aus den lokalen Ausgabegrundlagen unveränderte produktive und alternative DC-Viertelstunden mit dem zur Ausgabe bestimmten Azimutplan sichern.

**Abnahme** Aus den mittigen Sonnenpositionen werden Viertelstunden in die halboffenen Abschnitte zwischen 170° und 210° eingeteilt und ein Altsnapshot ohne beide Reihen liefert keinen Phasenvergleich. (UC-0013)

**REQ-EVA-0022 · Einheitliche Phasenstundenbelege**

Die Phasenauswertung muss je Viertelstunde drei gültige Fünfminutenwerte jedes Moduls sowie rechtzeitige Ausgabe und stabile Bindungen verlangen.

**Abnahme** Eine fehlende Fünfminutenmessung sperrt nur die betroffene Viertelstunde und bestätigte frühere Produktion sperrt die Ausgabe dauerhaft auch nach Recorder-Revision. (UC-0013)

**REQ-EVA-0023 · Betriebsfenster beider Module**

Das Betriebsfenster muss auch außerhalb des Wandplans nur zeitgleich belegte Viertelstunden ab dem späteren Ausgabezeitpunkt beider Modelle bewerten.

**Abnahme** Eine gültige gemeinsame Viertelstunde außerhalb des Azimutplans zählt im Betriebsfenster und bei fehlenden Paaren bleiben Energie und Fehlermittel unbekannt. (UC-0013)

**REQ-EVA-0024 · Hoymiles-Zählervergleich**

Der separate Hoymiles-Zählervergleich muss beide DC-Tagesprognosen für diese Vergleichsbasis mit 0,9472 multiplizieren und nur einem eindeutig gebundenen Zähler mit gültigen Tagesgrenzen gegenüberstellen.

**Abnahme** Bei 100 Wh DC entstehen für beide Varianten je 94,72 Wh Vergleichsprognose und eine Zuordnung zu einem anderen Port führt zu keinem Ergebnis. (UC-0013)

**REQ-EVA-0025 · Zähler-Nachholfenster**

Die Zählerauswertung muss fehlende passende M4-M8-Wertungen aus dem vierten bis neunten Ortstag getrennt nachholen.

**Abnahme** Ein älterer Tag mit belegtem passendem Zählerpaar wird nachgewertet und löst dabei weder erneutes Training noch AC-Scoring oder Kalibrierung aus. (UC-0013)

**REQ-EVA-0037 · Begrenztes DC-Wertungsfenster**

Die DC-Wertungsreihe muss auf das konfigurierte Scoreboard-Fenster zugeschnitten werden.

**Abnahme** Bei einem Zwei-Tage-Fenster bleiben von vier aufeinanderfolgenden Tagen die zwei jüngsten. (UC-0013)

**REQ-EVA-0038 · Keine rückwirkende Archivbindung**

Ein Nachtlauf darf bei einem Altsnapshot ohne belegte Messbindung keine neue DC-Wertungsberechtigung ableiten.

**Abnahme** Selbst nach bestätigter Recorder-Leistungsdimension bleibt die historische Abfrage ohne archivierten Bindungsnachweis unverified_binding. (UC-0013)

**REQ-EVA-0039 · Nachweis der Leistungsdimension bei Neuwertung**

Neue Tageswertungen müssen aktualisierte Messungen mit verifizierter Leistungsdimension und passender Quellenbindung voraussetzen.

**Abnahme** Alte Werte allein reichen nicht für eine neue Wertung, eine vollständige bestätigte Neuabfrage kann denselben Tag danach freigeben. (UC-0013)

**REQ-EVA-0055 · Zeitachsenintegrität des Parallelversuchs**

Der Parallelversuch muss einen lückenlosen gültigen und geordneten Verlauf aller Viertelstunden des Zieltags verlangen.

**Abnahme** Ungültige Viertelstunden auch nachts sowie fehlende, doppelte und ungeordnete Viertelstunden unterbinden die Kandidatenkurve. (UC-0013)

**REQ-EVA-0056 · AC-Leistung bei Dunkelheit**

Drei direkt aufeinanderfolgende vollständige Fünfminutenintervalle mit jeweils mindestens 15 W Erzeugung und Sonnenhöhe höchstens −7° am jeweiligen Mittelpunkt müssen die AC-Tageswertung und die Wirkungsgradkalibrierung des Tages sperren.

**Abnahme** Die Sperre greift auch nach Ausgabe und über eine Stundengrenze. Eine Lücke unterbricht die Folge. Bezug und einzelne Spitzen bleiben zulässig. (UC-0013)

**REQ-EVA-0057 · Korrekturen je Wetterklasse**

Die DC-Nachprüfung muss je archivierter Wetterklasse die Stunden-MAE von Rohmodell, Schattenkorrektur und ausgegebener Prognose auf identischen Messkanälen und Stunden ausweisen.

**Abnahme** Fehlt die vollständige Messung, die Wetterklasse oder eine der drei Kurven, bleibt die betroffene Stunde aus dem Schichtvergleich ausgeschlossen. (UC-0013)

**REQ-EVA-0058 · Zählerbasis und Leistungsintegral**

Die Diagnose darf eine Differenz zwischen beobachteter DC-Energie und bestätigtem Hoymiles-Tageszähler nur bei durchgehender Leistungsmessung über die belegten Zähleranstiege ausweisen.

**Abnahme** Eine doppelte oder fehlende Innenmessung zeigt die Lücke. Fehlt der Anfang oder das Ende, entfällt der Zahlenvergleich. (UC-0013)

**REQ-EVA-0059 · Fehler der DC-Energie im Betriebsfenster**

Das Scoreboard muss die ausgegebene DC-Energie je geschlossenem Ortstag über dieselben vollständigen Produktionsstunden aller zugeordneten Messkanäle vergleichen. Mindestens drei gemeinsame Stunden und 75 % der Pflichtstunden sind erforderlich. Nur vollständige oder an allen fehlenden Rändern schlafkompatible Tage ohne Innenlücke zählen zum Mittel. Bei Teilanlagen muss jede für den Vergleich verwendete Modulkurve gültig sein.

**Abnahme** Bei sieben von neun Stunden mit 1.470 Wh Prognose und 1.480 Wh Messung beträgt der Fensterfehler −10 Wh. Eine ungeklärte Randstunde erlaubt höchstens einen getrennten Teilvergleich, auch bei Ausfall eines Einzelports außerhalb des Fensters. Eine geänderte Pflichtstundenmenge oder fehlende RAW-Referenz sperrt die Wiederverwendung. Beginnt das erste positive Fünfminutenintervall um 05:30 Uhr, scheidet eine erst um 05:40 Uhr berechnete Ausgabe auch bei einem gespeicherten Bericht aus. Lücken im Fenster, fehlende Quellenbelege, verspätete Ausgaben und unplausible Messungen verhindern die Wertung. Strenge Tageswertung und Lernen bleiben unabhängig. (UC-0013)

**REQ-EVA-0061 · Historische AC-Tagesprüfung**

Der Tagesvergleich muss die archivierte AC-Kurve mit der vorzeichenrichtigen Messung desselben abgeschlossenen Ortstags vergleichen und bei fehlender Zeit-, Wetter-, Quellen- oder Intervallbestätigung den Grund ausweisen.

**Abnahme** Tage mit 23 und 25 Stunden liefern bei vollständiger Deckung stündliche Soll-Ist-Paare und den Tagesfehler. Eine fehlende Fünfminutenmessung sperrt die Tagessumme. Eine fehlende AC-Kurve wird nie mit heutigem η ergänzt. (UC-0013)

**REQ-EVA-0062 · Zeitgerechte DC-Ausgaben nach Vorlauf**

Die Integration muss bei aktivem Scoreboard frische Ausgaben für 15, 30, 60, 120, 360 und 1.440 Minuten Mindestvorlauf auf vorab geplanten Tageslichtviertelstunden je Serie getrennt festhalten.

**Abnahme** Eine Ausgabe um 09:00 UTC kann die Viertelstunde 09:15 für den kürzesten Vorlauf belegen. Eine Mikrosekunde später kommt dafür frühestens 09:30 infrage. Je Ziel bleibt die jüngste gültige Ausgabe mit ihren ursprünglichen Eingaben erhalten. Unbrauchbare Wetterintervalle, spätere Messmerkmale und fremde Serien dürfen keinen Wert ergänzen. (UC-0013)

**REQ-EVA-0063 · Gemeinsamer Soll-Ist-Vergleich der Prognosestufen**

Jede Auswertung muss die DC-Energie vor Korrektur, nach langsamen Korrekturen und bei Ausgabe gegen dieselben vollständigen Messviertelstunden prüfen. Je Vorlauf müssen Anzahl, Abdeckung, MAE, Bias und WAPE sowie die zusätzliche Schnittmenge aller Vorläufe erkennbar sein.

**Abnahme** Drei eindeutige Fünfminutenwerte je Modul sind Pflicht. Eine fehlende Nachtkurve verhindert keine gültigen Kurzfristpaare. Eine spätere Dublette entzieht dem betroffenen Intervall die Wertung. Ein anhaltend unplausibler Kanal sperrt unabhängig von der Kanalreihenfolge den Tag. Nach Änderung der Modulleistung bleiben frühere Messbelege unverändert. Eine echte Null bleibt erhalten. Bei ausschließlich null gemessenen Wh ist WAPE unbekannt. Fehlt ein Vorlauf, zählt die Viertelstunde nur für die einzelnen belegten Vorläufe. (UC-0013)

**REQ-MSR-0014 · Nachweis der Hoymiles-Ruhephasen**

Die Moduldiagnose muss einen Schlafübergang nur bei übereinstimmenden Recorder-Belegen zweier eindeutig gebundener Ports desselben Geräts bestätigen.

**Abnahme** Ein synchroner Übergang binnen zwei Sekunden nahe dem Sonnenstand von höchstens vier Grad absolut mit höchstens 1 W und belegten Zählern kann bestätigt werden, ein widersprüchlicher Zählerbeleg bleibt unbestätigt. (UC-0013)

**REQ-MSR-0023 · Gemeinsame Messintervalle der AC-Wege**

Die Prüfung muss die AC-Ausgänge je Wechselrichter mit ihrer zugeordneten DC-Energie und die vollständige Summe der AC-Ausgänge mit dem Anlagenzähler auf jeweils identischen gültigen Fünfminutenintervallen vergleichen.

**Abnahme** Bei 600 Wh DC, 572 Wh Wechselrichter-AC und 564 Wh Anlagen-AC über dieselben Intervalle beträgt die Messwegdifferenz −8 Wh. Eine Lücke verkürzt das betroffene Fenster für alle Operanden. Bei fehlender Gruppe gibt es keine Anlagensumme. Ein bei Ausgabe ungruppiertes Modul verhindert die vollständige Bilanz auch nach seinem Entfernen. Dunkelheit, ungesicherte Ränder, Schlafhinweise und Quellenwechsel bleiben erkennbar. (UC-0013)

</details>

Die zeitliche Zulassung folgt für reguläre Wertung, Parallelvergleich
und die spätere Zählerauswertung derselben Regel. Maßgeblich ist der
spätere Zeitpunkt von Ausgabe und Berechnung. Die Prüfung umfasst die erste
positive Stunde der Referenz, beim Vergleich zusätzlich jene des Kandidaten,
sowie bestätigte frühere Messproduktion. Eine positive Stunde vor Verfügbarkeit
oder eine Ausgabe nach der lokalen Ausschlusszeit verhindert die Wertung.
Das Alter bei der Nachholung ändert diesen Entscheid nicht. Die gesonderten
Regeln für AC-Eigenverbrauch und den belegbaren Messbeginn bleiben erhalten.
Ein bestätigtes Verspätungsveto für die archivierte Ausgabe zieht die DC-
und AC-Tageswertung gemeinsam zurück, auch bei pausiertem Scoreboard oder
inzwischen entferntem AC-Zähler. Beim Laden älterer Speicherstände
entfallen verbliebene Wertungen nur bei Übereinstimmung des Vetos mit dem
wirksamen Ausgabezeitpunkt. Die Rücknahme bleibt über die Verdrängung der
Ausgabe aus dem Archiv hinaus wirksam.

Ist im Archiv eine andere Ausgabezeitzone als die aktuelle HA-Zeitzone
hinterlegt, setzt die Nachholung für diesen Tag aus. Dieselbe Datumsangabe
kann dann einen anderen UTC-Zeitraum bezeichnen. Die vorhandenen Messungen
und Wertungen bleiben erhalten. Aus dem Zonenwechsel entsteht kein
Verspätungsbeleg. Bei Rückkehr zur ursprünglichen Zone gelten wieder die
regulären Prüfungen. Ältere Ausgaben ohne Angabe der Zone durchlaufen die
bisherigen Zeit- und Abdeckungsprüfungen.

Nächtlich, **pro Vortag**, berechnet der Coordinator den Tages-kWh-Fehler der
Motor-Prognose **as issued** gegen die **gemessene** Ist-Summe, plus die
**Stunden-MAE** des Motors. Das Fenster umfasst die letzten
**14 gewerteten DC-Tage**, auch über längere Kalenderzeiträume hinweg
(§15.5). Der Coordinator liest `DEFAULT_SCOREBOARD_WINDOW_DAYS` aus
`const.py` als Vorgabe für `cfg.get`. Der Config- und Options-Flow bietet
kein Feld für die Fenstergröße. Die Stratifizierung folgt der dominanten Wetterklasse des
jeweiligen Tages (§8).

Für den passiven Phasenvergleich sichert `core/shadow_trial_phases.py` die
Ausgabe mit `capture` und `archive`. `timing` und `evidence` werten die
Messintervalle aus. `summary` fasst die bewertbaren Phasen zusammen.

**Fairness / kein Leakage (kritisch):**

- die **Motor**-Zahl kommt aus der **as issued**-Prognose des Vortags (aus dem
  Issued-Ring, §16.2) — **nie** mit heutigem Lernstand nachgerechnet; gewertet
  wird nur ein Tag, dessen Snapshot **bis einschließlich 06:00 Uhr** dieses
  lokalen Tages ausgegeben wurde. Der Nachweis erfordert einen lesbaren
  `issued_at`-Zeitpunkt mit Zeitzone. Fehlt er, gilt `missing_issue_time`,
  bei ungültigen oder zonenlosen Werten `invalid_issue_time`. Ein gültiges
  späteres `computed_at` verschiebt die effektive Ausgabe nach hinten.
  `computed_at` und `archived_at` allein belegen keine Veröffentlichung.
  Ohne nachweisbare Ausgabe bleiben auch neue zeitabhängige Lern- und
  Driftschritte gesperrt.
- die **Ist**-Zahl ist die Summe der gemessenen Modulwerte aus dem
  Actuals-Ring. Ein aktueller Store wird nur gewertet, wenn jede vom Issued-
  Snapshot getragene geometrische Tageslichtstunde auf allen Messkanälen
  vollständig vorliegt. Für Tageswerte bei gebrochenem UTC-Offset genügt für den über Ortsmitternacht reichenden Anteil der Fünfminutenbeleg innerhalb des Ortstags mit passender archivierter lokaler Prognoseenergie. Stunden-MAE verwendet dort die tatsächlich belegten gemeinsamen UTC-Stunden. Neue Recorder-Belege führen die Entitätsbindungen der Messung mit. Ein bereits gewerteter Tag bleibt bei geändertem Messsatz auf seiner ursprünglichen Basis. Gespeicherte Altwertungen ohne nachweisbare Entitätsbindung übernimmt der Nachtjob ohne erneuten Recorder-Abgleich. Für einen ausstehenden Score kann der Nachtjob im Nachholfenster einen neuen Messsatz belegen und mit der dazugehörigen Modellteilmenge vergleichen.

Eine nicht-finite oder negative **Motor- oder Ist-Zahl** macht den Tag
**ungewertet** (`score_day` verwirft ihn: kein Ring-Eintrag, keine
Persistenz) — die frühere 0,0-Klemmung fabrizierte mit `|Motor − 0|` den
schlechtestmöglichen Motortag ins Fenster. Auf dem Aggregationspfad bereits
gewerteter Tage degradieren nicht-finite Einzelwerte weiterhin zu 0,0, statt
eine Exception oder einen unsinnigen Fehler in die Aggregate zu tragen.
Eine leere oder teilweise numerisch beschädigte ausgegebene Stundenkurve
bleibt ebenfalls ungewertet. Einzelne ungültige Einträge (einschließlich
boolescher Werte) werden für diesen Tagesvergleich nicht still entfernt;
ein RAW-Ersatz für eine beschädigte korrigierte Kurve würde den bewerteten
Modellstand ändern. Nur wenn das Feld `corrected_hourly_wh` im Archiv
vollständig fehlt, ist die alte RAW-Ersatzkurve zulässig. Explizite endliche
Nullwerte bleiben gültige Energie.

**Plausibilität des AC-Messpunkts.** Drei aufeinanderfolgende, eindeutige und abgeschlossene Fünfminutenintervalle mit jeweils mindestens 15 W Erzeugung nach Vorzeichenkorrektur und höchstens −7° Sonnenhöhe am Intervallmittelpunkt sperren Tagesprojektion, neue AC-Wertung und η-Kalibrierung für diesen Ortstag. Schon diese Mindestfolge entspricht 3,75 Wh und übersteigt damit das Rauschbudget. Die Prüfung umfasst auch Zeiten nach der Prognoseausgabe. Die Prüfung startet an der lokalen Mitternacht, auch wenn sie eine UTC-Stunde schneidet. Ein belegter Verdacht hat bei aktueller Quelle Vorrang vor anderen Messlücken. Sie zieht keinen geschätzten Offset ab und verändert weder Messwerte noch DC-Training oder bereits gespeicherte Bewertungen.

**Vergleich der Korrekturen.** Die DC-Nachprüfung liefert optional `correction_by_weather` mit Anzahl und stündlichem MAE in Wh für RAW, Slow-only und korrigiert. Übergangsstunden behalten die für die Ausgabe archivierte dominante Klasse. Je archivierter Wetterklasse zählen nur gemeinsame vollständige Messstunden derselben Module mit allen drei Kurven. Die Diagnose beeinflusst weder Training noch Modellwahl.

**Separater AC-Tagesvergleich.** Bei aktivem Scoreboard und konfiguriertem
AC-Anlagenzähler prüft der Nachtjob die archivierte AC-Stundenkurve gegen
die vorzeichenrichtig integrierte AC-Messung. Jede UTC-Stunde des lokalen
Tages braucht vier gültige Prognoseintervalle und zwölf eindeutige
Fünfminutenmessungen. Die Ortszeit bestimmt den Tagesumfang einschließlich
der Zeitumstellung. Bei gebrochenen UTC-Stunden an der Ortsmitternacht
reicht die AC-Stundenkurve für diese Auswertung nicht aus. Negative einzelne
Messstunden bleiben in der Bilanz, eine negative oder nicht endliche
Tagessumme ist ungültig.

Die Prognose muss die Zeitprüfung bestehen und die vollständige Wetter-
und AC-Kurve enthalten. Der bei Veröffentlichung gebildete Hash
`ac_meter_source` bindet Messentität, Vorzeichen und lokale Zeitzone an den Snapshot.
Eine positive AC-Prognose für eine vor Ausgabe beginnende Stunde sperrt
die AC-Wertung. Bei der Messung gilt eine enge Rauschtoleranz. Die Summe
aller positiven Stunden-Nettoenergien vor Ausgabe darf höchstens 3 Wh
betragen und in jeder betroffenen Stunde muss der Sonnenstand an allen
zwölf Fünfminuten-Mittelpunkten höchstens −7° erreichen. Negative Stunden
vergrößern die Toleranz nicht. Die Tagesbilanz behält sämtliche Werte.
Die übrigen Zeit- und Produktionsprüfungen bleiben gültig.
Ältere Archive ohne diesen Nachweis liefern keinen AC-Score. Der Vergleich
verwendet ausschließlich die tatsächlich ausgegebene AC-Kurve, auch wenn
eine spätere Umrechnung aus DC mit einem neuen η möglich wäre.
Eine unvollständige DC-Stunde allein sperrt die AC-Wertung nicht.
Die beiden Wertungen sind getrennt. Das optionale Feld `ac_days` im
Scoreboard speichert je Zieltag Messbasis, Messwert und Prognose in Wh
für bis zu 14 gewertete Tage. Ein bestätigter verspäteter Ausgabetermin
zieht auch die zugehörige AC-Wertung im Nachholfenster zurück. Der Vergleich
ändert weder Lerner noch ausgegebene Leistung oder DC-Wertung.

**Eigenständige DC-Stundenwertung und Randenergie.** Die reguläre Tages-
und Stunden-MAE über vollständig belegte Tage bleibt erhalten. Der Nachtlauf
berechnet zusätzlich aus derselben Statistikabfrage eine eigene Auswertung
für Tage mit ganzstündigen UTC-Grenzen, auch wenn Pflichtstunden fehlen.
Der Prüfzeitraum umfasst alle geometrischen Tageslichtstunden und Stunden
mit positiver Prognose oder positivem vollständigem Modul-Stundenwert.
Ausgegebene Kurve, Wetter, Zeitpunkt, Modulzuordnung und Plausibilität
bleiben verbindlich. Bei Unterschreitung der 75-%-Tagesgrenze zählen
weiterhin vollständige gemeinsame Stunden, ohne Tagesschätzung und ohne
Lernfreigabe. Bereits der Beginn eines positiven Fünfminutenintervalls
vor der Ausgabe sperrt die Zusatzwertung für diese Ausgabe dauerhaft.
Der gesonderte Beleg `dc_review_late` bleibt beim Ausgabe-Archiv.
Eine korrigierte Messreihe kann eine Schätzung bei neuen Lücken oder
Produktionskollaps zurückziehen. Bei Altarchiven markiert die Messhistorie
mit `review_unverified` eine erstmalig nachträglich erstellte oder
gewechselte Bindung, die keine historische Auswertung autorisiert. Die zusätzlichen Ergebnisse ändern keine anderen Wertungen,
Prognosen, Messreihen oder Lernstände.

Das Attribut `dc_observed_hours` am Tages-MAE-Sensor und im Scoreboard
nennt den ersten und letzten geprüften Tag, die Zahl gemeinsamer vollständiger
Stunden `n`, die Sollzahl `expected` und die nach Stunden gewichtete
`mae_wh` in Wh DC. Für Ausgaben mit passender archivierter DC-Quellbindung
und übereinstimmendem Konfigurationsnachweis (`provenance.config_sha256`)
kommen `nrmse_pct`, die dafür tatsächlich verwendete Stundenzahl `nrmse_n`
und die zugehörige Leistung `nrmse_wp` hinzu. Die Berechnung verwendet die
ungerundeten Fehlerquadratsummen `squared_error_wh2` der Tagesberichte.
Bei geänderter Leistung oder fehlendem Nachweis bleiben andere Metriken
erhalten. Solche Tage zählen nicht zum aktuellen nRMSE. Ein gemessener
Fehler von null ist gültig. Die Kennzahl ändert weder die strenge
Tageswertung noch das Lernen.

**DC-Energie im Betriebsfenster.** `dc_operating_window` vergleicht pro
geschlossenem Ortstag die Energiesummen auf denselben vollständigen
Pflichtstunden aller gemessenen Module. In `by_date` ist `error_wh` die
Differenz der im Stundenbericht auf 0,001 Wh gerundeten DC-Energien
`forecast_paired_wh` minus `paired_wh`. Angebrochene Randstunden und
Schätzungen fehlen auf beiden Seiten. Es gelten die Quellen-, Zeit-, Wetter-
und Plausibilitätsprüfungen der DC-Stundenwertung. Die Auswertung liest die
vorhandenen Berichte und Ausgaben ohne zusätzliche Recorder-Abfrage.

Vor der Wiederverwendung müssen die RAW-Referenz, die ausgegebene korrigierte
Kurve und die Pflichtstundenmenge weiterhin belegt sein. Bei Teilanlagen
müssen die zur Summierung verwendeten Modulwerte beider Kurven einzeln
endlich und nicht negativ sein. Jede positive Standortstunde benötigt
Werte aller gemessenen Module. Der Vergleich prüft die Pflichtstunden auf
hinzugekommene und entfallene Stunden. Dazu enthalten die DC-Berichte in
`positive_meter_hours` die Stunden mit mindestens einem vollständig
gemessenen positiven Modulwert. Fehlt diese Angabe im Altbericht, müssen
Tageslicht und Prognose allein die gespeicherte Pflichtmenge erklären.

Die Zeitprüfung berücksichtigt auch nach einem Neustart den Beginn des
ersten positiven Fünfminutenintervalls aller Messkanäle
(`first_positive_interval` in UTC, ohne positive Messung `null`). Eine
Ausgabe nach diesem Zeitpunkt ist verspätet, auch wenn die erste vollständig
gemessene Produktionsstunde später beginnt. Ein Altbericht ohne dieses Feld
belegt die Rechtzeitigkeit nur für seine ursprüngliche Ausgabe. Bei einer
nachträglich belegten späteren Berechnung muss diese spätestens zum Beginn
des frühesten belegten Messintervalls abgeschlossen sein.
Bei ungeklärtem Zeitbezug entfällt die Wertung mit `unverified`.

Für `status: scored` sind mindestens drei vollständige gemeinsame Stunden
und mindestens 75 % aller Pflichtstunden nötig. Alle Pflichtstunden sind
belegt (`complete_hours`) oder ausschließlich die Ränder fehlen und die
Ruhezeiten sind auf allen Kanälen bestätigt (`sleep_consistent`).
Bei ungeklärten Rändern (`unverified_edges`) erscheint der Fehler separat
als `partial`. Ein belegter Meldeausfall innerhalb des Vergleichsfensters
sperrt auch diesen Teilvergleich, selbst wenn alle Fünfminutenwerte
vorliegen. Bei gemeinsamem Ausfallstatus eines Portpaars entscheiden die
Übergangszeiten des betroffenen Ports. Fehlen Zeitbelege für den gesamten
Ausfall, entfällt der Teilvergleich. Eine innere Lücke, ein unterschrittenes Abdeckungsminimum oder
ein fehlender Quellenbeleg führen ebenfalls zu `excluded` mit `exclusion`.

Das Fenster umfasst die letzten `window_days` abgeschlossenen Ortskalendertage
gemäß Scoreboard-Einstellung, höchstens 14. `by_date` enthält die Tage mit
archivierter Ausgabe. Nur gewertete Fenster zählen zu `days`, den Summen der
belegten und erwarteten Stunden `n` und `expected` sowie zum ersten und
letzten Datum `first` und `latest`. Für `mae_wh` und `bias_wh` zählt jeder
Fensterfehler einmal, absolut bzw. mit Vorzeichen. `days_behind` misst den
Abstand des jüngsten gewerteten Fensters zu gestern. Ab einem Tag Abstand
ist `stale` wahr. Ohne gewertete Fenster sind beide Fehlermaße, Bezugsdaten
und Alter einschließlich `stale` unbekannt. Die Auswertung ändert weder
strenge Tages- und Stundenwertung noch Drift, Trainingsdaten oder Lernstände.

Die Dashboard-Bewertung nennt den DC-nRMSE mit Stundenzahl und zeigt
bei Lücken für den zuletzt geprüften Tag einen Hinweis zur Nachprüfung
im Recorder oder mit `review_dc_day`. Zu den Messgrenzen passende
Wechselrichter-Ruhezeiten werden gesondert erläutert.

Die Zeitstempel im Diagnoseblock `dc_reviews` sind
UTC-Stunden- bzw. Intervallanfänge. Pro Tag stehen dort verglichene Energie,
Bias (Prognose minus Messung), belegte und fehlende Stunden sowie pro Modul
die Anzahl gültiger Messintervalle, ihre Grenzen und innere Lücken.
Bei verworfenen Auswertungen nennt `dc_review_exclusions` pro Datum den
Grund, etwa `late`, `production_collapse`, `dead_channel` oder
`frozen_channel`. Fehlt einer älteren Ausgabe aus den letzten 14 abgeschlossenen
Ortskalendertagen der historische Zuordnungsbeleg, erscheint
`unverified_binding` auch ohne gespeicherte Prüfung. Diese Tage zählen nicht
zum Stundenmittel.
`observed_wh` summiert alle vorhandenen plausiblen Fünfminutenmittel mit
5/60 h einschließlich angebrochener Stunden. Diese Beobachtung kann bei
Übergängen innerhalb eines Intervalls vom exakten Integral abweichen.

Nur bei konsistenten Schlafgrenzen auf allen Messkanälen und fehlenden
Pflichtstunden ohne innere Lücke wird diese Summe zusätzlich als
`estimated_day_wh` mit `estimated_day_error_wh` gegen die vollständige
DC-Tagesprognose ausgewiesen. Diese Schätzung unterstellt vernachlässigbare
unbeobachtete Randenergie. Es entstehen keine synthetischen Messpunkte.
Die Prüfung wird im regulären Nachholfenster erneut ausgeführt, da der
Folgetag den Zählerbeleg erst nach dem Aufwachen liefern kann. Der separate
Store-Abschnitt `dc_reviews` enthält maximal 14 datumsbezogene Berichte
und nutzt die gebündelte Speicherung. Ältere Speicherstände bleiben lesbar.

Die Admin-Aktion `review_dc_day` erfordert ein geschlossenes lokales Datum
`date` im Format JJJJ-MM-TT, optional `entry_id`. Sie liefert unter
`result` eine neu berechnete Prüfung dieses einen Tages, einschließlich
`shadow_phases` bei geeigneter Archivlage, ohne irgendeine Speicherung.
Die Prüfung läuft je Anlage exklusiv zum Nachtjob und kontrolliert
verspätete Ausgaben nach dem Lesen der Portverläufe erneut.
Neue Ausgaben binden die DC-Quellen per Hash. Für ältere Ausgaben muss
die damalige Messzuordnung noch belegt sein. Fehlende Statistik-, Zeit-,
Wetter- oder Zuordnungsbelege führen zu einem Status statt eines erfundenen
Ertrags. Das Nachlesen verlängert die Aufbewahrung im Recorder nicht.

**Hoymiles-Randphasen.** Die Diagnose liefert je konfiguriertem Modul
`status`, `start_status` und `end_status`. Sie verwendet Registry-Bindungen
zweier eindeutig zugeordneter Hoymiles-Ports am selben Gerät und Config-Entry.
Leistungssensoren, Fehlercodes und Tages-/Gesamtzähler werden anhand ihrer
Registry-Identität zusammengeführt. Der Recorder liefert die Zustände für
alle erkannten Paare gebündelt. Die Auswertung nutzt die Grenzen des lokalen
Kalendertags und prüft Zählerstände vom Vortag bis zum Aufwachen am Folgetag.

`status: sleep_consistent` bedeutet, dass beide Partner im Abstand von
höchstens zwei Sekunden gemeinsam verfügbar bzw. unverfügbar wurden, in
den ersten und letzten Leistungszuständen und Fünfminuten-Buckets höchstens
1 W DC zeigten und beim Aufwachen steigenden bzw. beim Einschlafen fallenden
geometrischen Sonnenstand im Bereich ±4° hatten. Die lückenlosen gültigen
Fünfminutenwerte, der Fehlercode 0 und die je Port miteinander vereinbaren
Tages- und Gesamtzähler bestätigen das Muster. Ein gemeinsamer
Wiederanlauf von höchstens einer Minute in den ersten fünf Minuten kann
dazugehören, wenn die Zähler dieselbe Unterbrechung vor dem ersten Zuwachs
belegen. Start- und Endstatus beschreiben die einzelnen Übergänge. Bei
widersprüchlichen oder fehlenden Belegen weist der Gesamtstatus auf die
fehlende Bestätigung hin. Bestätigte Zählerstände sind separat als
`counter_wh` mit `counter_basis: hoymiles_firmware_ac_estimate` verfügbar.
Die Zeitfelder `first_power_at`, `last_power_at`, `unavailable_at` und die
optionale Liste `internal_transitions` geben die beobachteten Recorder-Zeiten
pro Port in UTC wieder.

Die Diagnose lässt fehlende DC-Werte unbekannt und bewahrt die gemessenen
Randintervalle. Die Bewertung beschreibt die Verfügbarkeit in Home Assistant.
Ein in beiden Ports übereinstimmendes Schlafmuster lässt Kommunikationsfehler
während nicht beobachteter Zeiträume offen.

**Passiver Parallelvergleich für M4 und M8.** Bei aktivem Scoreboard
und beiden gebundenen DC-Messkanälen legt der Nachtjob zusätzlich den
Versuch `m48-beam5-v1` im bestehenden 90-Tage-Archiv an. Er gilt nur für
Ebenen M4 und M8 mit je 430 Wp, 205° Azimut, 60° bzw. 65° Neigung und
passender konstanter Teilstufe (ca. 41 bzw. 42 %) vor der undurchlässigen
Wand bei 195° (siehe `shadow_trial.matches_site`). Keine manuelle
Umschaltung, keine Rückwirkung auf Sensorprognosen, Steuerung, Lernzustand,
Drift, reguläre Wertung oder Wechselrichterkalibrierung.

Zuerst wird die veröffentlichte Prognose gespeichert. Ein zweiter Rechenlauf
im Executor verwendet Standort, Wetterintervalle, Bezugszeit, eingefrorene
Lernfunktionen und Wechselrichtergrenzen derselben Generation. Keine zweite
Wetterabfrage. Für M4 und M8 mittelt er den statischen Direkt- und
Zirkumsolardurchlass an den fünf Dreiminutenmitten jeder Viertelstunde.
Bei M8 fällt im bereits abgeschatteten Profil der Durchlass von 192,5°
bis 194,7° linear auf null und bleibt bis zur Wand gesperrt. Freie Sicht
oberhalb des Profils bleibt frei. Die Shademap erhält den gemittelten
Prior am bisherigen Viertelstundenmittelpunkt. Temperatur und gemeinsame
Wechselrichtergrenzen werden mit allen Ebenen neu berechnet. Die
Mittagsverschattung von M4 im Winter bleibt unverändert.

Nur vollständige lokale Tage mit ganzstündigen UTC-Grenzen und verwertbaren
Viertelstunden sind zulässig. In Mitteleuropa sind das je nach Zeitumstellung
23, 24 oder 25 Stunden. Keine Ergänzung historischer
Ausgaben mit späteren Lernständen. Der Kandidat hat eine eigene Fertigstellungszeit.
Die Zeitprüfung aus §15.2 gilt für beide Kurven. Bestätigte Verspätung des
Kandidaten bleibt auch nach einer Messwertrevision gesperrt. Ein Fehler im
Zusatzlauf verwirft keine reguläre Prognose.

Nach dem Tageswechsel nutzt die Auswertung die verifizierten DC-Messungen.
Sie fordert identische Konfiguration, Zeitzone und Messbindungen. Kollapstage
bleiben ausgeschlossen. Nur gemeinsame Stunden mit beiden Messungen und
beiden Prognosevarianten je Modul zählen. Messlücken werden nie mit Nullen
gefüllt. Der Archiveintrag enthält je Zieltag und Auswertungsblock nur die
Anzahl gewerteter Stichproben und die Summe der absoluten Fehler je
Prognosevariante. Die DC-Stundenmessungen bleiben im 14-Tage-Ring (§16.2).
Im Nachholfenster ersetzt eine Neuauswertung die bisherigen Summen und
Anzahlen des Zieltags.

Der HA-Diagnosedownload enthält nach der ersten passenden Archivierung
`shadow_trial` mit Modell, DC-Basis, `archived_days`, `latest_archive`,
`paired_days` und `latest_paired_date`. `hourly` vergleicht M4 und M8
einzeln, `pair_hourly_10_14` die Stundensummen beider Module von 10 bis
14 Uhr Ortszeit. `pair_production_day` vergleicht je Tag die Summen über
gemeinsam belegte Produktionsstunden. Das erfordert vollständige Abdeckung
aller geometrischen Tageslichtstunden sowie jeder Stunde mit positiver
Messung oder Modellenergie eines der beiden Module. Es ist keine
24-Stunden-Zählerbilanz. Je Block kennzeichnet `n` die Anzahl Stunden bzw.
Tage. `production_mae_wh` und `candidate_mae_wh` teilen die jeweilige
Fehlersumme über alle gewerteten Tage durch `n` und ergeben mittlere
absolute Fehler in Wh DC. Bei fehlenden Paaren sind beide Werte `null`.

`shadow_trial.hourly_by_weather` trennt gemeinsame DC-Stunden je Modul
nach archivierter Wetterklasse. Stunden mit Zellwechsel, einem Wechsel der
Wetterlage innerhalb derselben Klasse (§8), unbekannter Klasse oder ausschließlich
Nullwerten entfallen. Die Fehler werden über die Zahl der gültigen Stunden
gewichtet. Ein Wetterlagenwechsel lässt den gemeinsamen Stundenvergleich
ohne Wettergliederung und die Zuordnung in `correction_by_weather` unberührt.

**Viertelstundenvergleich an der Wand.** Neue Archive von `m48-beam5-v1`
speichern im selben Ausgabeschritt die korrigierten DC-Viertelstunden beider
Modelle für M4 und M8 in Wh. Die produktive Reihe stammt direkt aus der
bereits veröffentlichten Generation, die Kandidatenreihe aus demselben Lauf
wie die Kandidatenstunden. Der Ausgabestand, der Konfigurations- und
Messbindungsnachweis sowie die UTC-Intervallstarts sind an das Archiv
gebunden. Alte Ausgaben ohne diese Reihen können für den Phasenvergleich
nicht verwendet werden. Die Stunden-, Tages- und Zählervergleiche behalten
ihre eigene Grundlage.

Der Phasenplan `m48-wall-az-v1` verwendet den Sonnenstand in der Mitte
jeder Viertelstunde bei Sonnenhöhe über 0°. Das gemeinsame Azimutfenster
reicht von einschließlich 170° bis ausschließlich 210°. Die Vorphase endet
am frühesten Startknoten der Teilstufe von M4 und M8, die Teilphase endet
bei 192,5°, und der Wandübergang endet bei 195°. Ab 195° gehören zum
Abschnitt volle Abschattung nur Mittelpunkte, an denen das statische
Horizontprofil beide Module für Direktlicht sperrt. Die Phasennamen
beschreiben den geometrischen Plan. Das Verfahren schätzt keinen
beobachteten Schattenbeginn und lässt eine Viertelstunde ungeteilt.

Nach Ende des lokalen Tages zählt ein geplantes Intervall bei nachgewiesen
rechtzeitiger Ausgabe und unveränderter Messbindung nur, wenn für jedes
Modul die drei zugehörigen fünfminütigen Recorder-Statistiken vollständig
und gültig sind. Ihre Mittelwerte werden mit jeweils 5/60 h in DC-Energie
umgerechnet. Einzelne fehlende oder ungültige Werte schließen die ganze
Viertelstunde aus. Positive Fünfminutenwerte mit Intervallbeginn vor dem
späteren Ausgabezeitpunkt können eine Phasenwertung dauerhaft sperren.
Die Phasenwertung erfordert kein gewertetes Tagespaar. Bekannte
Kollapstage werden ausgeschlossen.

`shadow_trial.wall_phases` in der Diagnose zeigt die geplanten,
geprüften und gemeinsamen Viertelstunden je Phase. Je Ausgabestand
erscheinen MAE und Bias in Wh DC über die gemeinsamen Intervalle getrennt
für M4, M8 und die Summe beider Module. Für die Summe wird erst je Intervall
der Fehler beider Module addiert und dann sein Betrag gebildet. Bei null
gültigen Paaren erscheinen die Fehlermittel als `null`. Negative
Biaswerte bedeuten Unterprognose. Der Tagesnachweis zeigt den effektiven
Ausgabezeitpunkt, die Ausgabezeitzone, die ersten und letzten geplanten
UTC-Intervalle sowie fehlende oder ungültige Abschnitte je Modul oder auf
beiden Modulen. Es werden nur die Fehler-Summen und Abdeckungszahlen
gespeichert. Nachprüfungen im Nachtlauf ersetzen die Phasenbelege für
denselben Tag, wenn kompatible Messdaten bereitstehen.

Die optionale Modulantwort von `get_issued_forecast` zeigt
`shadow_trial.quarter_hourly_wh` mit Ausgabestand, UTC-Viertelstunden
sowie dem bei Ausgabe festgelegten Plan `phase_by_slot`. Interne
Messbindungshashes sind privat.

**Betriebsfenster von M4 und M8.** Der Parallelvergleich betrachtet
zusätzlich alle gemeinsam belegten Viertelstunden des abgeschlossenen
lokalen Tages ab dem späteren Ausgabezeitpunkt beider Modelle. Dafür
müssen für denselben UTC-Viertelstundenstart die archivierten Werte beider
Modelle und je drei gültige Fünfminutenwerte von M4 und M8 vorliegen. Die
Wertung gilt auch außerhalb des Azimutfensters. Unvollständige oder fehlende
Intervalle liefern keine gemessene oder modellierte Energie für den
Vergleich.

`wall_phases.days[datum].operating_window` zeigt den zeitlichen Rahmen,
die Zahl der möglichen und der belegten Viertelstunden, ihre UTC-Starts
(`matched_slots_utc`), abgedeckte Energien (`energy_wh`) und mittlere
Fehler (`mae_and_bias_wh`). Energien und Fehler sind je Modul und für
ihre Summe in Wh DC angegeben. Alle Werte beruhen auf denselben belegten
Intervallen. Leere Vergleiche liefern `null` für Energien und mittlere
Fehler. `wall_phases.operating_window_by_integration_version` summiert
die Energien über die gewerteten Intervalle des jeweiligen Ausgabestands
und gewichtet die mittleren Fehler mit der Zahl der belegten Viertelstunden.

Ein positiver, gültiger Fünfminutenwert eines gebundenen DC-Kanals mit
Intervallbeginn vor dem späteren Ausgabezeitpunkt sperrt den
Viertelstundenvergleich dauerhaft, auch wenn zu diesem Zeitpunkt keine
vollständige Messstunde verfügbar ist. Ein bestätigter Kollaps zieht die
Viertelstundenwertung zurück. Erst ein neuer, ausreichend belegter
Messtag gemäß §9.8 ohne Produktionseinbruch hebt diese Sperre auf.
Eine neue kompatible Nachtabfrage ersetzt die Belege bei vollständiger
Abdeckung aller zuvor gewerteten Viertelstunden. Bei abgelaufener
Recorder-Historie bleiben die Belege erhalten. Enthält eine zuvor gewertete
Viertelstunde jetzt ausdrücklich ungültige oder doppelte Messungen, wird
die Wertung aus den aktuell gültigen gemeinsamen Intervallen neu gebildet.
Die lesende historische Nachprüfung zeigt die aktuell verfügbaren Intervalle.

**Separater Wechselrichtervergleich.** Bei aktivem Scoreboard und eindeutig
zugeordneten Hoymiles-WiFi-Ports zeigt `inverter_counter_comparison` die
Basis `hoymiles_firmware_ac_estimate`. Die Portzähler folgen einer
AC-Näherung der Firmware. Ausschließlich für diesen Vergleich werden die
beiden DC-Tagesprognosen mit 0,9472 multipliziert. Dies ist eine
gerätespezifische Näherung. Die DC-Messungen und der unabhängige
AC-Anlagenzähler behalten ihre eigene Basis.

Im Diagnosefeld `recent_days` vergleicht jeder Modulbericht die beobachtete DC-Energie mit dem verifizierten Zähler. Die Messspanne muss vom letzten Nullstand vor dem ersten Anstieg bis einschließlich des letzten Anstiegs reichen. Bei Innenlücken erscheint nur deren Anzahl `internal_missing_samples`. Ohne Innenlücken folgen `observed_dc_minus_counter_wh` und `counter_to_observed_dc` (bei null DC unbekannt). Die Differenz ist kein Wirkungsgradbeleg. Außerhalb der Messspanne werden keine Nullen ergänzt.

Die neuen Messpfade für Tagesprojektion und Moduldiagnose prüfen die
Leistungsdimension der Recorder-Metadaten vor der Umrechnung in Watt.
Die Abfrage selektiert nur die Statistik-IDs. Erst lokal werden arithmetische
Mittelwerte und kompatible Leistungseinheiten ausgewählt.
Der Projektionssensor (Attribut `status`) und die Diagnose
(`day_projection_status`) unterscheiden eine verfügbare Projektion
(`available`) von fehlender Konfiguration, ungeeignetem Wetterstatus,
fehlenden, lückenhaften oder veralteten Messungen, Quellenwechsel,
Recorder-Fehlern bzw. Timeout und fehlgeschlagener Projektion. Ein frischer
Wetterabruf allein bestätigt keine erfolgreiche Messung. Nach fehlgeschlagener
Prognoseaktualisierung ist der Diagnosewert `null`.

Die Registry muss Leistung, Tages- und Gesamtzähler demselben Port, Gerät
und Eintrag mit den passenden Einheiten zuordnen. Zähleränderungen müssen
monoton sein und mit den Gesamtzählerdifferenzen übereinstimmen. Der letzte
Stand des Vortags und der erste Stand des Folgetags sichern die Tagesgrenzen.
Deshalb kann eine Wertung erst nach dem Aufwachen im Nachholfenster vorliegen.
Ein einzelner synchroner Aussetzer beider Zähler innerhalb der ersten fünf
Minuten nach dem Aufwachen ist zulässig, wenn der Tageszähler beidseits
null und der Gesamtstand unverändert ist. Fehlende neue Daten allein
löschen eine bereits bestätigte Wertung nicht.
`daily` enthält je M4 und M8 Anzahl, MAE und Bias in Wh (Prognose minus
Zähler) für beide Varianten. Nur bei belegter Quellenbindung zur Ausgabe
und zulässiger Chronologie speichert der 90-Tage-Ring die Tagesfehler.
`recent_days` zeigt im RAM für die letzten Nachholtage die Module in
Konfigurationsreihenfolge, die verfügbaren Fünfminutenanteile und den
Prüfstatus der Zähler. Fehlende Randstunden werden nie als gemessene Nullen
in den DC-Stundenvergleich übernommen.
Fällt nur die zusätzliche Leistungsstatistik aus, bleiben belegte
Zählerwertungen gültig. Die Diagnose `counter_checks` enthält im RAM je
Tag des letzten Nachtlaufs den Prüfstatus (`checked`, `unproven_day`,
`not_assessed`, `power_error` oder `comparison_error`). Maßgeblich für
die einzelnen Module bleiben die jeweiligen Nachweise.
Nach den drei regulären Tagen werden zusätzlich für den vierten bis
neunten zurückliegenden Ortstag fehlende M4/M8-Wertungen geprüft, sofern
Ausgabe, Konfiguration, Zeitfolge und jeweilige Zählerbindung passen.
Nur tatsächlich versuchte ältere Nachweise erscheinen im Prüfstatus.
Hierfür liest die Integration nur die benötigten Zählerpaare, ohne
erneutes Training, AC-Scoring oder Kalibrierung. Fehlende Randdaten
nach Recorder-Bereinigung lassen den Tag offen.

**AC-Messwege und Nachprüfung.** Die Aktion `review_ac_day` liest die Fünfminutenstatistik eines abgeschlossenen Ortstags auf Anfrage. Der Tagesfehler in Wh ist die archivierte AC-Prognose abzüglich der vorzeichenrichtigen Anlagenmessung. Es gelten die Zeit-, Vorab- und Vollständigkeitsregeln des AC-Tagesvergleichs einschließlich der Dunkelheitsprüfung. Veraltete oder fehlende Kurzzeitstatistiken lassen sich durch Stundenwerte allein nicht bestätigen. Bei gültiger Prognose zeigt `hourly` die Stundenpaare in Wh mit UTC-Schlüsseln und unbekannten Werten bei Lücken. Die Felder `expected_hours` und `meter.complete_hours` zeigen den Umfang. Ein gespeicherter AC-Score bleibt unter `stored_score` von der Nachprüfung getrennt. Auch ein pausiertes Scoreboard erlaubt die ausdrückliche Nachprüfung.

Der private Archivschlüssel `inverter_ac_source` bindet bei konfigurierten Wechselrichtersensoren die konkrete Zuordnung an den Eintrag, die Gruppenmitglieder und alle damaligen Module einschließlich ungruppierter Module. Quelle und Vorzeichen des Anlagenzählers sowie DC-Messbindung und Modellfingerprint werden separat geprüft. Eine neue Zusatzquelle lässt bisherige AC-Tageswertungen unberührt. Unbelegte oder geänderte Quellen sperren den jeweils betroffenen Vergleich.

`inverters.groups` stellt je Gruppe die gemeldete AC-Energie der DC-Energie sämtlicher zugeordneter Ports gegenüber. `inverters.paths` vergleicht Anlagen-AC und Summe der Wechselrichter-AC nur bei Zuordnung aller Module und Messung aller Gruppen. Die Messwegdifferenz `site_minus_inverter_wh` ist Anlagen-AC minus Wechselrichter-AC. `with_dc` beschränkt beide AC-Messwege zusätzlich auf gemeinsame vollständige DC-Messung und zeigt beide Quotienten der Energiesummen bei positivem Nenner. Die Quotienten beschreiben die gemeldeten Messwerte und sind keine Kalibrierparameter.

Je Vergleich zählen ausschließlich gemeinsam belegte Fünfminutenintervalle mit Sonnenhöhe über −7° in der Mitte. Ungültige Messwerte, fehlende Ränder und innere Lücken werden getrennt gezählt. Anhaltende scheinbare AC-Erzeugung im Dunkeln sperrt den betroffenen Weg für den Tag. Der optionale DC-Randnachweis `sleep_consistent` ist ein Hinweis auf Gerätebetrieb und ersetzt keine Messung. Die vollständige AC-Tagesprüfung bleibt vom kleineren gemeinsamen Fenster unabhängig.

**Vorlauf der DC-Prognose.** Bei aktivem Scoreboard und eindeutig gemessenen
Modulen gilt als Tagesplan jede vollständige UTC-Viertelstunde des Ortstags
mit positiver Sonnenhöhe in der Intervallmitte. Maßgeblich ist die letzte
Wetterprüfung nach Aufbau der Tagesprojektion. Der Vorlauf zwischen echter
Ausgabe und Zielbeginn liegt in [L, L + 15) Minuten für L aus 15, 30, 60,
120, 360 und 1.440. Je Zeitfenster zählt die jüngste frische Ausgabe mit
gültigem Wetter. Zeitumstellungen verändern den lokalen Tagesumfang. Wechsel
von Software, Modellvertrag, Konfigurationsserie, Messbindung oder Zeitzone
ergeben keine Mischserie im bereits begonnenen Zieltag. Die Nachprüfung
vergleicht zusätzlich die Prüfsumme der Leistungsgrenzen je Modul mit dem
Stand zur Ausgabezeit. Geänderte Grenzen erlauben keine neue Bewertung
und lassen vorhandene Messbelege erhalten.

Je Ziel werden Rohwert, langsame Prognose und veröffentlichter Wert als
DC-Energie in Wh festgehalten. Dazu kommen Wetterkomponenten, Temperatur,
Wetterklasse und Wetterlage, Wetterzeit, Ausgabestempel, Intraday-Faktor
und Prüfsummen für Wetter und Lernstand. Das optionale robuste und das
leistungsgewichtete Panelverhältnis stammen aus derselben Modulmenge. Sie
müssen bei Ausgabe vorliegen und dürfen höchstens 90 Sekunden alt sein.

Die nächtliche Prüfung verwendet die ohnehin gelesenen Fünfminutenwerte,
auch ohne archivierte Nachtkurve. Nur drei eindeutige gültige Intervalle
jedes gebundenen Moduls ergeben einen Messwert. Abgelaufene Statistik
löscht keine gültige Beobachtung. Nachgewiesene Dubletten oder ungültige
Werte entziehen dem betroffenen Intervall seine Wertung. Ein eingefrorener
oder anhaltend unplausibler Kanal sperrt die Messung des ganzen Tages. Ausfall, Schlaf und bestätigter Produktionseinbruch ergeben keine
synthetische Null. Je Vorlauf werden erfasste und gepaarte Viertelstunden,
Anteil der Paare am Plan der erfassten Tage, MAE und Bias in Wh und WAPE in
Prozent ausgegeben. Zusätzlich erscheinen die Fehler nach prognostizierter
Wetterlage und auf der Schnittmenge aller sechs Vorläufe (`common_targets`).
Die Differenzen zwischen Prognosestufen erlauben keine kausale Zuordnung
des Fehlers zu Wetter oder Modell. Prognose, Wertung und Training bleiben
unverändert.

### §15.5 Sensorik

<a id="req-dia-0029"></a>
**REQ-DIA-0029** · Die Fehleranzeigen trennen jüngste Wertung und letzte Prüfung, kennzeichnen Rückstand und dünne Wetterklassen und lassen fehlende Werte offen.

[REQ-DIA-0020](requirements/DIA.md#req-dia-0020) [REQ-DIA-0021](requirements/DIA.md#req-dia-0021) [REQ-DIA-0022](requirements/DIA.md#req-dia-0022) [REQ-EVA-0026](requirements/EVA.md#req-eva-0026)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0020 · Unpräfixierte DC-MAE-Sensoren**

Die beiden DC-Scoreboard-Sensoren müssen den Tages-kWh-MAE und den Tageslicht-Stunden-MAE unter ihren unpräfixierten Objekt-IDs ausgeben.

**Abnahme** Entitäten mit den Schlüsseln daily_kwh_mae und hourly_mae geben unterschiedliche Energiefehler aus und bleiben ohne gewertete Tage unbekannt. (UC-0013)

**REQ-DIA-0021 · Alter gewerteter DC-Tage**

Die DC-Sensoren und Diagnose müssen die Frische der Tages- und Stundenwertung gegenüber dem jüngsten abgeschlossenen Ortstag separat markieren.

**Abnahme** Der letzte Tageswert bleibt bei einem Tag Rückstand sichtbar und erhält stale true, während die Stundenwertung ihre eigene beitragende Datumsgrenze ausweist. (UC-0013)

**REQ-DIA-0022 · Letzte Tagesentscheidung**

Die Diagnose und der Tages-MAE-Sensor müssen die jüngste geprüfte Tagesentscheidung mit Ergebnis, Ursache und belegten fehlenden UTC-Stunden veröffentlichen.

**Abnahme** Der erneute Prüflauf desselben Tags ersetzt dessen Entscheidung und eine spätere Prüfung eines älteren Tags lässt die jüngste Entscheidung unverändert. (UC-0013)

**REQ-EVA-0026 · Rückblickende AC-Referenzen**

Der AC-Score muss Modell und Mittel der unmittelbar vorausgehenden ein bzw. drei Kalendertage für dieselben Zieltage paarweise vergleichen.

**Abnahme** Bei einer Lücke im Dreitagesvorlauf fehlt das betreffende Referenzpaar und eine Ausgabe mit null Paaren liefert unbekannte Fehler statt null Wh. (UC-0013)

</details>

Die ausgelieferten Objekt-IDs sind **unpräfixiert**, weil der Geräte-Slug bereits
`balcony_solar_forecast` trägt und das Präfix einen `…_forecast_*`-Stutter
erzeugte:

- `daily_kwh_mae` (Primärmetrik),
- `hourly_mae` (Wh je Tageslichtstunde, Zweitmetrik).

Die internen DATA-Keys der Scoreboard-Summary behalten dagegen ihre
`engine_*`-Form. Strata mit weniger als `SCOREBOARD_STRATUM_MIN_N` gewerteten
Tagen tragen `low_n: true` — auf einer so dünnen Basis sind die Werte nicht
aussagekräftig (ein einzelner Tag erzeugte absurde Werte). Dazu eine
**Diagnose-Aufschlüsselung je Wetterstratum** im Diagnose-Dump.

Der Tages-kWh-MAE-Sensor und die Diagnose zeigen für die DC-Wertung
`basis: DC`, `scored_days` und `oldest_scored_date`. Die 14 Wertungen können
sich über mehr als 14 Kalendertage verteilen.
Beide DC-MAE-Sensoren zeigen getrennt das jüngste beitragende Datum
(`latest`), den Rückstand gegenüber dem letzten abgeschlossenen Ortstag
(`days_behind`) und ab einem Tag Rückstand `stale: true`. Ohne Wertung
sind alle drei Angaben `null`. Die Diagnose führt sie unter
`dc_freshness.daily` und `dc_freshness.hourly`. Historische Fehlerwerte
bleiben sichtbar. Für den DC-Bericht gelten nur gültige ISO-Tagesdaten
im aktuellen Wertungsfenster, auch unmittelbar nach dessen Verkleinerung. Bei aktiver AC-Auswertung
enthält `ac_daily` für die aktuell gebundene Messquelle Anzahl, ältestes und
jüngstes Wertungsdatum, `mae_wh` und `bias_wh` (Prognose minus Messung).
`prior_1d` und `prior_3d` vergleichen jeweils auf denselben Zieltagen das
Modell und den Mittelwert der unmittelbar vorausgehenden ein bzw. drei
Kalendertage. Jede Lücke unterbricht die Folge. Die Angaben
`paired_days`, `model_mae_wh` und `reference_mae_wh` sind rückblickend.
Sie belegen nicht, wann die Vortagsmessung im Recorder verfügbar war.
Ohne Paare bleiben die Fehlerwerte `null`.

Das Attribut `newest_scored_date` am Tages-kWh-MAE-Sensor und im
Diagnoseblock `scoreboard` zeigt den jüngsten lokalen Zieltag im Wertungsring
(ISO-Datum), bei leerem Ring `null`. Beide Ausgaben zeigen unter
`last_checked_day` außerdem den jüngsten vom Nachtjob bearbeiteten Zieltag
(`date`) samt `outcome`, `reason` und `missing_hours`:

- `scored`: Der Tag wurde gewertet oder seine Wertung beim erneuten Prüfen
  bestätigt. `reason` ist `null`.
- `retained`: Eine vorhandene Wertung bleibt im Ring. `reason` benennt die
  Bedingung, die eine erneute Wertung verhindert hat (z. B. geänderte
  Messentitätsbindung).
- `excluded`: Für den Tag ist keine Wertung im Ring. `reason` benennt die
  ausschlaggebende Bedingung (z. B. fehlende Wetterbelege, fehlende Ist-Stunden
  oder bestätigte zu späte Ausgabe).

`missing_hours` listet die am jeweiligen Abbruch festgestellten UTC-Stunden
in ISO-Schreibweise, etwa beim Wetterlückentest, bei unvollständigen
Stundenpaaren oder für den Messkanal, an dessen Recorder-Abdeckung die Prüfung
scheitert. Ist am Abbruch keine konkrete Stundenliste belegt, ist der Wert
`null`. Der Nachtjob ersetzt das Ergebnis beim erneuten Prüfen desselben
Zieltags. Das Nachholen älterer Tage lässt den Status des jüngeren Zieltags
stehen. Der Status bleibt beim Neustart erhalten. Ein Alt-Store ohne diese
Angabe meldet `last_checked_day: null`, bis ein Zieltag geprüft wurde.
Der Status wird direkt nach dem Nachtlauf im bestehenden Coordinator-Payload
veröffentlicht und als Sensorattribut vom HA-Recorder ausgenommen.

## §16 Persistenz: Store-Schema, Ringe und Schreibsemantik

<a id="req-sto-0019"></a>
**REQ-STO-0019** · Ein Store je Anlage hält begrenzte Archive und Lernstände, migriert additiv und bestätigt kritische Schreibvorgänge.

[REQ-STO-0005](requirements/STO.md#req-sto-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-STO-0005 · Store je Anlage**

Die Integration muss persistierte Zustände je Config-Entry isoliert speichern.

**Abnahme** Zwei Entry-IDs erzeugen getrennte Speicherobjekte und das Entfernen eines Entries lässt die Store-Datei des anderen bestehen. (UC-0015)

</details>

### §16.1 Schema und Migrationsinvariante

<a id="req-sto-0020"></a>
**REQ-STO-0020** · Bei äußerer Store-Version 1 übernimmt das innere v3-Schema gültige v2-Lerner und ergänzt fehlende Bereiche mit neutralen Werten.

[REQ-STO-0006](requirements/STO.md#req-sto-0006) [REQ-STO-0010](requirements/STO.md#req-sto-0010) [REQ-STO-0039](requirements/STO.md#req-sto-0039) [REQ-STO-0040](requirements/STO.md#req-sto-0040) [REQ-STO-0042](requirements/STO.md#req-sto-0042) [REQ-STO-0043](requirements/STO.md#req-sto-0043) [REQ-STO-0045](requirements/STO.md#req-sto-0045)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-STO-0006 · Additive Store-Migration**

Die äußere HA-Store-Version muss 1 bleiben und die innere v2-zu-v3-Migration muss vorhandene Schlüssel unverändert durchreichen.

**Abnahme** Ein v2-Store behält nach der Migration sämtliche bisherigen Werte byte-identisch und neue Standardbereiche sind leer. (UC-0015)

**REQ-STO-0010 · Künftige Store-Schemata**

Unbekannte innere Schemaversionen müssen mit Warnung verworfen werden.

**Abnahme** Ein Store mit einer expliziten zukünftigen inneren Versionsnummer wird nicht als v3 behandelt und erzeugt eine Warnung. (UC-0015)

**REQ-STO-0039 · Ablesbare Archivdaten**

Der Store muss das aktive Schema und die sortierten vorhandenen Datumsschlüssel des Stundenmessarchivs bereitstellen.

**Abnahme** Ein neuer Store meldet das aktuelle Schema und nach Eintrag zweier Tage beide Datumsschlüssel in aufsteigender Reihenfolge. (UC-0015)

**REQ-STO-0040 · Kein Migrationsschreiben für aktuelles Schema**

Ein bereits im aktuellen inneren Schema gespeicherter Zustand darf allein durch den Ladevorgang keine erneute Speicherung auslösen.

**Abnahme** Ein aktueller Store mit vorhandener Bias- und Shademap-Evidenz wird ohne verzögerte Speicherung geladen. (UC-0015)

**REQ-STO-0042 · Verlustfreie Wertungsobjekte im Store**

Der Store muss eine gültige DC-Tageswertung mit ihren Mess- und Prognosewerten erhalten.

**Abnahme** Eine gespeicherte Wertung von 9 kWh gemessen und 10 kWh prognostiziert liefert nach dem Lesen dieselben Werte. (UC-0015)

**REQ-STO-0043 · Lesbarer Modellfingerprint im Store**

Der Store muss einen gültigen Modellfingerprint erhalten und eine leere oder ungeeignete Kennung als fehlend behandeln.

**Abnahme** Ein gültiger String übersteht Validierung und Getter-Roundtrip, eine fehlende oder beschädigte Kennung wird zu None. (UC-0015)

**REQ-STO-0045 · Erhalt der Eta-Kalibrierung**

Der Store muss gültige Eta-Schätzung und Probenzahl bei der Validierung und beim Laden erhalten.

**Abnahme** Ein gespeicherter gültiger Eta-Wert und 37 Proben erscheinen unverändert im geladenen Zustand. (UC-0015)

</details>

Ein HA-`Store` je Config-Entry. Die **äußere** Store-Hülle (`STORAGE_VERSION`)
ist auf **1 gepinnt** und wird nie angehoben; migriert wird ausschließlich das
**innere** Schema (aktuell **v3**, additiv über v2).

**Migrationsinvariante (kritisch): kein Lernzustand wird je verworfen oder
zurückgesetzt.** Jeder v2-Schlüssel wird **byte-treu** durchgereicht; die neuen
v3-Sektionen (`quantile_state`, `scoreboard_state`, `comparison_ring`) werden
leer default-injiziert. Eine Migration, die irgendeinen Lernzustand verwirft, ist
ein kritischer Fehler. Der `comparison_ring` ist seit der Entfernung der externen
Vergleichsprognosen ein **Legacy-Schlüssel**: Die fachliche Auswertung
liest und ergänzt ihn nicht mehr. Beim Laden prüft `_store_state._coerce_comparison_ring`
die Einträge und begrenzt den Bestand auf die Ringtiefe.

**Dasselbe Muster für additive Erweiterungen innerhalb von v3** (etwa
`inverter_cal_state` §9.6, `config_fingerprint` §7.7, `learning_health` §10):
`_empty_state()` injiziert den neutralen Wert, der gemeinsame Ladepfad liest
einen Store **ohne** den Schlüssel auf denselben neutralen Wert, und jede andere
Sektion bleibt byte-treu. Ein bestehender v3-Store lädt damit unverändert.

`learning_health` hält `{discard_streak, last_discard_reason,
last_discard_modules, last_discard_day, last_accepted_day}` sowie die
η-Wächter-Strähne `{eta_oob_streak, eta_oob_last_day, eta_oob_last_median}`
(§10).

Unbekannte oder zukünftige Schemaversionen werden mit einer Warnung verworfen
statt geraten.

### §16.2 Ringe und ihre Verträge

<a id="req-sto-0021"></a>
**REQ-STO-0021** · Begrenzte Ringe halten die ursprüngliche RAW-, Slow-only-, korrigierte DC- und AC-Ausgabe samt Herkunft sowie Messungen und Rücksetzpunkte getrennt fest.

[REQ-STO-0007](requirements/STO.md#req-sto-0007) [REQ-STO-0011](requirements/STO.md#req-sto-0011) [REQ-STO-0012](requirements/STO.md#req-sto-0012) [REQ-STO-0013](requirements/STO.md#req-sto-0013) [REQ-STO-0014](requirements/STO.md#req-sto-0014) [REQ-STO-0025](requirements/STO.md#req-sto-0025) [REQ-STO-0026](requirements/STO.md#req-sto-0026) [REQ-STO-0027](requirements/STO.md#req-sto-0027) [REQ-STO-0028](requirements/STO.md#req-sto-0028) [REQ-STO-0032](requirements/STO.md#req-sto-0032) [REQ-STO-0033](requirements/STO.md#req-sto-0033) [REQ-STO-0034](requirements/STO.md#req-sto-0034) [REQ-STO-0038](requirements/STO.md#req-sto-0038) [REQ-STO-0047](requirements/STO.md#req-sto-0047)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-STO-0007 · Eingefrorene Ausgabekurven**

Das Issued-Archiv muss ausgegebene DC- und AC-Kurven aus derselben veröffentlichten Generation mit getrennten Rechen-, Ausgabe- und Archivzeitpunkten speichern.

**Abnahme** Ein Wetterabruf zwischen Ausgabe und Archivierung ändert die gespeicherten Kurven nicht und ein fehlgeschlagenes Update erzeugt keinen neuen Snapshot. (UC-0015)

**REQ-STO-0011 · Gebundener Ausgabenachweis**

Provenienz und Bandkurven eines Snapshots müssen aus dem gebundenen Berechnungspayload stammen und dürfen keine privaten Rohzustände archivieren.

**Abnahme** Ein Roundtrip behält bekannte Versionskennung, Hashes und Bands bei und enthält keine Koordinaten oder später aktualisierte Lernwerte. (UC-0015)

**REQ-STO-0012 · Begrenztes Ist-Stundenarchiv**

Der Store muss verifizierte DC-Tagessummen und Stundenwerte in getrennten datumsgebundenen Ringen halten.

**Abnahme** Bei Überlaufen des Stundenrings fällt der älteste Stundenbestand heraus und gültige Tageswerte bleiben gemäß ihrem eigenen Ring erhalten. (UC-0015)

**REQ-STO-0013 · Gemeinsame Lerner-Sicherungen**

Ein Rücksetzpunkt muss Bias, Shademap und Quantile gemeinsam erfassen.

**Abnahme** Ein Store-Roundtrip mit nicht leerem Quantilzustand ermöglicht dessen Rücksetzung und ein historischer Rücksetzpunkt ohne Quantilfeld lädt mit leerem Ring. (UC-0015)

**REQ-STO-0014 · Kalibrierungsmarker unabhängig vom DC-Training**

Erfolgreiche Inverterkalibrierungen müssen ihren eigenen begrenzten Ring lokaler Tagesmarker pflegen.

**Abnahme** Nach Neustart verhindert dieser Marker eine zweite Kalibrierung desselben Tags auch ohne gleichnamigen DC-Trainingsmarker. (UC-0015)

**REQ-STO-0025 · Optionale Referenzfelder im Issued-Snapshot**

Der Issued-Snapshot muss optionale Eta- und Slow-only-Referenzwerte unverändert übernehmen und fehlende Werte ohne erfundene Evidenz laden.

**Abnahme** Ein Snapshot mit beiden Werten hält diese im Rundlauf, ein Legacy-Snapshot ohne Werte lädt ohne Eta und ohne Slow-only-Kurve. (UC-0015)

**REQ-STO-0026 · Begrenzter datumsgebundener Rollback-Ring**

Der Rollback-Ring muss pro Verarbeitungstag höchstens einen Snapshot anlegen und alte Einträge gemäß Kapazität auslaufen lassen.

**Abnahme** Mehrere Läufe am selben Tag erzeugen einen Eintrag, überzählige Tage bleiben auf LEARNER_SNAPSHOT_RING begrenzt. (UC-0015)

**REQ-STO-0027 · Verlustfreier Lernzustands-Rundlauf**

Die serialisierten Lernzustände müssen gültige Bias-, Shademap- und Drift-Werte beim Laden erhalten und Altformate ohne neue Optionsfelder neutral ergänzen.

**Abnahme** Ein nicht neutraler Zustand lädt dieselben Faktoren, Zählwerte und Sperrmarkierungen, fehlende optionale Felder bleiben unbekannt. (UC-0015)

**REQ-STO-0028 · Byte-treuer leerer Rücksetzring**

Ein Lerner-Snapshot muss einen leeren Quantilzustand bei der Serialisierung auslassen.

**Abnahme** Ein leerer Ring fügt der früheren Snapshotform kein quantile-Feld hinzu, ein belegter Ring wird serialisiert. (UC-0015)

**REQ-STO-0032 · Stabile Archivtypimporte**

Die Archivtypen müssen über den bisherigen Kernimport als dieselben Klassen erreichbar bleiben.

**Abnahme** Alte und neue Importe liefern identische Typobjekte und die Modulzuordnung des Snapshots lässt sich per Typintrospektion auflösen. (UC-0015)

**REQ-STO-0033 · Kanonischer Nachweis-Hash**

Das Hashen archivierter Metadaten muss von der Schlüsselreihenfolge unabhängig sein und ungültige numerische Werte ablehnen.

**Abnahme** Umgeordnete Schlüssel ergeben denselben Hash, abweichende Werte einen anderen und NaN ist unzulässig. (UC-0015)

**REQ-STO-0034 · Abwärtskompatible Archivwerte**

Der Archivloader muss bekannte numerische Nullwerte bewahren und unbekannte oder unbrauchbare optionale Felder auslassen.

**Abnahme** Eine alte Ausgabe behält ihre Schlüsselmenge und eine beschädigte AC-Kurve lässt gültige Nullen erhalten. (UC-0015)

**REQ-STO-0038 · Begrenzte Ausgabe- und Rücksetzringe**

Beim Laden müssen der Ausgabering und der Rücksetzring auf ihre getrennten Aufbewahrungsgrenzen begrenzt werden.

**Abnahme** Ein überfüllter Ausgabering behält die letzten 90 Tage und ein überfüllter Rücksetzring die jüngsten zulässigen Snapshots. (UC-0015)

**REQ-STO-0047 · Begrenzte Speicherung des Vorlaufvergleichs**

Die Integration muss die Vorlaufdaten auf höchstens 45 lokale Zieltage begrenzen und mit den regulären Sicherungen speichern. Der Ausfall eines Tages darf keinen anderen Tag, Wettercache oder Lernstand verwerfen.

**Abnahme** Der 46. Zieltag verdrängt den ältesten. Nach Neustart stimmen Ausgaben und Messungen. Ungültige Zeitbezüge, Prüfsummen, Zonen und unbekannte Datenfelder betreffen nur den jeweiligen Tag. (UC-0015)

</details>

Neue Issued-Snapshots halten zusätzlich `corrected_ac_hourly_wh`, die exakte
berechnete AC-Stundenkurve mit damaligen Gruppenwirkungsgraden und Clipping.
`computed_at` bezeichnet den Berechnungszeitpunkt, `issued_at` die Ausgabe nach dem Rechenlauf und `archived_at` das spätere Speichern. Nach einem fehlgeschlagenen Coordinator-Update entsteht kein neuer Snapshot. Die Stundenwerte je Ebene, die Slow-only-Referenz und die Wolkenklasse stammen aus demselben veröffentlichten Rechenergebnis und seinen zugehörigen Eingaben. Ein zwischenzeitlicher Wetterabruf kann diese Referenzen nicht verändern. Fehlende Wetterintervalle werden im Snapshot als betroffene UTC-Stunden ausgewiesen.

`provenance` hält begrenzte Modell-/Integrationskennung, SHA-256-Identitäten
von Config, Lernzustand und Wetter sowie den bekannten Wetterabrufzeitpunkt.
Diese Werte stammen aus dem Berechnungspayload; private Rohzustände und
Koordinaten werden nicht zusätzlich archiviert. Die Identität wird zusammen
mit den Lernhooks vor dem Executor-Aufruf erfasst und an genau dessen Ergebnis
gebunden; spätere Lern-/Wetteränderungen etikettieren diese Ausgabe nicht um.
Der Lernhash umfasst auch Schalter, Driftgates und Ensemblefaktoren.
`bands` hält vorhandene
DC-P10/P50/P90- und AC-P10/P90-Slotkurven für denselben lokalen Tag. Der Service
liefert sie mit `band_aggregation: "marginal_slot_curves"`; diese Kurven sind
keine eigenständig kalibrierten Tagesintervalle.
Alle neuen Felder sind optional; Legacy-Stände werden nicht nachträglich mit
heutigen Informationen vervollständigt. Der äußere Store bleibt Version 1.

- **Last-Good-Wettercache** (§3). Die Caches für sortierte Horizontzeilen
  und Himmelssicht in `core/horizon.py` leben nur im Prozess.
- **Forecast-as-issued-Ring** (`_ISSUED_RING_DAYS` = 90). Der nächtliche
  Snapshot hält je Tag **beide** Stundenkurven — **rohe Physik UND korrigiert** —
  plus die **Slow-only-Kurve** und die per-Ebenen-Stundenkomponenten
  (`beam_wh`, `diffuse_wh`, `kc` sowie die exakten `raw_wh`, `slow_wh` und
  `corrected_wh`). Die drei exakten Ebenenkurven stellen bei Teilmessung sicher,
  dass Training, Drift, Collapse und Scoreboard dieselbe gemeterte Teilmenge
  vergleichen; `kc` ist der mittlere Clear-Sky-Index der Stunde, damit das
  Quasi-klar-Gate offline rekonstruierbar ist. Das ist die
  konstruktive Voraussetzung
  der schichtgetrennten Drift-Attribution (§9.8), des leakagefreien Scoreboards
  (§15.2) und des Shademap-Trainings aus Stunden-LTS (§9.1). Der Ring ist die
  Quelle von `get_issued_forecast` inklusive des **eingefrorenen** `eta` /
  `eta_source`. Er trägt zusätzlich die Wolkenklasse je ISO-UTC-Stunde, damit der
  nächtliche RLS-Trainer die richtige Zelle trifft (§8).
- **Actuals-Ring** (DC-Tagesenergie je Modul in Wh) und **Hourly-Actuals-Ring**
  (`HOURLY_ACTUALS_RING_DAYS`, kürzer gehalten, weil er je Stunde und Kanal
  deutlich schwerer ist). Zu verifizierten Messungen können je Modul die vom
  Fünfminutentest ausgeschlossenen Shademap-Stunden (§9.1) vorliegen.
- **Fehler-/Quantilring** (90 Tage, §11.1).
- **Lerner-Snapshot-Ring** `LEARNER_SNAPSHOT_RING` — jeder Eintrag ein
  `LearnerSnapshot` mit Bias, Shademap **und** Quantilzustand, damit
  `rollback_learners` alle drei konsistent zurücksetzt. Ein Alt-Snapshot ohne
  Quantilfeld lädt mit leerem Quantilzustand (das Vor-Quantil-Verhalten). Der neueste Eintrag steht hinten; der älteste fällt
  beim Überlauf heraus.
- **`inverter_cal_trained_days`**: eigener, auf `TRAINED_DAYS_RING` begrenzter
  Tagesring für erfolgreich gefaltete Inverterkalibrierungen. Additiv im
  bestehenden Schema; auf Altbeständen leer. Verhindert Doppeltraining beim
  Catch-up unabhängig vom DC-Lernmarker.
- **`learning_health`** (§10), einschließlich `eta_last_checked_day`, damit
  ein verspäteter alter Kalibrierungsbefund keinen neueren Zustand überschreibt.

`forecast_leads` hält höchstens 45 lokale Zieltage einschließlich bereits
angelegter Zukunftstage. Die Tage besitzen eigene Prüfsummen und werden nur
mit gültiger Struktur, zeitlich passenden Ausgaben und zugehörigen Messungen
geladen. Bei fehlendem Ring beginnt die Erfassung leer. Die Einträge nutzen
dieselbe Schreibbündelung wie das Wetterarchiv. Sie gehören nicht zum
Lernstand und werden bei einem Lern-Rollback nicht zurückgesetzt.

### §16.3 Schreibsemantik

<a id="req-per-0004"></a>
**REQ-PER-0004** · Der Store bündelt Routineänderungen, wartet laufende Schreibvorgänge ab und trennt Pflichtsicherungen sowie Wiederholungen von der regulären Kadenz.

[REQ-PER-0002](requirements/PER.md#req-per-0002) [REQ-PER-0006](requirements/PER.md#req-per-0006) [REQ-PER-0007](requirements/PER.md#req-per-0007) [REQ-PER-0008](requirements/PER.md#req-per-0008) [REQ-REL-0007](requirements/REL.md#req-rel-0007) [REQ-REL-0008](requirements/REL.md#req-rel-0008) [REQ-REL-0012](requirements/REL.md#req-rel-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PER-0002 · Gebündelte Routinen**

Die Speicherlogik muss reguläre Änderungen je Anlage mit mindestens sechs Stunden Abstand der Routineausführung bündeln.

**Abnahme** Mehrere Änderungen innerhalb des Fensters verschieben den geplanten Termin nicht und bei Neustart bleibt der letzte Routinetermin wirksam. (UC-0015)

**REQ-PER-0006 · Store-Rückmeldung über Lernerpersistenz**

Erforderliche Learner-Store-Aufrufe müssen ihre Werte bis in den Schreibsnapshot übertragen und synchrone Setterfehler an die aufrufende Operation melden.

**Abnahme** Bias, Shademap und Drift erscheinen nach Persistenz im Store-Snapshot und ein erzwungener Setterfehler erreicht als Ausnahme den Aufrufer. (UC-0015)

**REQ-PER-0007 · Wiederholung einer Prüfentscheidung**

Nach einem Fehler beim Schreiben einer Scoreboard-Prüfung muss die identische Prüfentscheidung erneut gespeichert werden können.

**Abnahme** Ein fehlgeschlagener Setter lässt den Store unverändert, ein zweiter identischer Aufruf übernimmt die vermerkte Entscheidung. (UC-0015)

**REQ-PER-0008 · Kurzrevisionen im regulären Store-Flush**

Kurzrevisionen müssen beim regulären oder finalen Flush erhalten bleiben und dürfen keine zusätzliche Routinepersistenz einplanen.

**Abnahme** Zwei Revisionen starten keinen weiteren Routine-Save und sind nach dem Abschluss-Flush und Neustart im Archiv verfügbar. (UC-0015)

**REQ-REL-0007 · Finaler Flush nach laufender Arbeit**

Bei Unload oder Stop muss der Store vor dem finalen Flush alle erfassten Arbeiten und begonnenen Schreibvorgänge abwarten.

**Abnahme** Ein mehrfach abgebrochener Aufruf kann nach Beendigung keinen älteren Stand schreiben und die Abschlussdaten bleiben nach Neustart erhalten. (UC-0015)

**REQ-REL-0008 · Wiederholbarkeit gescheiterter Sicherungen**

Ein gescheiterter Schreibvorgang muss Änderungen für Wiederholung in einer laufenden, aber niemals in einer bereits geschlossenen Instanz offenhalten.

**Abnahme** Ein Hintergrundfehler bleibt wiederholbar und eine fehlgeschlagene Migration einer aufgegebenen Instanz startet nach dem Retry keinen verwaisten Schreiber. (UC-0015)

**REQ-REL-0012 · Abschluss nach Plattformfreigabe**

Das Entladen muss bei verweigerter Plattformfreigabe die aktive Koordinatorregistrierung erhalten und beim erfolgreichen Entladen die Nachtarbeit deregistrieren und den Store abschließen.

**Abnahme** Ein abgebrochener Unload behält den Koordinator, ein erfolgreicher Unload entfernt Registrierung und Nachtlistener und schreibt genau einmal unmittelbar. (UC-0015)

</details>

Der gesamte Store bündelt reguläre Änderungen der Wetterdaten, Diagnosen
und Lerner über `async_delay_save`. Zwischen Routineausführungen liegen
mindestens sechs Stunden (`STORAGE_MIN_SAVE_INTERVAL_SECONDS`). Weitere
Änderungen verschieben den geplanten Termin nicht. Der letzte Routinetermin
bleibt über Neustarts erhalten. Das Ziel von höchstens vier Ausführungen in
24 Stunden gilt je Anlage. Die Anzahl der Aufrufe von `async_delay_save`
ist kein Beleg für die Anzahl ausgeführter Speicherungen oder physischer
Schreibzugriffe auf den Datenträger.

Pflichtsicherungen bei Migration, nächtlichem Abschluss, Import, Rücksetzung,
Rollback, HA-Stop und Unload werden gesondert behandelt. Vor dem finalen Flush
endet die vom Entry erfasste Arbeit. Neue Schreiber werden nicht mehr zugelassen.
Auch bei mehrfachem Abbruch des Aufrufers wartet die Integration auf das
Ende eines bereits gestarteten Schreibvorgangs. Erst danach darf ein anderer
Schreibvorgang übernehmen. So kann der ältere Stand den Abschlussstand
nicht nachträglich überschreiben.

Nach einem fehlgeschlagenen Setup werden vom Einrichtungsversuch ausgelöste
Schreibvorgänge einschließlich Migrationen beendet. Ein unveränderter, bereits
aktueller Store löst beim Retry keinen sofortigen Schreibvorgang aus.

Bei fehlgeschlagener Sicherung bleiben Änderungen einer laufenden Instanz
zur Wiederholung vorgemerkt. Eine beendete Instanz darf nach einem Fehler
keinen neuen Schreibtermin anlegen und dadurch eine nachfolgende
Installation überschreiben.

Nach einem **harten Crash** dürfen Last-Good-Cache und As-issued-Log bis zu
einige Stunden verlieren — akzeptiert, weil die Degradationsleiter (§13) greift.

#### §16.4 Lade-Robustheit

<a id="req-sto-0022"></a>
**REQ-STO-0022** · Fehlerhafte Einzelwerte und Zeitangaben werden beim Laden lokal verworfen oder begrenzt, gültige Nachbarbereiche bleiben lesbar.

[REQ-STO-0008](requirements/STO.md#req-sto-0008) [REQ-STO-0015](requirements/STO.md#req-sto-0015) [REQ-STO-0016](requirements/STO.md#req-sto-0016) [REQ-STO-0024](requirements/STO.md#req-sto-0024) [REQ-STO-0029](requirements/STO.md#req-sto-0029) [REQ-STO-0030](requirements/STO.md#req-sto-0030) [REQ-STO-0031](requirements/STO.md#req-sto-0031) [REQ-STO-0035](requirements/STO.md#req-sto-0035) [REQ-STO-0036](requirements/STO.md#req-sto-0036) [REQ-STO-0037](requirements/STO.md#req-sto-0037) [REQ-STO-0041](requirements/STO.md#req-sto-0041) [REQ-STO-0044](requirements/STO.md#req-sto-0044)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-STO-0008 · Sektionsweise Lade-Robustheit**

Der Lader muss korrupte Speicherbereiche lokal neutralisieren und gültige Nachbarbereiche unverändert erhalten.

**Abnahme** Ein Store mit beschädigtem Quantilblock und gültigem Bias-Block startet mit leerem Ring und behält die gültigen Bias-Zellen. (UC-0015)

**REQ-STO-0015 · Invalidierung ungültiger Tagesmessung**

Eine Tagesmessung mit beschädigtem Modulwert oder belegtem fehlendem Modul muss ihre Leistungsbestätigung verlieren.

**Abnahme** Mit NaN in genau einem Modul entfällt die Bestätigung des Tages vollständig und andere Tage oder bestehende gültige Wertungen bleiben erhalten. (UC-0015)

**REQ-STO-0016 · Lokal verworfener Wettercache**

Ein fehlender oder ungültiger Wetterzeitpunkt muss ausschließlich den Wettercache verwerfen und einen neuen Abruf erlauben.

**Abnahme** Ein überlaufender oder nicht lesbarer Zeitstempel hindert weder Lernzustand am Laden noch den nächsten Wetterabruf. (UC-0015)

**REQ-STO-0024 · Tolerante Eta-Persistenz**

Der Eta-Zustand muss bei fehlender oder unbrauchbarer Nutzlast auf neutral zurückfallen und gültige Felder beim Dict-Rundlauf erhalten.

**Abnahme** Ein fehlerhaftes Objekt lädt mit null Beobachtungen und Standard-Eta, ein gültiges Objekt übersteht den Serialisierungsrundlauf unverändert. (UC-0015)

**REQ-STO-0029 · Neutrale nicht gespeicherte Lernerzustände**

Die Store-Abfrage muss fehlenden Bias-, Shademap- und Drift-Zustand als neutral liefern.

**Abnahme** Bei einem leeren Store bleiben Zellen, Gruppen und die Verlustserie leer. (UC-0015)

**REQ-STO-0030 · Unbekannte Bias-Sektionsversion**

Das Laden einer unbekannten Bias-Sektionsversion muss die Bias-Zellen mit Warnung verwerfen.

**Abnahme** Ein zukünftiger Bias-Block erzeugt einen leeren bekannten Zustand und eine Versionswarnung. (UC-0014)

**REQ-STO-0031 · Lesbarer Quantilring**

Der Loader muss gültige datierte und alte undatierte Quantilproben erhalten und fehlerhafte Elemente lokal auslassen.

**Abnahme** Ein gemischter Ring lädt gültige Werte mit ihrem Datum beziehungsweise leerem Datum und übersteht erneutes Serialisieren. (UC-0014)

**REQ-STO-0035 · Unveränderte historische Wertung**

Beim Laden älterer DC-Wertungen müssen gültige Altwerte erhalten bleiben und veraltete Vergleichsfelder oder unbelegte Prüfentscheidungen entfallen.

**Abnahme** Ein alter Tag bleibt numerisch unverändert und weder Vergleichsfelder noch eine fehlende oder ungültige Prüfentscheidung erscheinen im Export. (UC-0013)

**REQ-STO-0036 · Unbekannte Lern- und Wertungsabschnitte**

Beim Laden unbekannter Versionsstände von Scoreboard und Shademap muss der jeweilige Abschnitt verworfen und seine Version gemeldet werden.

**Abnahme** Zukünftige Versionen erzeugen leere bekannte Abschnitte mit Warnung, während bekannte Versionen ihre Werte behalten. (UC-0014)

**REQ-STO-0037 · Neutraler Kanalgesundheitszustand**

Die Validierung muss einen fehlenden oder beschädigten Kanalgesundheitsabschnitt durch neutrale Diagnosewerte ersetzen.

**Abnahme** Ein leerer Altstore und ein beschädigter Health-Abschnitt laden mit Zähler null und ohne letzte Ursache. (UC-0014)

**REQ-STO-0041 · Begrenzter Legacy-Vergleichsring**

Der Loader muss den Legacy-Vergleichsring auf gültige Tagesobjekte und die Aufbewahrungsgrenze beschränken.

**Abnahme** Nach dem Laden eines überfüllten Vergleichsrings bleiben 90 gültige Einträge und ein fehlerhafter Tag fehlt. (UC-0015)

**REQ-STO-0044 · Neutrale Lerner bei fehlenden Store-Gettern**

Verwendet der Coordinator einen Store ohne Lerner-Getter, muss er die betroffenen Lerner beim Laden neutral initialisieren.

**Abnahme** Ohne Bias-, Shademap- und Scoreboard-Getter meldet der Coordinator die Initialisierung als erledigt und die drei Zustände enthalten keine Einträge. (UC-0015)

</details>

Die DC-Tagesmessung erfordert je Modul einen endlichen, nichtnegativen
JSON-Zahlenwert und eine endliche Summe. Bei einem beschädigten Wert
verliert der gesamte Messtag seine Leistungsbestätigung. Dasselbe gilt,
wenn aufgezeichnete Stunden oder Zählerbindungen ein fehlendes Modul belegen. Bereits gültige Wertungen
und andere Tage bleiben erhalten. Teilbeträge ersetzen keine Tagesenergie.

Ein fehlender oder ungültiger Cachezeitpunkt einschließlich eines Überlaufs
bei der Umrechnung nach UTC verwirft ausschließlich den Wettercache. Danach
ist ein neuer Abruf möglich. Ältere Zeitangaben ohne Offset gelten als UTC.

**Validate-and-clamp je Sektion:** jede Sektion läuft durch ihre klemmende
Dataclass. Ein korrupter, falsch geformter oder unbekannter Blob ergibt eine
**neutrale** Sektion, **nie** einen Setup-Crash (auch bei nichtendlichen oder
überlaufenden Zählern), und lässt alle übrigen Sektionen
byte-treu. Auf sauberen Daten ist der Round-Trip die Identität.

### §16.5 Deinstallation und Cleanup

<a id="req-sto-0023"></a>
**REQ-STO-0023** · Beim Entfernen einer Anlage werden ihr Speicher und ihre eigenen Reparaturmeldungen gelöscht, globale Kartenressourcen bleiben registriert.

[REQ-STO-0009](requirements/STO.md#req-sto-0009)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-STO-0009 · Entfernen einer Anlage**

Beim Entfernen eines Entries muss die Integration seine Speicherdatei und seine eigenen Repair-Issues löschen.

**Abnahme** Nach Entfernen einer Anlage sind ihre Store-Datei und Issues weg, fremde Issues und die globalen Kartenressourcen bleiben erhalten. (UC-0017)

</details>

Beim **Entfernen eines Config-Entries** (`__init__.async_remove_entry`) räumt
die Integration ihren persistierten Zustand selbst ab:

- die **Store-Datei** `.storage/balcony_solar_forecast.<entry_id>` wird
  gelöscht (`ForecastStore.async_remove`) — Lernzustand, Ringe und
  Last-Good-Cache dieses Entries sind damit unwiderruflich weg;
- alle **entry-gescopeden Repair-Issues** werden mitgelöscht: ihre IDs tragen
  das Suffix `_{entry_id}` (`coordinator._issue_id_for`), und HA hebt Issues
  über das Entfernen hinaus auf — ein neu installierter Entry erbte sonst
  verwaiste, nicht mehr handhabbare Warnungen. Issues fremder Domains und
  **anderer Entries derselben Domain** bleiben unberührt;
- die **Entitäten** des Entries entfernt HA selbst aus State- und
  Entity-Registry.

**Bekannte Einschränkung:** die beim Start **integrationsglobal** registrierten
Lovelace-Ressourcen der mitgelieferten Karten (§18.5) bleiben auch nach dem
Entfernen des letzten Entries registriert — sie werden nirgends abgemeldet.
Sie zeigen auf die gebündelten statischen Pfade, sind damit harmlos und lassen
sich in den Dashboard-Einstellungen von Hand entfernen.

## §17 Verschattungsprofil-Diagramm

<a id="req-ui-0016"></a>
**REQ-UI-0016** · Das Verschattungsprofil verbindet Sonnenbahn, wirksame Transmission und Horizontlinien für ein Modul und ein lokales Datum.

[REQ-UI-0003](requirements/UI.md#req-ui-0003)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UI-0003 · Verschattungsdiagramm je Modul**

Die Integration muss ein Verschattungsprofil für ein gewähltes Modul und lokales Datum aus Sonnenbahn und wirksamer Transmission bereitstellen.

**Abnahme** Die Profilwerte einer bekannten Modulgeometrie enthalten Sonne und Hindernis an den erwarteten Azimuten des gewünschten Tags. (UC-0005)

</details>

**Zweck:** für ein wählbares Modul und ein wählbares lokales Datum die
Sonnenbahn (Elevation über Sonnen-Azimut) mit der **effektiven** Beam-Transmittanz
τ zeigen, die die Prognose an jeder Sonnenposition tatsächlich anwendet
(statischer Konfig-Horizont, per Shrinkage geblendet mit der gelernten
Shademap), plus zwei Horizontlinien (statisch und gelernt). Es ist das
interaktive Gegenstück zur `dump_shademap`-Polartabelle.

### §17.1 Entitäten

<a id="req-ui-0017"></a>
**REQ-UI-0017** · Die Auswahl stellt die stabile Modul-ID wieder her, das Datum beginnt heute und der Sensor meldet Profil, Evidenz und Schattenanteil.

[REQ-DIA-0023](requirements/DIA.md#req-dia-0023) [REQ-STO-0046](requirements/STO.md#req-sto-0046) [REQ-UI-0004](requirements/UI.md#req-ui-0004) [REQ-UI-0025](requirements/UI.md#req-ui-0025) [REQ-UI-0026](requirements/UI.md#req-ui-0026)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-DIA-0023 · Getrennte Profilevidenz**

Der Profilsensor muss im Gruppenprofil und dessen Einzelansicht die jeweils wirksame Evidenz und den zugehörigen Schattenanteil ausweisen.

**Abnahme** Bei einer Gruppe stimmen die gepoolten Stichproben mit der Summe der beiden wirksamen Kanäle überein und die Einzelansicht zeigt die Evidenz des ausgewählten Kanals. (UC-0005)

**REQ-STO-0046 · Kurzlebige Profilattribute**

Der Sensor muss die berechneten Profilkurven und Achsen als Attribute bereitstellen und von der Recorder-Aufzeichnung ausnehmen.

**Abnahme** Eine Neuberechnung aktualisiert die Attribute. Die Liste der ausgeschlossenen Attribute umfasst die Kurven und Achsen. (UC-0005)

**REQ-UI-0004 · Stabile Profilselektion**

Die Profil-Auswahl muss die stabile Modul-ID wiederherstellen und die Datumsauswahl mit dem aktuellen Ortstag beginnen.

**Abnahme** Nach einer Modul-Umbenennung bleibt die wiederhergestellte Auswahl dieselbe Modul-ID und ein Neustart stellt kein altes Profil-Datum wieder her. (UC-0005)

**REQ-UI-0025 · Standardmodul des Profils**

Das Profil muss ohne gespeicherte Wahl eine Ebene der häufigsten Ausrichtung auswählen.

**Abnahme** Bei mehreren Ebenen derselben Frontausrichtung wird die erste passende Ebene gewählt. Eine leere Anlage liefert keine Modul-ID. (UC-0005)

**REQ-UI-0026 · Leeres und fehlerhaftes Profil**

Das Profil muss ohne brauchbare Stichproben einen unbekannten Prozentwert liefern und von der Verfügbarkeit einer Wetteraktualisierung unabhängig bleiben.

**Abnahme** Ein unbekanntes Modul oder ein ausgefallener Profilaufbau zeigt keine alten Kurven. Ohne Stichproben erscheint kein Null-Prozent-Messwert. (UC-0005)

</details>

| Entität | Rolle | Default |
|---|---|---|
| `select.…_shade_profile_module` | Modul-/Kanalwahl | die **Front-Ebene** (die Ausrichtung, die die meisten Ebenen teilen); eine manuelle Wahl wird via `RestoreEntity` über Neustarts gehalten |
| `date.…_shade_profile_date` | Datumswahl (lokaler Kalendertag) | **immer heute** — bewusst NICHT restauriert; jeder Neustart/Reload öffnet auf dem aktuellen Tag |
| `sensor.…_shade_profile` | State = verschatteter Tageslicht-Anteil in % (τ < `SHADE_PROFILE_TAU_THRESHOLD`); Kurven-Arrays als Attribute | — |

Attribute des Sensors (Recorder-ausgeschlossen wie die Energiekurven):

- `time` / `azimuth` / `sun_elevation` / `transmittance` — je ein Eintrag pro
  Tageslicht-Sample der Sonnenbahn; `transmittance` ist die **gepoolte**
  effektive τ (§9.2);
- `transmittance_individual` — die τ des **eigenen** Kanals des Moduls allein,
  sodass Einzel- gegen Gruppensicht vergleichbar ist (leere Liste bei
  ungruppierter Ebene, dann identisch zur gepoolten Sicht — formstabil);
- `sample_n` — je Sample die **gepoolte Shademap-Bin-Evidenz** hinter der
  effektiven τ (0 = nur statischer Prior), aus derselben Read-Pool-Menge
  summiert (`shademap.pooled_bin_n`) und damit **nie** von der gezeigten τ
  abweichend. Bei statischem τ = 0 bleiben `sample_n` und
  `sample_n_individual` bis zur Freigabe durch eigene Öffnungsbelege null.
  Danach zählen nur die eigenen Beobachtungen (§9.1);
- `horizon_azimuth` / `static_horizon` / `shade_horizon` — Horizontlinien auf
  einem Azimut-Raster über die Tageslichtspanne;
- Zusammenfassung: `shaded_fraction`, `mean_transmittance`,
  `has_learned_data` / `learned_bins` (**nur** Bins des visualisierten
  Halbjahrs — Bins des anderen Halbjahrs können die gezeigte Kurve nie
  beeinflussen), `sunrise` / `sunset`, `max_elevation`,
  `axis_azimuth_min` / `axis_azimuth_max` (die jahresstabile Achsenspanne aus
  beiden Sonnenwenden).

### §17.2 Semantik: engine-exakt, nie schöner als die Prognose

<a id="req-phy-0027"></a>
**REQ-PHY-0027** · Das Profil folgt der freigegebenen Schattenkarte der veröffentlichten Generation und verwendet bei Ausfall die statische Geometrie.

[REQ-API-0008](requirements/API.md#req-api-0008) [REQ-PHY-0016](requirements/PHY.md#req-phy-0016)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0008 · Schreibfreie Profilabfrage**

Die Profilabfrage für Modul und Datum muss Live-Auswahl und bestehenden Memo unverändert lassen.

**Abnahme** Eine Abfrage für ein anderes Modul und Datum liefert das angeforderte Profil und die nächste reguläre Profilabfrage verwendet den zuvor gültigen Memo. (UC-0005)

**REQ-PHY-0016 · Übereinstimmung mit der Engine**

Das Profil muss die zur veröffentlichten Generation wirksame Transmission einschließlich Gruppenpooling und statischem Fallback wiedergeben.

**Abnahme** Ein Stichpunkt entspricht der tatsächlich wirksamen Engine-Transmission und nach Wechsel in den Fallback zeigt derselbe Punkt nur den statischen Prior. (UC-0005)

</details>

Die Transmittanz je Sonnenposition repliziert die Engine-Gate-Logik
(`engine._plane_poa_components`) **exakt**: statischer Prior =
`horizon.transmittance_at` nur bei Sonne ≤ interpolierter Horizontlinie, sonst
1,0; darüber blendet `shademap.effective_tau`.

**Slow-Active-Kopplung:** Das Diagramm und die Vergleichsansicht verwenden die
Shademap der ausgegebenen Prognose. Voraussetzung sind der aktive Kill-Switch,
vorhandene Bins und eine freigegebene Slow-Schicht. Bei Driftabschaltung,
Kollaps-Freeze, Physik-Fallback oder unverfügbarer Prognose zeigt das Profil die
statische Verschattung. Vor der ersten Ausgabe kann das Profil als
Geometrievorschau mit der konfigurierten Slow-Schicht berechnet werden. Die
geladenen Lernwerte sind über `dump_shademap` einsehbar.

Die Hauptansicht wird für Modul, Datum und angewandte Shademap memoisiert.
`coordinator.build_shade_profile_for` berechnet die Vergleichsansicht mit
derselben Shademap für das angefragte Modul und Datum.

### §17.3 Berechnung und Tunables

<a id="req-phy-0028"></a>
**REQ-PHY-0028** · Der Kern berechnet Tageslichtpunkte in lokaler Zeit und scannt je Azimut die oberste wirksame Verschattung.

[REQ-GEO-0026](requirements/GEO.md#req-geo-0026) [REQ-PHY-0017](requirements/PHY.md#req-phy-0017) [REQ-PHY-0018](requirements/PHY.md#req-phy-0018)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0026 · Grenze des Schattenhorizonts**

Die abgeleitete Schattengrenze darf bei einer höheren geforderten Transmission nicht sinken.

**Abnahme** Eine höhere Schwelle liefert am selben Azimut eine mindestens gleich hohe Grenze. (UC-0005)

**REQ-PHY-0017 · Lokaler Sonnenpfad**

Der Profilkern muss Tageslichtpunkte des lokalen Tages berechnen und den wirksamen Verschattungshorizont je Azimut bestimmen.

**Abnahme** In der Polarnacht bleibt die Bahn leer und die Knoten eines regulären Tages liegen mit steigender Zeitfolge in Tageslicht. (UC-0005)

**REQ-PHY-0018 · Stabile Azimutachse**

Die Profilberechnung muss einen jahresstabilen Azimutbereich anbieten, der jahreszeitliche Sonnenbahnen einschließt.

**Abnahme** Die ermittelte Achse deckt sowohl die Sonnenbahn zur Tagundnachtgleiche als auch deren Winterspanne ab. (UC-0005)

</details>

`core/shadeprofile.py` ist pur und HA-frei. Sonnenbahn: der lokale Tag in
`SHADE_PROFILE_STEP_MINUTES`-Schritten, nur Samples mit Elevation > 0.
Horizontlinien: Azimut-Raster `SHADE_PROFILE_AZ_STEP_DEG` über die
Tageslicht-Azimutspanne; die gelernte Verschattungshorizont-Linie ist je Azimut
die höchste Elevation mit effektivem τ < `SHADE_PROFILE_TAU_THRESHOLD`,
gescannt in `SHADE_PROFILE_EL_SCAN_DEG`-Schritten. Der Day-of-Year
(Halbjahres-Split und Laub-Rampe) stammt vom **lokalen Kalenderdatum** — eine
dokumentierte Näherung, die für CET/CEST mit der Engine identisch ist.

## §18 Dashboard und mitgelieferte Lovelace-Karten

<a id="req-ui-0018"></a>
**REQ-UI-0018** · Die Integration liefert eine Standardvorlage und ein anlagenspezifisches Dashboard mit registrierten interaktiven Karten.

[REQ-UI-0005](requirements/UI.md#req-ui-0005)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UI-0005 · Dashboard und Karten**

Die Integration muss eine Referenzvorlage und ein anlagenspezifisches Dashboard mit eigenen Profil- und Verlaufskarten bereitstellen.

**Abnahme** Die Vorlage ist als Dashboard nutzbar und der Generator bindet jede erzeugte Spezialkarte dauerhaft an den gewählten Entry. (UC-0016)

</details>

### §18.1 Referenz-Dashboard (nur Bordmittel)

<a id="req-ui-0019"></a>
**REQ-UI-0019** · Die YAML-Vorlage vergleicht DC mit DC über HA-Bordmittel, das generierte Dashboard vergleicht nur passende Mess- und Prognoseumfänge.

[REQ-UI-0006](requirements/UI.md#req-ui-0006) [REQ-UI-0010](requirements/UI.md#req-ui-0010)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-UI-0006 · Referenzvorlage mit Bordmitteln**

Die mitgelieferte YAML-Ansicht muss ausschließlich Home-Assistant-Bordmittel verwenden und DC-Prognose mit DC-Messung vergleichen.

**Abnahme** Die Karteninventur findet nur integrierte Kartentypen und beide Serien des Leistungsvergleichs verwenden DC. (UC-0016)

**REQ-UI-0010 · Passende Vergleichsbasis**

Der generierte Leistungsvergleich muss bevorzugt ein AC-Paar und ersatzweise ein DC-Paar mit vollständiger Modulzuordnung verwenden.

**Abnahme** Mit unvollständiger DC-Zuordnung bleibt die DC-Messreihe im Gesamtvergleich aus und bei vollständiger Zuordnung ohne AC erscheint ein DC-Paar. (UC-0016)

</details>

`dashboards/balcony_solar_forecast.yaml` ist ein Lovelace-View-YAML **nur mit
Bordmitteln**, das ohne Custom-Cards funktioniert: History-Graph Motor-Gesamt vs.
gemessen (und je Ebene, wo praktikabel), Entities-Card für Lernstatus,
rollierende Drift-MAE **und** korrigierten Tagesbias, Quellenstatus und das
Skill-Scoreboard, sowie eine
kompakte Shademap-Transmittanz-Tabelle je Kanal (Template/Markdown) **plus** dem
Hinweis, dass `dump_shademap` die rohen Polardaten für einen reicheren Plot
liefert. Der Leistungsvergleich verwendet in der YAML-Vorlage DC für beide
Reihen. Das erzeugte Dashboard verwendet bevorzugt ein AC-Paar und
ersatzweise ein DC-Paar. Ein DC-Paar im
generierten Leistungsgraphen setzt vollständige Modulzuordnung voraus.
Teilmessungen sind in der Modulauswertung getrennt gekennzeichnet. Fehlt ein zusammenpassendes Paar, darf nur eine
verfügbare Prognose ohne Messreihe erscheinen. Installationsschritte in
`docs/DASHBOARD.md`.

### §18.2 Aktion `install_dashboard`

<a id="req-ui-0020"></a>
**REQ-UI-0020** · Der Admin-Installer schreibt vier lokalisierte Ansichten in ein vorhandenes Storage-Dashboard und schützt fremde Inhalte ohne ausdrückliches Überschreiben.

[REQ-SEC-0004](requirements/SEC.md#req-sec-0004) [REQ-SEC-0005](requirements/SEC.md#req-sec-0005) [REQ-STO-0017](requirements/STO.md#req-sto-0017) [REQ-UI-0007](requirements/UI.md#req-ui-0007) [REQ-UI-0011](requirements/UI.md#req-ui-0011) [REQ-UI-0023](requirements/UI.md#req-ui-0023) [REQ-UX-0012](requirements/UX.md#req-ux-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-SEC-0004 · Privater Zugriff auf Messzustände**

Die generierten Zusammenfassungen müssen die für den Benutzer verfügbaren Frontend-Zustände verwenden und private Modulbindungen aus den gemeinsamen Konfigurationsdaten heraushalten.

**Abnahme** Eine erzeugte Zusammenfassung enthält weder serverseitige Messwertvorlagen noch private Modul-Entity-IDs. (UC-0016)

**REQ-SEC-0005 · Adminberechtigung des Installers**

Die Dashboard-Installation muss Benutzeraufrufe vor Auflösung und Schreiben des Dashboards auf HA-Adminrechte prüfen.

**Abnahme** Ein Benutzer ohne Adminrecht erzeugt keinen Dashboard-Schreibzugriff, während ein berechtigter Aufruf die vorhandene Storage-Schnittstelle verwenden kann. (UC-0016)

**REQ-STO-0017 · Geschützte Dashboard-Installation**

Der Installer muss ausschließlich ein vorhandenes Storage-Dashboard speichern und fremde nicht leere Inhalte ohne ausdrückliches Überschreiben erhalten.

**Abnahme** Ein fremdes Dashboard mit Sections oder unbekannten Feldern bleibt ohne overwrite unverändert, ein markiertes Dashboard kann aktualisiert werden und ein YAML-Dashboard wird abgelehnt. (UC-0016)

**REQ-UI-0007 · Lokalisierte Installation**

Die Dashboard-Aktion muss vier lokalisierte Ansichten mit den tatsächlich vorhandenen Anlagenentitäten erzeugen.

**Abnahme** Ein deutsch eingestelltes HA erzeugt Heute, Verlauf, Module und Diagnose mit den tatsächlich aufgelösten Entity-IDs. (UC-0016)

**REQ-UI-0011 · Aktuelle gebundene Messrollen**

Neue Zusammenfassungskarten müssen eindeutig konfigurierte Messrollen erhalten und nur diese Rollen bei der Registry-Auflösung berücksichtigen.

**Abnahme** Nach Entfernen der AC-Bindung fehlen AC-Messung und Tagesprojektion auch nach Registry-Umbenennung, ein vorübergehender Ausfall einer bestehenden Bindung ändert die Rollenauswahl nicht. (UC-0016)

**REQ-UI-0023 · Statusdarstellungen in der Übersicht**

Die Zusammenfassungskarte muss Messung, Projektion und Bewertungsbeleg nach Typ und Sprache darstellen und fehlende oder überholte Angaben kenntlich machen.

**Abnahme** Im Browser erscheinen die drei Energieanteile und Uhrzeiten, Fehler und Umfang der letzten DC-Bewertung sowie das Alter der AC-Messung, während alte Projektionsdaten entfallen. (UC-0016)

**REQ-UX-0012 · Fehler der Dashboard-Installation**

Die Dashboard-Aktion muss fehlende Ziel-Dashboards und Fehler beim Speichern als verständliche Aktionsfehler zurückgeben.

**Abnahme** Ein unbekanntes Ziel liefert einen Hinweis auf vorhandene Dashboards und ein fehlgeschlagenes Speichern meldet keinen Erfolg. (UC-0016)

</details>

Statt das Referenz-YAML zu kopieren und Objekt-IDs von Hand anzupassen, richtet
`balcony_solar_forecast.install_dashboard` das Dashboard mit den **echten
Entity-IDs dieser Installation** ein. Der Betreiber legt **einmal** über die UI
ein leeres Dashboard an und ruft dann die Aktion auf.

Der HA-freie Generator in `_dashboard.py` erzeugt vier Ansichten in der
HA-Sprache (Deutsch, ansonsten Englisch). Er verwendet die vorhandenen
Entitäten und die beiden mitgelieferten Karten. Nicht vorhandene Quellen
dürfen weder als gemessene Null noch als vollständige Anlage erscheinen.
Beim Erzeugen zählen die aktuellen eindeutigen Messbindungen. Nach Entfernen
der AC-Quelle entfallen AC-Messung und Tagesprojektion, ohne DC-Quellen
entfällt die DC-Summe, auch bei zurückgebliebenen Registry-Einträgen.
Ein vorübergehender Ausfall einer konfigurierten Quelle ändert die Auswahl nicht.
Neue `health`-Karten speichern die erlaubten Messrollen in `measurement_roles`
(`ac_sensor`, `dc_sensor`). Die Registry löst nur diese Rollen auf, auch nach
einer Umbenennung. Karten ohne diese Angabe behalten die bisherige Erkennung.

| Ansicht | Entscheidung und Grundlage |
|---|---|
| Heute | Aktuelle AC-Leistung und erwarteter Tagesertrag, Messanteil, geschätzte Lücke, Rest und Stand der Daten |
| Verlauf | Messung und Prognose in derselben Einheit, Verlauf der Leistung und ausgegebene bzw. aktuelle Energiekurve |
| Module | Modulmessungen und Verschattungsverlauf, Vergleichsdatum und Gruppenbezug |
| Diagnose | Datenqualität, Lernstand, Fehlermaße, fehlende Messungen und nächste Schritte |

Die Ressource der Verlaufskarte lädt auch das Anzeigeelement
`custom:balcony-forecast-summary-card`. Seine Bereiche `projection`, `health`
und `score` verwenden ausschließlich die im Frontend für diesen Benutzer
verfügbaren Zustände der gewählten Anlage. Es gibt keine serverseitigen
Messwertvorlagen. Bei fehlendem Summensensor erscheint ein Einrichtungshinweis.
Namen und Entity-IDs einzelner Messquellen gelangen nicht in die gemeinsame
Dashboard-Konfiguration. Der erwartete Tagesendstand gilt ausschließlich für
den aktuellen Ortstag. Die Anzeige prüft Tageswechsel und Alter einmal pro Minute.
Vorhandene persönliche Dashboards ändern sich durch ein Update nicht.
Die IDs stammen aus der Entity-Registry
(`{entry_id}_{key}` → reale `entity_id`), die gemessenen Modul-Sensoren aus
Coordinator und Site-Config. Neu erzeugte Spezialkarten verwenden die Entry-ID als dauerhafte Zuordnung. Damit folgen sie über die Entity Registry auch späteren Umbenennungen.

**Schreibweg (verbindlich):** ausschließlich über die vorhandene
`LovelaceStorage.async_save(config)` des jeweiligen `url_path` aus
`hass.data[LOVELACE_DATA].dashboards` — **nie** über einen neuen
Dashboard-Registry-Eintrag oder eine zweite `DashboardsCollection` (die beim
späteren UI-Bearbeiten Einträge löschen könnte).

Ein Benutzeraufruf des Dashboard-Installers erfordert die Admin-Berechtigung von Home Assistant. HA-interne Aufrufe folgen dem HA-eigenen Admin-Dienstvertrag. Ein explizites Überschreiben durch einen Benutzer unterliegt derselben Berechtigungsprüfung.

**Marker und Safety-Gate:** jede geschriebene Konfig trägt oben
`bsf_managed: <version>`. Ist das Ziel-Dashboard **nicht im Storage-Modus**, wird
abgelehnt (YAML nicht schreibbar). Trägt eine bereits vorhandene, **nicht-leere**
Konfig den Marker **nicht** und ist `overwrite` nicht gesetzt, wird abgelehnt
(kein Überschreiben fremd erstellter Dashboards). Eine leere oder
marker-tragende Konfig wird frei überschrieben — das ist der **idempotente
Refresh**. Die Antwort meldet `dashboard`, `views`, `cards` und die
weggelassenen `missing_entities`. Als leer gelten ausschließlich erkannte leere Dashboardformen. Vorhandene Sections, Badges, Strategien und unbekannte Konfigurationsfelder bleiben ohne ausdrückliches Überschreiben geschützt.

### §18.3 Verschattungsprofil-Karte

<a id="req-ui-0021"></a>
**REQ-UI-0021** · Die Profilkarte zeigt Gruppen- und Einzelwerte samt Evidenz, bestätigt die gemeinsame Auswahl und hält den lokalen Datumsvergleich davon getrennt.

[REQ-PER-0003](requirements/PER.md#req-per-0003) [REQ-SEC-0006](requirements/SEC.md#req-sec-0006) [REQ-UI-0008](requirements/UI.md#req-ui-0008) [REQ-UI-0012](requirements/UI.md#req-ui-0012) [REQ-UI-0013](requirements/UI.md#req-ui-0013) [REQ-UI-0027](requirements/UI.md#req-ui-0027) [REQ-UX-0008](requirements/UX.md#req-ux-0008) [REQ-UX-0009](requirements/UX.md#req-ux-0009)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-PER-0003 · Gemeinsamer Registry-Cache**

Beide Karten müssen pro Websocket-Verbindung einen Registry-Cache und ein gemeinsames Registry-Abonnement verwenden.

**Abnahme** Zwei Karten lösen unveränderte IDs ohne wiederholte Vollabfrage auf und nach Entfernen der letzten Karte endet das Registry-Abonnement. (UC-0016)

**REQ-SEC-0006 · Eindeutige Anlagenwahl**

Die Karten müssen ihre Aktionsaufrufe an die ausgewählte Anlage binden und bei mehrdeutiger Anlagenwahl einen Hinweis ausgeben.

**Abnahme** Bei zwei Anlagen und expliziter Entry-ID gehen Profilabfragen nur an diese ID und ohne eindeutige Wahl erscheint der Auswahlhinweis. (UC-0016)

**REQ-UI-0008 · Verschattungsprofil-Karte**

Die Profilkarte muss den wirksamen Verschattungsverlauf mit Sonnenbahn und nach Evidenz erkennbaren Gruppen- oder Einzelwerten darstellen.

**Abnahme** Bei n gleich null erscheint ein hohler Ring und nach Umschalten einer gruppierten Ebene zeigen Verlauf und Tabelle die entsprechenden Einzelwerte. (UC-0016)

**REQ-UI-0012 · Lokales Vergleichsdatum**

Die Karte muss das Vergleichsdatum als eigenen lesenden Abruf derselben Anlage und desselben Profilbezugs behandeln.

**Abnahme** Eine Vergleichsabfrage für ein anderes Datum ändert weder die geteilte Datumsentität noch den aktuellen Memo und benutzt bei Einzelansicht die Einzelkurve. (UC-0016)

**REQ-UI-0013 · Modellkorrektur bei Transmission über eins**

Ablesezeile und Tabelle müssen bei Transmission über eins die positive Modellkorrektur mit dem wirksamen τ darstellen.

**Abnahme** Bei τ gleich 1,2 zeigt der sichtbare Wert 20 % Modellaufschlag auch im Einzel- und Vergleichsprofil. (UC-0016)

**REQ-UI-0027 · Farbgrenzen der Verschattung**

Die Karte muss die fachlichen Schwellen der Verschattung übernehmen und die zugrunde liegende Evidenz sichtbar machen.

**Abnahme** An den Farbgrenzen entspricht die angezeigte Stufe der Referenz und die Belegstärke ist ablesbar. (UC-0005)

**REQ-UX-0008 · Zugängliche dynamische Diagramme**

Die Diagramme müssen beschriftete Bedienelemente, eine zugängliche Wertetabelle und bei Zustandsupdates erhaltenen Tastaturfokus bieten.

**Abnahme** Nach Tastaturbedienung und einem Zustandsupdate bleiben Fokus, geöffnete Tabelle und Scrollposition erhalten und Achsentexte sind mindestens 12 CSS-Pixel groß. (UC-0016)

**REQ-UX-0009 · Bestätigte gemeinsame Profilauswahl**

Die Karte muss Modul- und Hauptdatum erst nach bestätigter HA-Antwort dauerhaft als gemeinsame Auswahl anzeigen.

**Abnahme** Eine verzögerte ältere Antwort überschreibt keine neu bestätigte Auswahl und ein zurückgewiesener Abruf zeigt einen Hinweis beim betreffenden Feld. (UC-0016)

</details>

**Gemeinsame Kartenverträge.** Registry-Auflösung und Servicezugriff liegen in
`frontend/card_data.js`, der HA-Kalender in `site_calendar.js`, zugängliche
UI-Bausteine in `card_ui.js`. Der Registry-Cache gehört zur Websocket-Verbindung,
nicht zum kurzlebigen `hass`-Stateobjekt. Ein gemeinsames Abonnement für
`entity_registry_updated` aktualisiert Umbenennungen und Entfernungen; die
letzte entfernte Karte meldet es ab. Eine unveränderte Kartenkonfiguration verwendet die bereits aufgelösten IDs bis zur nächsten Registry-Änderung erneut. Überholte Antworten ersetzen keinen
neueren Registrystand. Fehlgeschlagene Erkennung ist erneut
versuchbar. Optionales `entry_id` wählt die Anlage explizit, alternativ wird sie
aus einem expliziten Integrationssensor abgeleitet. Bei mehreren Anlagen ohne
eindeutige Auswahl verweisen beide Karten auf die Auswahl über `entry_id`. Der Dashboard-Generator trägt die
Entry-ID ein; alle Profil- und Archivaufrufe bleiben an diese Anlage gebunden.
Beide Diagramme erhalten bei Zustandsupdates Tastaturfokus und aufgeklappte
Wertetabellen. Stundenlücken bleiben „—“. Teilsummen werden mit `*`
markiert und Tagesansichten nennen die Messabdeckung abgeschlossener Stunden.
Eine Archivcaption verwendet den tatsächlichen gespeicherten Ausgabezeitpunkt,
soweit vorhanden, und behauptet keinen festen 01:30-Zeitpunkt.
Beide Diagramme bieten beschriftete Controls, Zustandsangaben (`aria-pressed`),
Diagrammbeschreibungen und eine per Tastatur zugängliche ausklappbare Wertetabelle.
Die Achsen passen Teilung und Beschriftung der Kartenbreite an.
Die effektive Schriftgröße der Teilstriche beträgt mindestens 12 CSS-Pixel.
Fokus, geöffnete Tabellen und deren Scrollposition bleiben bei Aktualisierungen
erhalten. Auswahl und Details sind auch per Tastatur und Touch zugänglich.

`custom:balcony-shade-profile-card` (`frontend/shade_profile_card.js`) ist
**abhängigkeitsfrei**: vanilla `HTMLElement` plus programmatisch erzeugtes SVG,
keine HACS-Frontend-Installation nötig. Sie zeichnet die Sonnenbahn aus den
Attributen von §17.1:

- **jahresstabile x-Achse** aus `axis_azimuth_min`/`_max`, defensiv mit der
  Tages-Datenspanne vereinigt, sodass die Bahn über Datumswechsel vergleichbar
  bleibt statt saisonal umzuskalieren;
- **Hover-Cursor** (SVG-Overlay, Maus/Touch): Fadenkreuz am nächstgelegenen
  Bahn-Sample plus feste Ablese-Zeile mit Uhrzeit, Azimut samt Himmelsrichtung,
  Verschattung in % (τ), Elevation und `· n=<x>`;
- **Confidence-Skalierung** nach `sample_n`: n = 0 (nur statischer Prior) als
  kleiner **hohler** Ring in der τ-Farbe, n > 0 als gefüllter Punkt, dessen
  Radius mit der Evidenz bis zur Sättigung bei `N_SAT` wächst;
- **Gruppen-/Einzelsicht-Umschalter**, sobald `transmittance_individual` nicht
  leer ist (also die Ebene gruppiert ist);
- **karten-lokaler Vergleichsdatums-Wähler** („Vergleich", per × löschbar), der
  eine zweite Sonnenbahn desselben Moduls für ein anderes Datum als gestrichelte
  Linie mit hohlen τ-Ringen einblendet (deren Verschattungshorizont wird bewusst
  nicht gezeichnet). Er **ändert nie die geteilte Datums-Entität**; die Daten
  liefert die rein lesende Aktion `get_shade_profile`, aufgerufen über das
  stabile Low-Level-Websocket-`call_service` mit `return_response`.

Der Prozentwert im Kopf nennt den Anteil verschatteter Sonnenpositionen.
Die Ablesezeile und Tabelle zeigen je Zeitpunkt die Dämpfung (1 − τ) in
Prozent. Bei τ > 1 weisen sie stattdessen den positiven Aufschlag als
Modellkorrektur mit dem effektiven τ aus. Das gilt auch im Einzel- und
Vergleichsprofil. Ändert sich der bestätigte Profilzustand, wird der lokale
Vergleich neu geladen. Überholte Antworten werden verworfen.

Die Profilwahl für Modul und Hauptdatum ist geteilt. Bis zur Bestätigung
durch HA gilt das letzte bestätigte Profil. Eine abgelehnte oder ausbleibende
Antwort führt zu einem Hinweis am Feld. Ältere Antworten dürfen eine neuere
Auswahl nicht ersetzen. Der lokale Vergleich verwendet denselben Gruppen-
oder Einzelbezug wie die Hauptkurve, auch in der Tabelle. Bei einer Gruppe
sind zusätzlich zu `transmittance_individual` die parallelen Arrays
`sample_n_individual` und `shade_horizon_individual` verfügbar. Die skalaren
Felder `shaded_fraction_individual`, `mean_transmittance_individual`,
`has_learned_data_individual` und `learned_bins_individual` beziehen sich nur
auf den gewählten Kanal. Die beiden neuen Arrays werden nicht aufgezeichnet.

### §18.4 Power-History-Karte

<a id="req-ui-0022"></a>
**REQ-UI-0022** · Die Verlaufskarte vergleicht zugelassene Messreihen mit zeitlich passenden Live- oder Archivwerten und zeigt Teilabdeckung und Abruffehler an.

[REQ-API-0009](requirements/API.md#req-api-0009) [REQ-API-0010](requirements/API.md#req-api-0010) [REQ-API-0011](requirements/API.md#req-api-0011) [REQ-API-0021](requirements/API.md#req-api-0021) [REQ-API-0023](requirements/API.md#req-api-0023) [REQ-API-0030](requirements/API.md#req-api-0030) [REQ-DIA-0041](requirements/DIA.md#req-dia-0041) [REQ-SEC-0007](requirements/SEC.md#req-sec-0007) [REQ-SEC-0008](requirements/SEC.md#req-sec-0008) [REQ-SEC-0009](requirements/SEC.md#req-sec-0009) [REQ-SEC-0011](requirements/SEC.md#req-sec-0011) [REQ-UI-0009](requirements/UI.md#req-ui-0009) [REQ-UI-0014](requirements/UI.md#req-ui-0014) [REQ-UI-0015](requirements/UI.md#req-ui-0015) [REQ-UI-0024](requirements/UI.md#req-ui-0024) [REQ-UI-0028](requirements/UI.md#req-ui-0028) [REQ-UI-0029](requirements/UI.md#req-ui-0029) [REQ-UI-0030](requirements/UI.md#req-ui-0030) [REQ-UI-0031](requirements/UI.md#req-ui-0031) [REQ-UI-0032](requirements/UI.md#req-ui-0032) [REQ-UI-0033](requirements/UI.md#req-ui-0033) [REQ-UX-0010](requirements/UX.md#req-ux-0010) [REQ-UX-0011](requirements/UX.md#req-ux-0011)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0009 · Unveränderte historische Archivbasis**

Die Archivantwort muss die gespeicherte DC-Kurve und exakt gespeicherte AC-Kurve mit der zugehörigen Herkunft ausgeben und einen Zonenwechsel als unverfügbar melden.

**Abnahme** Bei exakter gespeicherter AC-Kurve bleibt der AC-Wert trotz späterer η-Änderung identisch und bei abweichender Ausgabezeitzone fehlen Stunden, Tagessumme und Modulvergleich. (UC-0016)

**REQ-API-0010 · Belegte volle Ortstagsenergie**

Die Tagesenergie der Archivantwort muss eine vollständige Abdeckung aller Viertelstunden zwischen den Ortsmitternachten oder einen gleichwertigen Altbeleg ganzer UTC-Stunden voraussetzen.

**Abnahme** Bei DST mit 23 oder 25 Stunden zählen explizite Nullen zur vollständigen Reihe und eine einzige fehlende Viertelstunde verhindert die Tagessumme. (UC-0016)

**REQ-API-0011 · Optionale Kurzrevisionen**

Die Archivantwort darf bis zu 100 geänderte frische Folgeausgaben desselben Ortstags und derselben Konfiguration nur bei angeforderter Historie liefern.

**Abnahme** Zwei identische aufeinanderfolgende Werte erzeugen nur eine Revision und eine gleiche Anfrage ohne include_history enthält kein intraday_history. (UC-0016)

**REQ-API-0021 · Belegte Beobachtung in Kurzrevisionen**

Die Kurzrevisionshistorie muss Panelwetter nur mit zeitlich passender Herkunft aus der beobachteten früheren Ausgabe speichern.

**Abnahme** Eine neue belegte Beobachtung kann allein eine Revision auslösen, überholte oder ungültige Beobachtungen fehlen bei erhaltenem Prognosepunkt. (UC-0016)

**REQ-API-0023 · Teilweise verfügbare Altarchive**

Der Archivservice muss vorhandene stündliche Standortenergie ohne Modulmetadaten ausliefern und daraus keine modulbezogene Tagesenergie erfinden.

**Abnahme** Ein Altarchiv ohne Modulkurven behält die Standortstunden, während der modulbezogene Vergleich keine Tagessumme liefert. (UC-0016)

**REQ-API-0030 · Archivierte Tageswerte und Differenzen**

Die Archivantwort darf nur bei angeforderter Historie die tatsächlich veröffentlichten Tagesprognosen in kWh für AC und DC mit Ausgabezeit, Änderung zum vorigen angezeigten Stand und Herkunftshinweis liefern. Eine fehlende Nachtprognose darf sie weder aus der Kurve noch mit einem heutigen Wirkungsgrad rekonstruieren.

**Abnahme** Der erste verfügbare Wert bleibt ohne Delta. Aus identischen Tageswerten mit wechselnder Leistung entsteht kein weiterer Eintrag. Eine Änderung um 0,001 kWh bleibt sichtbar. Ein altes Archiv ohne Nachtwertepaar beginnt mit der ersten belegten Folgeausgabe. Nach dem Neustart stimmen Zeiten und Werte weiterhin. Ein Zonenwechsel sperrt die Ausgabe. (UC-0016)

**REQ-DIA-0041 · Belege für Änderungen der Tagesprognose**

Die Integration muss Änderungen der veröffentlichten Tageswerte nur bei gleicher Vergleichsserie, gleichem Modell und gleicher Version den belegbar veränderten Wetterdaten des Ortstags, dem aktiven Lernstand für Tageswerte oder beiden zuordnen. In allen anderen Fällen muss der Grund unbekannt bleiben.

**Abnahme** Ein Wechsel nur des Wetters, nur des Lernstands oder beider Eingaben liefert jeweils den passenden Hinweis. Ohne gültigen Beleg, bei Serienwechsel oder bei unveränderten Eingaben bleibt der Grund unbekannt. Intraday-Skalar, untrainierte oder in beiden Ausgaben ungenutzte Bias-Zellen, Änderungen außerhalb der Sonnenbahn und Wetteränderungen des Folgetags zählen nicht als Lernänderung. Eine neue Wetterklasse bei gleichen Koeffizienten liefert nur den Wetterhinweis. (UC-0016)

**REQ-SEC-0007 · Einzelrechte beim Messhistorienabruf**

Der Messhistorienabruf muss die Leserechte auf den Summensensor und jede konfigurierte Modulquelle getrennt prüfen und das Fenster auf acht Tage begrenzen.

**Abnahme** Eine verweigerte Einzelquelle erscheint weder in der Historie noch mit Namen oder Anzahl in der Antwort und eine geänderte Berechtigung wird beim folgenden Abruf wirksam. (UC-0016)

**REQ-SEC-0008 · Sofortiges Entfernen alter Messdaten**

Die Verlaufskarte muss beim Anlagen-, Datums- oder Zugriffswechsel bisherige Messdaten samt Legende und Tabelle bis zur erneuten Bestätigung entfernen.

**Abnahme** Nach einer Verweigerung am Tageswechsel bleibt die vorherige Messquelle unsichtbar und eine verspätete Ablehnung einer älteren Anfrage löscht keine inzwischen bestätigten Quellen. (UC-0016)

**REQ-SEC-0009 · Optionale Module ohne Messbindung**

Die optionale Modulantwort darf nur die tatsächlich archivierten Modulkurven und öffentliche Metadaten ohne interne Messbindungen ausgeben.

**Abnahme** Ohne include_planes fehlt der Modulblock und nach Aktivierung sind vorhandene Kurven sichtbar, aber keine privaten Bindungshashes oder Recorder-Reihen. (UC-0016)

**REQ-SEC-0011 · Berechtigte Quellenauskunft für DC-Summe**

Die Messquellenauskunft muss eine für den Benutzer lesbare passende und aktivierte DC-Summenentität der angeforderten Anlage voraussetzen.

**Abnahme** Berechtigter Zugriff auf die aktuelle Summe liefert nur erlaubte Quellen, fehlende Berechtigung und falsche oder deaktivierte Summe liefern unterschiedliche Fehlercodes. (UC-0016)

**REQ-UI-0009 · Modulmessung neben ausgegebener Prognose**

Die Verlaufskarte muss verfügbare Modulstunden als gestapelte Messenergie und passende Live- oder Archivprognose als getrennte Linie darstellen.

**Abnahme** Ein historischer Tag mit passenden Messreihen und archivierter Ausgabe zeigt die unverändert archivierte Linie mit Herkunft und ein Fehltreffer lässt die Linie mit Datums-Hinweis aus. (UC-0016)

**REQ-UI-0014 · Lokaler Kalender und UTC-Stunden**

Die Verlaufskarte muss Datum und Stunden anhand der HA-Zeitzone bestimmen und nur vollständige UTC-Stunden innerhalb des gewählten Ortstags vergleichen.

**Abnahme** In der Herbstumstellung sind beide gleich beschrifteten Ortsstunden über UTC unterscheidbar und eine von Ortsmitternacht geschnittene Stunde erscheint nicht als volle Vergleichsstunde. (UC-0016)

**REQ-UI-0015 · Wochenwerte nur aus gültigen Modulstunden**

Die Wochenansicht muss Tagesbalken aus denselben gültigen DC-Energiewerten wie die Tagesansicht bilden und unvollständige Messabdeckung als Teilsumme kennzeichnen.

**Abnahme** Eine Stunde mit Wert oberhalb der jeweiligen Modulgrenze wird vor Summierung entfernt und der aktuelle Teiltag wird nicht auf 24 Stunden extrapoliert. (UC-0016)

**REQ-UI-0024 · Wochenkurve aus belegtem Archiv**

Die Wochenkarte muss archivierte Tagesenergie nur bei belegter Tagesabdeckung anzeigen.

**Abnahme** Ein vollständig nachweisbarer Alttag erscheint, ein unvollständiges Archiv mit positiven Stundenwerten bleibt als Tageswert unbekannt. (UC-0016)

**REQ-UI-0028 · Nulldaten im Verlauf**

Die Verlaufskarte muss einen bestätigten Nullwert von einer Messlücke und einem nicht verfügbaren Prognosesensor unterscheiden.

**Abnahme** Bei 0 Wh bleibt die Stunde sichtbar. Eine fehlende Nachbarstunde und alte Attribute eines nicht verfügbaren Sensors liefern keinen Zahlenwert. (UC-0016)

**REQ-UI-0029 · Sprachunabhängige Sensorerkennung**

Die Verlaufskarte muss übersetzte Sensor-IDs über die eindeutige Kennung der Integration im Entitätsregister auflösen.

**Abnahme** Bei deutschen Entitätsnamen werden Gesamtleistung und Energie erkannt. Gleichartige Kennungen fremder Plattformen bleiben ausgeschlossen. (UC-0016)

**REQ-UI-0030 · Tagesabdeckung im Produktionsfenster**

Die Tageskarte muss abgeschlossene Stunden im belegten Produktionsfenster zählen und darin fehlende oder unvollständige Modulstunden sichtbar machen.

**Abnahme** 8 Module melden alle 7 Produktionsstunden trotz fehlender Nachtstunden. Eine fehlende Innenstunde oder vollständig fehlende Messung bei erwarteter Produktion erzeugt weiterhin einen Hinweis. (UC-0016)

**REQ-UI-0031 · Zeit der aktuellen Prognose**

Die aktuelle Linie muss die Berechnungszeit der angezeigten Kurve in Anlagenzeit verwenden.

**Abnahme** Bei unterschiedlichen Berechnungs- und HA-Änderungszeiten wird die Berechnungszeit gezeigt. Bei fehlendem Attribut wird die Quellenangabe ohne Zeit angezeigt. (UC-0016)

**REQ-UI-0032 · DC-Energie und belegte Messdauer im Verlauf**

Die Verlaufskarte muss die DC-Energie aus eindeutigen, gültigen, abgeschlossenen Fünfminutenwerten integrieren und gemeldete von vollständig belegten Stunden unterscheiden. Tages- und Wochenansicht müssen Teilwerte und Schätzungen aus älteren Stundenmitteln kennzeichnen.

**Abnahme** Bei acht Modulen mit neun gemeldeten und sieben vollständigen Produktionsstunden zeigt die Karte sieben vollständig belegte Stunden. Ein einzelner Wert von 120 W ergibt 10 Wh. Zwölf echte Nullwerte belegen 0 Wh. Lücken, Duplikate, unplausible oder offene Intervalle liefern keine Energie. Einzelne Stundenmittel ohne Feindaten bleiben als Schätzung mit unbekannter Abdeckung erkennbar. An Zeitumstellungstagen bleiben 23 bzw. 25 Stunden unterscheidbar. Ein Teilwert erlaubt keinen vollständigen Anlagenvergleich. (UC-0016)

**REQ-UI-0033 · Verlauf der Tagesprognose in der Karte**

Die Tagesansicht muss bei vergleichbarer Anlage den Verlauf auf Anforderung in Anlagenzeit mit UTC-Versatz, getrennten AC- und DC-Werten, Differenzen und verständlichen Eingabehinweisen zeigen. Die gewählte DC-Kurve muss dabei erhalten bleiben.

**Abnahme** Beim Aufklappen laden die Werte für den gewählten Tag. Die beiden 02:15-Uhr-Ausgaben am Herbstzeitwechsel sind unterscheidbar. Deutsch und Englisch, Tastaturfokus und eine schmale Ansicht bleiben nutzbar. Fehlende Werte und Abruffehler sind unterscheidbar. Nach Mitternacht, Rechte- und Ansichtswechsel kann eine alte Antwort keine fremden Werte einblenden. (UC-0016)

**REQ-UX-0010 · Getrennte Abrufzustände**

Die Verlaufskarte muss Zugriffsverweigerung, technische Fehler und erfolgreiche leere Antworten soweit unterscheidbar anzeigen und Fehler erneut abrufen können.

**Abnahme** Nach einer fehlgeschlagenen Wochenanfrage erscheint ein Fehlerhinweis und ein nachfolgender erfolgreicher Abruf stellt die Ansicht ohne Neuerstellung der Karte wieder her. (UC-0016)

**REQ-UX-0011 · Navigation über den Tageswechsel**

Die Verlaufskarte muss beim Tageswechsel dem aktuellen Ortstag nur in der Live-Ansicht folgen und einen manuell ausgewählten Alt-Tag erhalten.

**Abnahme** In einer am Tageswechsel offenen Live-Ansicht wird das alte Fenster geleert auch wenn ein Abruf läuft und eine offene historische Ansicht behält ihr Bezugsdatum. (UC-0016)

</details>

`custom:balcony-power-history-card` (`frontend/power_history_card.js`) zeigt im
Stil des Energie-Dashboards **gestapelte stündliche Balken der gemessenen
DC-Produktion je Modul** (aus den Recorder-Statistiken der
`actual_entity`-Sensoren), überlagert von einer **gestrichelten Prognoselinie**,
mit einem **Hover-Panel** je Stunde (Werte je Modul, Gesamt, Prognose). Die
Modulkanäle werden auch bei einem aktuellen Zustand `unavailable` über die Entry-Zuordnung des Summensensors ermittelt. `balcony_solar_forecast/measurement_sources` liefert die lesbaren Kanäle. `balcony_solar_forecast/measurement_history` prüft das Leserecht des Benutzers auf den Summensensor und auf jede einzelne Quelle und beschränkt die angeforderte Historie auf die konfigurierte Anlage. Eine Abfrage umfasst höchstens acht Tage und enthält nur einzeln zugelassene Modulreihen. Die Karte lädt das gewählte Fenster
alle fünf Minuten erneut, auch für vergangene Tage und Wochen. So werden
geänderte Zugriffsrechte berücksichtigt. Der gespeicherte Ausgabestand
bleibt dabei unverändert. `site_comparable` bestätigt, dass jeder Anlageebene
genau eine zugelassene Quelle entspricht und keine Statistik abgelehnt wurde.
Das Feld gibt keine Namen oder Anzahl zurückgehaltener Quellen preis und
ersetzt keinen Nachweis für einzelne Stunden. Bei abweichendem Messumfang
entfällt der Vergleich mit der Gesamtanlage. Nach einem Fehler verschwinden
die bisherigen Messwerte. Auch beim Tageswechsel entfernt die Karte nach
einer Zugriffsverweigerung sofort den alten Messumfang samt Legende und
Tabelle. Der Fehlerhinweis bleibt bis zur nächsten Aktualisierung sichtbar.
Fehlende Berechtigung, noch fehlende Statistiken
und technischer Ausfall werden soweit unterscheidbar getrennt angezeigt.

**Tages-/Wochennavigation** (karten-lokal, nicht persistiert): eine Kopfzeile
`◀ [Label] ▶` blättert den gewählten Tag (▶ deaktiviert am heutigen Tag); ein
**Tag|Woche**-Umschalter zeigt eine Wochenansicht mit sieben gestapelten
Tagesbalken. Das Fenster endet am gewählten Tag und springt in
7-Tages-Schritten.

**Messenergie und Abdeckung.** Neben den bisherigen Stundenmitteln in
`statistics` liefert `measurement_history` für jede zugelassene Quelle
`hourly_energy`. Jede Zeile enthält den Beginn der UTC-Stunde als `start`
in Unix-Millisekunden, die DC-Energie `wh` und die Anzahl `samples` der
gültigen abgeschlossenen Fünfminutenintervalle. Die Abfrage endet für
die Integration beim früheren Zeitpunkt aus angefordertem Ende und
Abfragezeitpunkt. Für jedes eindeutige Intervall im UTC-Raster zählt das
arithmetische Leistungsmittel in Watt geteilt durch zwölf. Minimum,
Mittelwert und Maximum müssen endlich, nichtnegativ und geordnet sein.
Es gilt dieselbe Rundungstoleranz wie bei der DC-Messprüfung. Das Maximum
darf die Modulgrenze `source_limits_w` nicht überschreiten. Ein mehrfach
vorhandenes Intervall entfällt vollständig. Eine Stunde mit ausschließlich
unbrauchbaren Fünfminutenwerten bleibt leer.

Zwölf gültige Intervalle belegen die volle Stunde, auch bei 0 Wh. Ein
bis elf Intervalle ergeben eine Teilsumme ohne Hochrechnung. Fehlen die
Fünfminutenstatistiken einer abgeschlossenen Stunde ganz, kann ein
eindeutiges, plausibles Stundenmittel als Schätzung für eine Stunde
dienen (`samples: null`). Bei einer älteren Antwort ohne `hourly_energy`
berücksichtigt die Karte auch aus `statistics` ausschließlich bereits
abgeschlossene Stunden als Schätzung. Solche Werte
belegen keine vollständige Stunde. Bei vorhandener Erweiterung bleibt
sie auch für Lücken maßgeblich.

Die Wochenansicht summiert dieselben Stundenwerte wie die Tagesansicht.
Nur ein vollständig belegter Ortstag erlaubt eine vollständige Tagessumme.
Wertetabelle und Diagrammabfrage markieren Teilsummen mit `*` und
geschätzte Werte sowie Summen mit Schätzanteil mit `≈`. Die Gesamtenergie
bleibt unbekannt, wenn ein angezeigtes Modul keinen Wert hat. Die
Prognose gilt für den gesamten Zeitraum. Ein Hinweis schränkt den
Vergleich mit Teilsummen ein.

**Zeitbezug.** Beim Wechsel des Ortstags verwirft die Live-Ansicht das
bisherige Fenster, auch bei laufendem Mess- oder Archivabruf. Bis zur neuen
Antwort bleiben die Werte leer. Beim Tageswechsel und bei der Navigation
verschwinden auch die bisherigen Messquellen, Legende und Tabelle, bis die
neue Abfrage den Zugriff bestätigt. Das gilt auch, wenn eine Aktualisierung
eine noch laufende Messabfrage desselben Zeitraums ersetzt.
Eine verspätete Ablehnung der vorigen
Abfrage verwirft keine inzwischen bestätigten Quellen.
Eine erst später geöffnete Wertetabelle
verwendet das Bezugsdatum ihrer Daten. Manuell gewählte vergangene Tage
bleiben beim Tageswechsel ausgewählt.

Messung, Live-Linie und Archiv verwenden dieselben vollen
UTC-Stunden, die vollständig im gewählten Ortstag liegen. Die Beschriftung
zeigt die lokale Startzeit einschließlich abweichender Minuten. Schneidet
eine Ortsmitternacht eine UTC-Stunde, entfällt diese Stunde. Ein Hinweis
erklärt die Einschränkung, die Woche markiert den Messwert als Teilsumme
und zeigt an diesem Tag keinen Vergleich mit der Ganztagesprognose.
Die Tagesabdeckung zählt nur abgeschlossene volle Stunden zwischen der ersten und letzten positiven gültigen Modulstunde oder positiven Stunde der sichtbaren vergleichbaren DC-Prognose. Sie nennt die Zahl der Stunden mit Werten aller angezeigten Module und die Zahl der vollständig belegten Stunden. Bei ausschließlich geschätzten Werten ist die vollständige Abdeckung unbekannt. Nullen gelten als gemeldet. Innenlücken bleiben sichtbar. Fehlende Nachtstunden außerhalb des Fensters lösen keine Warnung aus. Ohne belegtes Fenster meldet die Karte die unbekannte Abdeckung. Bei Lücken nennt sie die betroffenen Module und verweist auf den Recorder. Die Wochenbilanz bleibt unabhängig davon.

Bei unbekannter Live-Tagessumme bleiben gültige Stunden der Linie sichtbar. Sie begründen allein keine Warnung über fehlende Messungen. Die aktuelle Linie zeigt `computed_at` mit expliziter Zeitzone in Anlagenzeit. Bei fehlendem oder ungültigem Zeitpunkt erscheint nur die Herkunft. Die archivierte Linie zeigt weiter `issued_at`.

**Heute** beginnt mit der aktuellen Prognose. In der Tagesansicht lässt
sich bei vergleichbarer Messbasis die Nachtprognose für denselben Tag
aus dem Archiv wählen. Der Wechsel beeinflusst die Messwerte nicht.

**Vergangene Tage: as-issued statt Nachrechnen.** Im Tagesmodus zeigt die
gestrichelte Linie für vergangene Tage die Prognose **wie ausgegeben** aus dem
90-Tage-Ring (§16.2), gelesen über die schreibgeschützte Aktion
`get_issued_forecast`. Das ist die **tatsächlich archivierte Ausgabe**,
nie aus dem heutigen Lernstand nachgerechnet, sodass der Vergleich „ausgegeben
vs. gemessen" ehrlich bleibt. Fehlt ein archivierter Snapshot, **entfällt die
Linie** mit explizitem, datiertem Hinweis (inklusive „Archiv seit <Datum>" aus
dem `oldest_available`-Feld der Antwort); eine gezeichnete Linie trägt eine
Herkunftsangabe. Für die Archivkurve ist `issued_at` in der Anlagenzeit
maßgeblich. Die Planzeit um 01:30 Uhr ist kein Beleg für die Ausgabezeit.
Die letzte Aktualisierung der Anzeige ist ein eigener Zeitpunkt. Die
Wochenansicht überlagert je Tagesspalte eine gestrichelte Markierung auf Höhe der
Prognose-Tagessumme: vergangene Tage aus dem Ring, der heutige Tag aus der
Live-`wh_period`-Summe, Tage ohne Snapshot bleiben **ehrlich lückenhaft**.
Der Live-Tageswert erfordert einen verfügbaren Tageszustand und alle
Viertelstunden des aktuellen Ortstags einschließlich echter Nullwerte.
Fremde Zeitstempel zählen auch beim Timer-Abruf nach Mitternacht nicht.
Einzelne vollständige Stunden bleiben bei unbekannter Tagessumme sichtbar.

**Antwortvertrag `get_issued_forecast`** (gilt auch für §16.2 und §19):
Weicht die gespeicherte Ausgabezeitzone von der HA-Zeitzone ab, meldet
die Aktion `available: false` und `reason: time_zone_changed` ohne Stunden,
Tagessumme oder Modulvergleich. Archive ohne `issue_time_zone` folgen
weiterhin dem aktuellen lokalen Kalender.

`hourly_wh` (bedient/korrigiert) und `raw_hourly_wh` sind **explizit DC**.
Bei gespeicherter AC-Kurve liefert `hourly_wh_ac` die zum Ausgabezeitpunkt berechnete
Energie einschließlich Gruppen-Clipping (`ac_source: "snapshot"`). Ein gemeinsames
gespeichertes η hat die Quelle `snapshot`. Liegt die exakte AC-Kurve ohne einen
gemeinsamen Wirkungsgrad vor, sind `eta: null` und `eta_source: "unavailable"`.
Bei historischen Snapshots ohne AC-Kurve schätzt die Integration AC aus DC × η
(`ac_source: "reconstructed"`). Fehlt auch das historische η, verwendet sie den
aktuellen Standort-Schätzwert (`eta_source: "current"`). `cloud_class_by_hour`
(Day-ahead-Wetterklasse je Stunde) und `applied_factor_by_hour`
(`hourly_wh / raw_hourly_wh`, Stunden mit raw ≈ 0 ausgelassen) machen die
angewandte Korrektur sichtbar. Bei neuen Ausgaben ergänzt
`forecast_regime_by_hour` die Wetterlage nach §8 für gültige Stunden des
angefragten Ortstages. Der Wert `changing` setzt einen archivierten
Wechsel voraus. Fehlende oder widersprüchliche Details werden ausgelassen.
Ein Fehltreffer ist **kein Fehler**.

Für neue Archive ist die Tagesabdeckung ausdrücklich gespeichert. Die Antwort
enthält `daily_wh` auf DC-Basis und `daily_coverage` mit `complete`,
`incomplete` oder `unknown`. Eine vollständige lokale Tagesenergie umfasst
alle Viertelstunden zwischen den beiden Ortsmitternachten. Ein älteres Archiv
liefert ebenfalls einen Tageswert, wenn jede zum Kalendertag gehörende UTC-Stunde
einen positiven Abdeckungsnachweis und einen DC-Wert hat und die Stunden den
ganzen Tag abgrenzen. Das gilt auch für 23- und 25-Stunden-Tage. Bei einer
gebrochenen UTC-Stundengrenze braucht der Tageswert die Viertel an der
Ortsmitternacht. Ohne bestätigte Abdeckung lässt die Wochenansicht diese
Tagesprognose aus. Unvollständige Wetterstunden fehlen auch in den
archivierten Modulkurven.

`include_history: true` liefert bei vorhandenen Änderungen zusätzlich
`intraday_history` aus dem 90-Tage-Archiv. Nach der Nachtarchivierung
werden je Ortstag die letzten 100 geänderten, frischen Ausgaben derselben
Konfiguration und derselben bei Nachtarchivierung fixierten Zeitzone
mit Ausgabezeit, DC- und AC-Tagesprognose, momentaner
DC- und AC-Prognoseleistung und Intraday-Faktor aufbewahrt. Identische
Folgewerte entfallen. Der optionale Block `panel_weather` hält
`state`, `reason`, `forecast_class`, bei neuen Einträgen `forecast_regime`,
`persistent_damping`, `fog_likely`,
`sampled_at`, `captured_at`, `reference_issued_at` und die prozesslokale
`forecast_generation` der beobachteten Referenz fest. Diese kann der
vorherigen Ausgabe entsprechen. Die Stichprobe muss nach der Archivierung
am gleichen Ortstag liegen und bei Ausgabe höchstens 90 Sekunden alt sein.
Referenzausgabe, Stichprobe, Erfassung und neue Ausgabe müssen zeitlich
geordnet sein. Allein geänderte Beobachtungszeiten erzeugen keine Revision.
Die Beobachtung beeinflusst die Prognose nicht. Es werden keine Messreihen oder vollständigen
Kurven pro Revision gespeichert. Änderungen im RAM nutzen die regulären
Speicherungen und den Flush (§16.3). Bei einem abrupten Stromausfall
können jüngste Revisionen fehlen. Die ursprüngliche Nachtkurve bleibt
unverändert. Ohne Anforderung fehlt das Feld.

Bei `include_planes: true` und vorhandenem Parallelversuch liefert
`shadow_trial` zusätzlich `model`, `basis`, `computed_at` und `hourly_wh`
mit den beiden DC-Stundenkurven M4 und M8. Die Veröffentlichung einer
Kurve belegt noch keine erfolgreiche Messwertzuordnung. Interne
Messbindungen und Messreihen bleiben aus der Antwort ausgeschlossen.

Bei einem v1-Snapshot liefert `hourly_wh` die erhaltene historische DC-Punktkurve mit `curve_source: "legacy"`. Die separate RAW-Referenz und daraus berechnete Korrekturfaktoren bleiben leer. Bei `include_planes: true` enthält `per_plane` je stabiler Ebenenkennung die tatsächlich archivierten DC-Stundenkurven `raw_wh`, `slow_wh` und `corrected_wh` des gewählten lokalen Tags, soweit vorhanden.

**Kalender und Fehler.** Das ausgewählte historische Datum bleibt über Mitternacht erhalten. Die Liveansicht folgt dem aktuellen lokalen Tag. Tagesgrenzen, Archivdatum und Buckets richten sich
nach `hass.config.time_zone`. Sommerzeitwechsel ergeben 23 bzw. 25 tatsächliche
Stunden; doppelte Herbststunden sind mit UTC-Offset unterscheidbar.
Leere oder beschädigte Archivkurven ergeben keine vollständige Tagessumme.
Boolwerte, Leerstrings, negative und nichtendliche Energiewerte bleiben fehlend;
explizite endliche Nullwerte sind gültig. Der
Wochen-Cache speichert nur bestätigte vorhandene/fehlende Snapshots, keine
Transportfehler. Fehler bleiben sichtbar und werden bei der nächsten
Aktualisierung bzw. beim nächsten Besuch erneut versucht. Recorderfehler sind
von einer erfolgreichen leeren Antwort unterscheidbar. Bleiben alte Daten
sichtbar, zeigt die Karte deren letzte erfolgreiche Aktualisierung.

Bei `include_history: true` enthält `daily_revisions` die veröffentlichten
Tagesprognosen in zeitlicher Folge, sofern mindestens ein Stand belegt ist.
Die Nachtarchivierung hält zusätzlich zur Kurve die beiden tatsächlich
veröffentlichten Tageswerte fest. Die Berechnung und die Ausgabe müssen
zum angefragten Ortstag gehören und der Tag muss vollständig abgedeckt sein.
Die Tagessumme der Kurve kann durch die Intraday-Korrektur abweichen.
Ohne gespeichertes Nachtwertepaar beginnt der Verlauf mit der ersten
erhaltenen Folgeausgabe. Für ein v1-Archiv entfällt der Verlauf.

Jede Zeile enthält `issued_at` in UTC, `energy_today_kwh_ac` für AC,
`energy_today_kwh` für DC und die Differenzen `delta_ac_kwh` und
`delta_dc_kwh` zum vorherigen angezeigten Stand. Die erste Zeile trägt
`kind: night` oder ohne Nachtwert `kind: initial` und beide Differenzen
sind `null`. Weitere Zeilen tragen `kind: revision`. Aus den höchstens
100 Folgepunkten erscheinen nur Änderungen mindestens eines Tageswerts,
auch unterhalb der Prüfschwelle des Kurven-Audits. Der Zähler bleibt
unverändert.

`reason` bezeichnet geänderte Eingaben. `weather` steht für die Wetterdaten
des Ortstags, `learner` für den wirksamen Lernstand der Tagesprognose und
`mixed` für beides. Bei fehlenden, unveränderten oder unvergleichbaren
Belegen gilt `unknown`, auch beim ersten Wert. Der Vergleich setzt dieselbe
Konfigurationsserie, denselben Modellvertrag und dieselbe Integrationsversion
voraus. Der Bias-Vergleich prüft gleiche Zellenschlüssel in beiden Ständen.
Er berücksichtigt die trainierten Koeffizienten, die in mindestens einem
Stand mit positivem Gewicht zu einem nichtneutralen Faktor einer
Viertelstunde mit positiver Tagesprognose beitragen. Das schließt die
Übergänge zwischen den solaren Tagesabschnitten ein. Eine wetterbedingt
andere Zellenauswahl allein gilt als Wetteränderung. Für die Shademap
zählen die wirksamen Transmissionsgrade der Ebenen entlang der Sonnenbahn
des Ortstags über dem Horizont, unabhängig von der Direktstrahlung.
Hinzu kommt der verwendete gelernte Wirkungsgrad. Intraday-Faktor und
Prognosebänder zählen nicht dazu. Die privaten Prüfmerkmale bleiben im
Archiv. Die Hinweise beziffern keinen Ursachenanteil.

Bei aktivierter Prognose und vergleichbarer Messbasis lädt die Tagesansicht
den Verlauf beim Aufklappen für das ausgewählte Datum. Sie zeigt die
Ausgabezeit mit UTC-Versatz in Anlagenzeit, die Differenz je Eintrag sowie
die gesamte Änderung seit der Nachtprognose oder dem ersten belegten Wert.
Die Auswahl der gestrichelten DC-Linie bleibt davon unabhängig.

### §18.5 Auslieferung und Registrierung

<a id="req-rel-0011"></a>
**REQ-REL-0011** · HA erhält versionierte lokale Kartenressourcen im Storage-Modus und im YAML-Modus einen Hinweis zur manuellen Registrierung.

[REQ-REL-0006](requirements/REL.md#req-rel-0006) [REQ-REL-0009](requirements/REL.md#req-rel-0009) [REQ-REL-0013](requirements/REL.md#req-rel-0013)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-REL-0006 · Versionierte Ressourcen**

Die Integration muss beide lokalen Karten im Storage-Modus als versionierte Lovelace-Modulressourcen registrieren.

**Abnahme** Eine leere Ressourcenliste erhält genau die beiden Karten mit Versionsparameter und eine bereits passende Ressource wird nicht erneut geschrieben. (UC-0016)

**REQ-REL-0009 · Fehlertolerante Auslieferung**

Die Kartenregistrierung muss im YAML-Modus einen manuellen Hinweis melden und Fehler beim Registrieren ohne Setup-Abbruch protokollieren.

**Abnahme** Im YAML-Modus wird die Ressourcenliste nicht verändert und eine erzwungene Ausnahme bei der Registrierung verhindert das Setup nicht. (UC-0016)

**REQ-REL-0013 · Aufrufbare Kartenmethoden**

Die lokal ausgelieferten Karten müssen ihre Methoden beim Anlegen einer Instanz aufrufbar lassen.

**Abnahme** Kein gleichnamiges Datenfeld verdeckt eine Klassenmethode. (UC-0016)

</details>

Beide Karten werden unter dem gemeinsamen statischen Prefix
`/balcony_solar_forecast/frontend/` ausgeliefert und in `_frontend._CARDS`
geführt. Im **Lovelace-Storage-Modus** werden sie beim Start automatisch je als
Dashboard-Ressource (Modul-Typ) registriert, sodass sie direkt im Kartenwähler
erscheinen; jede Ressourcen-URL ist per `?v=<INTEGRATION_VERSION>`
cache-gebustet. Die Hilfsmodule `card_data.js`, `card_ui.js`,
`site_calendar.js` und `forecast_summary.js` übernehmen denselben
Versionsparameter und werden statisch mitgeliefert, aber nicht als eigene
Lovelace-Ressourcen registriert. Im **YAML-Modus** wird
statt der Registrierung ein INFO-Hinweis mit den manuell einzutragenden
Ressourcenzeilen geloggt.

Die Registrierung ist ein Zusatznutzen, **nie ein Setup-Blocker**: jeder Fehler
wird geschluckt und protokolliert. Der opt-in-ApexCharts-Pfad
(`dashboards/shade_profile_apexcharts.yaml`, `custom:apexcharts-card`) bleibt das
einzige bewusst optionale HACS-Artefakt; Details in `docs/DASHBOARD.md`.

## §19 Aktionen (Services): Inventar, Registrierung, Lese-/Schreibgrenze

<a id="req-api-0020"></a>
**REQ-API-0020** · HA registriert die Aktionen einmal und prüft je Aufruf Einzelziel oder Anlagenfilter, Antwortmodus und erforderliche Adminrechte vor Zugriff.

[REQ-API-0006](requirements/API.md#req-api-0006) [REQ-API-0012](requirements/API.md#req-api-0012) [REQ-API-0013](requirements/API.md#req-api-0013) [REQ-API-0014](requirements/API.md#req-api-0014) [REQ-API-0015](requirements/API.md#req-api-0015) [REQ-API-0016](requirements/API.md#req-api-0016) [REQ-API-0025](requirements/API.md#req-api-0025) [REQ-API-0026](requirements/API.md#req-api-0026) [REQ-API-0027](requirements/API.md#req-api-0027) [REQ-BST-0050](requirements/BST.md#req-bst-0050) [REQ-DIA-0040](requirements/DIA.md#req-dia-0040) [REQ-LRN-0073](requirements/LRN.md#req-lrn-0073) [REQ-SEC-0010](requirements/SEC.md#req-sec-0010) [REQ-SEC-0014](requirements/SEC.md#req-sec-0014) [REQ-SEC-0016](requirements/SEC.md#req-sec-0016) [REQ-STO-0018](requirements/STO.md#req-sto-0018) [REQ-UX-0013](requirements/UX.md#req-ux-0013)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-API-0006 · Einmalige Aktionsregistrierung**

Die Integration muss alle elf Aktionen unabhängig von geladenen Einträgen einmal in async_setup registrieren.

**Abnahme** Zwei Setup-Aufrufe registrieren weiterhin genau elf Aktionen und die Handler melden bei fehlender Anlage ihre fachlich definierte Antwort. (UC-0007)

**REQ-API-0012 · Eindeutiges Einzelziel**

Einzelziel-Aktionen müssen bei mehreren Anlagen eine gültige explizite Entry-ID verlangen und Zielprobleme als ServiceValidationError melden.

**Abnahme** Mit zwei Einrichtungen ohne Entry-ID liefert die Importaktion einen verständlichen Validierungsfehler und ohne Einrichtung schlägt ein Bootstrap mit derselben Fehlerklasse fehl. (UC-0007)

**REQ-API-0013 · Anlagenfilter für Fan-out-Leser**

get_forecast und dump_shademap müssen je erreichbare Anlage antworten und eine optionale Entry-ID als Filter verwenden.

**Abnahme** Bei zwei Anlagen liefert die unfiltrierte Antwort beide Schlüssel und ein unbekannter Filter liefert eine leere entries-Map ohne Ausnahme. (UC-0007)

**REQ-API-0014 · Isolierte Fehler in Shademap-Dumps**

dump_shademap muss Fehler und fehlende Leseunterstützung je Anlage in der Antwort darstellen, ohne die restliche Antwort zu verwerfen.

**Abnahme** Von zwei Anlagen bleibt die fehlerfrei gelesene Antwort erhalten, während ein werfender Getter beim anderen Eintrag error und leere channels ergibt. (UC-0007)

**REQ-API-0015 · Antwortmodi**

Die Aktionsregistrierung muss den in der SPEC zugeordneten Antwortmodus ONLY oder OPTIONAL für jede Aktion verwenden.

**Abnahme** run_bootstrap erfordert eine Antwort und import_bootstrap erlaubt optional eine Antwort, wobei der Test die hinterlegten SupportsResponse-Werte der registrierten Handler ausliest. (UC-0007)

**REQ-API-0016 · Lesende Prüfaktionen**

Die ONLY-Aktionen müssen ohne Änderung von Lernzustand, Auswahl und Store arbeiten, ausgenommen der ausdrücklich importierende Bootstrap.

**Abnahme** Eine Archivabfrage, ein get_shade_profile und ein review_dc_day beantworten ihre gewählte Anlage ohne Speicheränderung und der Vorschau-Bootstrap belässt den früheren Lernstand. (UC-0007)

**REQ-API-0025 · Fehlertolerante Polardaten**

Der Polarexport muss lesbare Schattenzellen nach ihrer Winkelposition aufbereiten und unbrauchbare Einträge isolieren.

**Abnahme** Ungültige Zellschlüssel oder nicht konvertierbare Werte verursachen keinen Abbruch. Gültige Einträge bleiben nach Bin-Mitte sortiert. (UC-0014)

**REQ-API-0026 · Archivlücken und Altstände**

Der Archivabruf muss fehlende Tage als nicht verfügbar melden und bei Altdaten ohne korrigierte Reihe den gespeicherten Rohwert verwenden.

**Abnahme** Ein Fehltreffer meldet bei vorhandenem Bestand den ältesten verfügbaren Tag. Bei einem Rohwert von null entfällt der Quotient. (UC-0007)

**REQ-API-0027 · Ungültige Leseziele**

Eine Einzelabfrage muss eine ungültige Datumsangabe, eine unbekannte Modulwahl oder eine fehlende Funktion der Zielanlage vor der Berechnung ablehnen.

**Abnahme** Bei ungültigem Datum startet kein Profilaufbau. Unbekannte Module ergeben eine Meldung mit zulässigen Namen und nicht unterstützte Abfragen einen Aktionsfehler. (UC-0007)

**REQ-BST-0050 · Eindeutige Importquelle**

Die Importaktion muss genau eine Quelle akzeptieren und deren Inhalt als JSON-Objekt an die unterstützte Zielanlage übergeben.

**Abnahme** Eine Objektübergabe und dasselbe Objekt als JSON liefern dieselben Daten. Mehrere Quellen, Nichtobjekte, Syntaxfehler und nicht unterstützte Ziele werden abgewiesen. (UC-0012)

**REQ-DIA-0040 · Wertungs- und Kalibrierungsnachweise für einen AC-Tag**

Die nur lesende Adminaktion `review_ac_day` muss gespeicherte AC-Wertungen und nachweisbare η-Beteiligung getrennt von der erneuten Prüfung der heute verfügbaren Messpaare zeigen.

**Abnahme** Abweichende nachträgliche Messungen lassen den gespeicherten AC-Score und Lerndaten unverändert. Bei fehlender Ausgabe oder fehlender AC-Bindung der Prognose bleiben separat quellengebundene Belege sichtbar. Ohne passenden Trainingsnachweis bleibt die damalige η-Beteiligung ungeklärt. Die Paarprüfung benennt fehlende Stunden, zu geringe Last, Nähe zum AC-Limit und Werte außerhalb des η-Bands. (UC-0013)

**REQ-LRN-0073 · Begrenzte Bias-Rücksetzung**

reset_day_ahead_bias darf ausschließlich die gelernten θ-Zellen löschen.

**Abnahme** Nach Reset sind die θ-Zellen leer und Shademap, Konfigurationsschalter, Driftzustand und Rücksetzring entsprechen dem früheren Stand. (UC-0015)

**REQ-SEC-0010 · Adminprüfung vor Ressourcenzugriff**

Die sechs administrativen Aktionen müssen Benutzer ohne HA-Adminrecht vor Datei-, Recorder- oder Netzwerkzugriff abweisen.

**Abnahme** Ein expliziter Benutzer ohne Adminrechte erreicht weder den jeweiligen Handler noch einen Resourcezugriff und die Adminliste der SPEC stimmt mit der Registrierung überein. (UC-0007)

**REQ-SEC-0014 · Freigegebene Importdatei**

Der Dateiimport muss die HA-Pfadfreigabe beachten und Lesefehler melden.

**Abnahme** Ein verweigerter Pfad wird vor dem Lesen abgelehnt. Eine nicht lesbare Datei löst keinen Import aus. (UC-0012)

**REQ-SEC-0016 · Zielbindung der DC-Tagesprüfung**

Die DC-Tagesprüfung muss nach einem Anlagenwechsel während des Abrufs das Ergebnis verwerfen und interne Fehlerdetails zurückhalten.

**Abnahme** Ein ausgetauschter Coordinator löst einen Validierungsfehler aus. Bei einem internen Fehler enthält die Antwort keine vertraulichen Ausnahmetexte. (UC-0007)

**REQ-STO-0018 · Rücksetzpunkt vor Lernersatz**

Importierender Bootstrap und Dateiimport müssen den bisherigen Lernstand vor Übernahme in dem von rollback_learners verwendeten Ring sichern.

**Abnahme** Nach bestätigtem Import kann die Standardrücksetzung den unmittelbaren früheren Stand von Bias, Shademap und Quantilen wiederherstellen. (UC-0007)

**REQ-UX-0013 · Lokalisierte Aktionen**

Die ausgelieferten Aktionsbeschreibungen müssen konsistente deutsche und englische Schlüssel und gültige Symbole für deklarierte Aktionen verwenden.

**Abnahme** Die Übersetzungen enthalten get_forecast und die verwendeten Aktionssymbole gehören zu bekannten Aktionen und verwenden das MDI-Präfix. (UC-0007)

</details>

Die Aktionen sind über die SPEC verteilt bei ihrem jeweiligen Thema definiert;
dieser Abschnitt ist das **vollständige Inventar** und der Einstieg. Er
beschreibt keine eigene Semantik — bei Abweichung gilt der verlinkte
Fachabschnitt.

**Registrierung (verbindlich):** alle Aktionen werden **einmal in `async_setup`**
registriert (`_services.async_register_services`, HA-Quality-Scale
`action-setup`) — unabhängig vom Ladezustand eines Config-Entries. Ein Aufruf
läuft dadurch nie in „Service not found"; jeder Handler löst sein Ziel erst zur
Aufrufzeit aus `hass.data[DOMAIN]` auf. Jede Aktion nimmt ein optionales
`entry_id`. Für die Ziel-Auflösung gibt es genau **zwei** Muster, und sie
unterscheiden sich im Fehlerbild:

- **Einzelziel-Aktionen** (`import_bootstrap`, `rollback_learners`,
  `reset_day_ahead_bias`, `install_dashboard`, `suggest_shade_groups`,
  `get_shade_profile`, `get_issued_forecast`, `review_dc_day`, `review_ac_day`,
  `review_forecast_leads`, `run_bootstrap`) lösen über
  `_resolve_single_coordinator` genau **einen** Coordinator auf und verlangen bei
  mehreren Anlagen ein explizites `entry_id`. Das betrifft **alle schreibenden**
  Aktionen und zusätzlich die lesenden, die sich auf genau eine Anlage beziehen
  müssen. Kein Entry eingerichtet, unbekanntes `entry_id` oder mehrere Anlagen
  ohne `entry_id` ⇒ `ServiceValidationError` mit Klartext, nie ein Traceback.
- **Fan-out-Leser** (`get_forecast`, `dump_shademap`) lösen **nicht** auf: sie
  iterieren über `hass.data[DOMAIN]` und antworten je Anlage unter
  `entries[<entry_id>]`; ein übergebenes `entry_id` wirkt hier als **Filter**,
  nicht als Pflichtangabe. Ist kein Entry eingerichtet (oder filtert `entry_id`
  alles weg), ist die Antwort das **leere** `{"entries": {}}` — **kein Fehler**.
  Ein Read oder Dump darf ein Dashboard oder eine Diagnose nicht mit einer
  Exception abbrechen. `dump_shademap` kapselt zusätzlich **jeden Entry einzeln**
  (`_services._dump_one`): ein Coordinator ohne `get_shademap_state` liefert
  `{"channels": {}, "available": false}`, eine Ausnahme beim Auslesen
  `{"channels": {}, "error": <repr>}` **innerhalb** der Antwort statt als
  geworfener Fehler. Konsumenten dieser beiden Aktionen prüfen also auf eine
  leere bzw. je Entry als fehlerhaft markierte Antwort, nicht auf eine Exception.

Die Antwortspalte nennt den `SupportsResponse`-Modus (`SupportsResponse.ONLY`
bzw. `OPTIONAL`).

| Aktion | Antwort | Wirkung | Definition |
|---|---|---|---|
| `get_forecast` | `ONLY` | servierte Kurve (15-min + stündlich), Bänder nur wenn vorhanden — inkl. `band_source`/`band_source_by_day` | §14.4, §11.2 |
| `review_ac_day` | `ONLY` | Admin, abgeschlossenen AC-Tag und Messwege aus Archiv und Recorder prüfen, ohne Speicherung | §15.2 |
| `review_forecast_leads` | `ONLY` | Admin, lokale Vorlaufdaten eines abgeschlossenen Ortstags exportieren | §15.2 |
| `review_dc_day` | `ONLY` | Admin, geschlossenen DC-Tag aus Archiv und Recorder prüfen, ohne Speicherung | §15.2 |
| `get_issued_forecast` | `ONLY` | eingefrorene **as-issued**-Tageskurve aus dem 90-Tage-Ring (DC + `hourly_wh_ac`, `cloud_class_by_hour`, `applied_factor_by_hour`); Fehltreffer ist kein Fehler | §18.4, §16.2 |
| `get_shade_profile` | `ONLY` | Verschattungsprofil für Modul/Datum **ohne** Änderung der Live-Auswahl und ohne den Memo zu verdrängen | §17, §18.3 |
| `dump_shademap` | `ONLY` | gelernte Schattenkarte als Polartabelle je Kanal (visuelle Prüfung gegen bekannte Hindernisse) | §9.1 |
| `suggest_shade_groups` | `ONLY` | datengetriebener Gruppierungsvorschlag + Ähnlichkeitsmatrix + aktuelle Gruppierung | §9.3 |
| `run_bootstrap` | `ONLY` | In-Process-Re-Bootstrap mit der Live-Config; **`dry_run` Default `true`** | §12.2 |
| `import_bootstrap` | `OPTIONAL` | Vorschau mit `dry_run: true`, sonst Ersatz je zugelassenem Lernbereich mit Rollback-Snapshot | §12.5 |
| `rollback_learners` | `OPTIONAL` | Bias + Shademap + Quantile gemeinsam aus dem Snapshot-Ring zurücksetzen (nur Zustand, keine Schalter) | §9.8, §16.2 |
| `reset_day_ahead_bias` | `OPTIONAL` | alle gelernten θ-Zellen löschen; die Kurve fällt sofort auf Physik + Shademap | §9.5 |
| `install_dashboard` | `OPTIONAL` | Observability-Dashboard mit den echten Entity-IDs schreiben (Marker-Gate, idempotent) | §18.2 |

**Berechtigungen.** Für `review_dc_day`, `review_ac_day`, `review_forecast_leads`, `run_bootstrap` einschließlich Probelauf,
`import_bootstrap`, `rollback_learners`, `reset_day_ahead_bias` und
`install_dashboard` gilt der HA-Adminvertrag. Ein unbekannter oder nicht
administrativer Benutzer wird vor Datei-, Recorder- und Netzwerkzugriff
abgewiesen. HA-interne Aufrufe ohne Benutzer-ID folgen dem HA-Standard.

**Lese- vs. Schreibgrenze:** die `ONLY`-Aktionen sind — mit Ausnahme von
`run_bootstrap` mit `dry_run: false` — **rein lesend** und dürfen weder
Lernzustand noch Auswahl noch Store verändern. Die beiden Aktionen, die
Lernzustand **ersetzen** (`import_bootstrap` und `run_bootstrap` im
Import-Modus), legen vorher einen Rollback-Snapshot ab; `rollback_learners` liest
aus demselben Ring. `reset_day_ahead_bias` ist bewusst ein **gezielter** Eingriff:
es löscht nur die θ-Zellen und lässt Schalter, Shademap, Drift-Zustand und den
Rollback-Ring unberührt.

`review_ac_day` verlangt `date` im Format JJJJ-MM-TT, bei mehreren Anlagen zusätzlich `entry_id`. Die Antwort unter `result` enthält den Tagesstatus und bei prüfbarer Quelle die AC-Stundenwerte. `calibration.recorded` meldet `trained` nur mit passender gespeicherter Quelle und Tagesmarke, sonst `unverified`. Ohne archivierte Ausgabe oder ohne AC-Bindung der Prognose bleibt die erneute AC-Tagesprüfung gesperrt. Erhaltene Wertungs- und Trainingsbelege werden anhand ihrer jeweils eigenen Quellenbindung angezeigt. Ein vorhandener Ausreißer des Tagesmedians wird separat ausgewiesen. `calibration.pair_check` zeigt die aktuelle Prüfung vollständiger Stunden auf Mindestlast, Abstand zum Gruppenlimit und η-Band. Diese Prüfung belegt keine damalige Lernentscheidung. Die Aktion ändert weder Messungen noch Training oder Wertung und liest keine externen Dienste.

`review_forecast_leads` verlangt ebenfalls `date` und bei mehreren Anlagen
`entry_id`. Unter `result` stehen Datum und Status. Bei belegtem Zieltag
folgen `schema_version: 1`, `evidence`, `checksum` und `summary`.
Der Tag muss auch in der ursprünglichen Anlagenzeitzone beendet sein.
`missing_capture` bedeutet fehlende Aufzeichnung. Es gibt keinen nachträglichen
Abruf von Wetter oder Recorder und keine Änderung gespeicherter Lerndaten.

## §20 Konventionen und Inbetriebnahme-Checkliste

<a id="req-cfg-0055"></a>
**REQ-CFG-0055** · Konfigurierte Ebenen verwenden einheitliche Winkel und werden bei der Inbetriebnahme an einem klaren Tag geprüft.

[REQ-CFG-0045](requirements/CFG.md#req-cfg-0045)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-CFG-0045 · Einheitliche Winkel für die Inbetriebnahme**

Die Anlagengeometrie muss Azimut ab Nord im Uhrzeigersinn und Neigung ab der Horizontalen ausdrücken.

**Abnahme** Ein senkrechtes Südmodul ist mit Azimut 180° und Neigung 90° eindeutig konfiguriert. (UC-0019)

</details>

### §20.1 Azimut

<a id="req-geo-0019"></a>
**REQ-GEO-0019** · Azimut zählt intern ab Nord im Uhrzeigersinn und bleibt bei der Interpolation über den Norddurchgang konsistent.

[REQ-GEO-0011](requirements/GEO.md#req-geo-0011) [REQ-GEO-0013](requirements/GEO.md#req-geo-0013)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0011 · Nordbezogener Azimut**

Der Kern muss alle Azimute mit 0° im Norden und zunehmenden Werten im Uhrzeigersinn verarbeiten.

**Abnahme** Eine Interpolation zwischen 350° und 10° verläuft über Nord und der lokale südliche Sonnenmittag liegt bei ungefähr 180°. (UC-0019)

**REQ-GEO-0013 · Geometrische Azimutkonsistenz**

Der Transpositionskern muss Sonnen- und Ebenenazimut im gemeinsamen Nord-System geometrisch vergleichen.

**Abnahme** Eine Ebene mit 25° Azimut erhält bei einer passenden nordöstlichen Morgensonne Direktlicht und bei gegenüberliegender Sonne keinen Direktstrahlungsanteil. (UC-0019)

</details>

Es gibt genau **eine interne Konvention: 0 = Nord, im Uhrzeigersinn**
(90 = Ost, 180 = Süd, 270 = West). Sie gilt überall im Kern, in der
Konfiguration und in dieser SPEC. Umgerechnet wird **ausschließlich an API- und
Importgrenzen**, und **jede** solche Grenze trägt einen eigenen Unit-Test.

| Kontext | Konvention |
|---|---|
| Standort / SPEC / intern | **0 = N, 90 = O** |
| Open-Meteo GTI-Parameter | 0 = S, −90 = O |
| PVGIS `printhorizon` | 0 = S, −90 = O |

Keine dieser Fremdkonventionen schlägt in den Kern durch: ein Wert, der die
Grenze passiert, ist danach 0 = Nord.

### §20.2 Neigung

<a id="req-geo-0020"></a>
**REQ-GEO-0020** · Die Neigung zählt von der Horizontalen bei 0° bis zur senkrechten Fassade bei 90°.

[REQ-GEO-0012](requirements/GEO.md#req-geo-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-GEO-0012 · Neigung gegen die Horizontale**

Die Modulneigung muss 0° als horizontal und 90° als senkrecht interpretieren.

**Abnahme** Bei Neigung null entspricht der Einfallswinkel-Kosinus dem Sinus der Sonnenhöhe und 90° modelliert eine senkrechte Fassade. (UC-0019)

</details>

Neigung ist gegen die **Horizontale** gemessen: 0 = flach liegend, **90 =
senkrecht** (fassadenparallel).

### §20.3 Inbetriebnahme-Checkliste (klarer Tag)

<a id="req-qua-0031"></a>
**REQ-QUA-0031** · Nach Erstaufbau oder Geometrieänderung prüft der Betreiber Peak-Reihenfolge, Abschattung, Nachtwerte und an zwei bis drei Sonnenständen höchstens 20 % Kanalabweichung.

[REQ-QUA-0012](requirements/QUA.md#req-qua-0012)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-QUA-0012 · Prüfung am klaren Tag**

Die Inbetriebnahme muss nach Erstkonfiguration und jeder Geometrieänderung eine manuelle Prüfung von Spitzenreihenfolge, Abschattung, Kanalleistung und Nachtverhalten umfassen.

**Abnahme** An einem klaren Tag folgen die Spitzen der jeweiligen Ostausrichtung, Südausrichtung und Westausrichtung, Hindernis-Cutoffs sind sichtbar, für zwei bis drei Sonnenstände beträgt die Kanalabweichung höchstens 20 % und nachts liegt die Ausgabe bei null. (UC-0019)

</details>

Pflicht nach der Erstkonfiguration und nach **jeder** Geometrieänderung. An
einem klaren Tag prüfen:

1. **Peak-Zeiten je Ebene** in plausibler Reihenfolge (Ost-Ebenen früh, Süd um
   den wahren Mittag, West-Ebenen am Nachmittag).
2. **Nachmittags-Cutoff sichtbar**, wo ein Hindernis konfiguriert ist.
3. **Modellierte vs. gemessene Kanalleistung** an 2–3 Sonnenständen innerhalb
   **±20 %**.
4. **Kein Output nachts**, plausible Winterflaute.

## §21 Qualitätssicherung: Referenzvektoren, Anker und maschinelle Wächter

<a id="req-qua-0032"></a>
**REQ-QUA-0032** · Getrennte Testtage, vergleichbare Messintervalle, Referenzvektoren und Vertragswächter sichern die Bewertung ab. Die Werkzeugtests prüfen Installation, isolierten Browserstart, Freigabe am validierten Stand und Abweichungen von der Typfehler-Baseline.

[REQ-EVA-0027](requirements/EVA.md#req-eva-0027) [REQ-EVA-0028](requirements/EVA.md#req-eva-0028) [REQ-EVA-0029](requirements/EVA.md#req-eva-0029) [REQ-EVA-0030](requirements/EVA.md#req-eva-0030) [REQ-EVA-0035](requirements/EVA.md#req-eva-0035) [REQ-EVA-0036](requirements/EVA.md#req-eva-0036) [REQ-EVA-0040](requirements/EVA.md#req-eva-0040) [REQ-EVA-0041](requirements/EVA.md#req-eva-0041) [REQ-EVA-0042](requirements/EVA.md#req-eva-0042) [REQ-EVA-0043](requirements/EVA.md#req-eva-0043) [REQ-EVA-0044](requirements/EVA.md#req-eva-0044) [REQ-EVA-0045](requirements/EVA.md#req-eva-0045) [REQ-EVA-0046](requirements/EVA.md#req-eva-0046) [REQ-EVA-0047](requirements/EVA.md#req-eva-0047) [REQ-EVA-0048](requirements/EVA.md#req-eva-0048) [REQ-EVA-0049](requirements/EVA.md#req-eva-0049) [REQ-EVA-0050](requirements/EVA.md#req-eva-0050) [REQ-EVA-0051](requirements/EVA.md#req-eva-0051) [REQ-EVA-0052](requirements/EVA.md#req-eva-0052) [REQ-EVA-0053](requirements/EVA.md#req-eva-0053) [REQ-EVA-0054](requirements/EVA.md#req-eva-0054) [REQ-EVA-0064](requirements/EVA.md#req-eva-0064) [REQ-MSR-0020](requirements/MSR.md#req-msr-0020) [REQ-QUA-0013](requirements/QUA.md#req-qua-0013) [REQ-QUA-0014](requirements/QUA.md#req-qua-0014) [REQ-QUA-0015](requirements/QUA.md#req-qua-0015) [REQ-QUA-0016](requirements/QUA.md#req-qua-0016) [REQ-QUA-0017](requirements/QUA.md#req-qua-0017) [REQ-QUA-0018](requirements/QUA.md#req-qua-0018) [REQ-QUA-0019](requirements/QUA.md#req-qua-0019) [REQ-QUA-0020](requirements/QUA.md#req-qua-0020) [REQ-QUA-0021](requirements/QUA.md#req-qua-0021) [REQ-QUA-0022](requirements/QUA.md#req-qua-0022) [REQ-QUA-0023](requirements/QUA.md#req-qua-0023) [REQ-QUA-0024](requirements/QUA.md#req-qua-0024) [REQ-QUA-0025](requirements/QUA.md#req-qua-0025) [REQ-QUA-0033](requirements/QUA.md#req-qua-0033) [REQ-QUA-0035](requirements/QUA.md#req-qua-0035) [REQ-QUA-0036](requirements/QUA.md#req-qua-0036) [REQ-QUA-0037](requirements/QUA.md#req-qua-0037) [REQ-QUA-0038](requirements/QUA.md#req-qua-0038) [REQ-QUA-0039](requirements/QUA.md#req-qua-0039) [REQ-QUA-0040](requirements/QUA.md#req-qua-0040) [REQ-QUA-0041](requirements/QUA.md#req-qua-0041) [REQ-QUA-0042](requirements/QUA.md#req-qua-0042) [REQ-QUA-0043](requirements/QUA.md#req-qua-0043) [REQ-QUA-0044](requirements/QUA.md#req-qua-0044) [REQ-QUA-0045](requirements/QUA.md#req-qua-0045) [REQ-QUA-0046](requirements/QUA.md#req-qua-0046) [REQ-QUA-0047](requirements/QUA.md#req-qua-0047) [REQ-QUA-0048](requirements/QUA.md#req-qua-0048) [REQ-QUA-0049](requirements/QUA.md#req-qua-0049) [REQ-QUA-0050](requirements/QUA.md#req-qua-0050) [REQ-REL-0010](requirements/REL.md#req-rel-0010) [REQ-SEC-0015](requirements/SEC.md#req-sec-0015)

<details><summary>Regeln und Abnahmekriterien</summary>

**REQ-EVA-0027 · Einheit und Vorlauf pro Bewertungsziel**

Die Bewertung muss AC-Tagesenergie, DC-Modulenergie, Momentanleistung und Bänder mit konsistenten Einheiten, Ausgabezeitpunkten und belegtem Messumfang vergleichen.

**Abnahme** Der geplante Auswertungssatz verwirft nach Messzeit entstandene Prognosen und Vergleiche mit abweichenden Quellen oder Zeitfenstern. (UC-0018)

**REQ-EVA-0028 · Unabhängige Fehlermetriken**

Die Auswertung muss je Ziel MAE, vorzeichenbehafteten Bias, WAPE und Datenverfügbarkeit sowie gegebenenfalls Bandgüte getrennt berichten.

**Abnahme** Echte Nullmessungen zählen zum Absolutfehler, eine durchgängig gemessene Nullsumme liefert kein WAPE und unvollständige Grenzen gelten nicht als geprüftes Band. (UC-0018)

**REQ-EVA-0029 · Grenzen der Vorbewertung**

Die Vorbewertung muss mindestens 30 vollständige Ortstage, mindestens 5 % relativen MAE-Gewinn, eine positive untere gepaarte 95-%-Intervallgrenze und keinen Verlust verfügbarer Ziele verlangen.

**Abnahme** Wenn einer der vier Nachweise fehlt, liefert der Vergleich selbst bei Verbesserung der Punktkennzahl keine positive Vorbewertung. (UC-0018)

**REQ-EVA-0030 · Unabhängige Schattenreferenz**

Die Auswertung des Schattenfilters muss Fehlalarme nur anhand unabhängiger Referenzen zählen und die Prognosewirkung als ungemessen kennzeichnen.

**Abnahme** Ein vom beobachteten Panel selbst abgeleitetes Schattenlabel gilt als unbekannte Referenz. Die Auswertung liefert predictive_improvement mit dem Wert not_measured und verändert weder Bias noch Quantilfilter. (UC-0013)

**REQ-EVA-0035 · Unterintervall-Schattenreferenz**

Die Schattensimulation muss bei mehreren Teilintervallen den Strahltransmissionsmittelwert vor der Temperatur- und Leistungsumrechnung verwenden.

**Abnahme** Ein Schattenkantenfall trifft dieselbe DC-Kurve wie ein konstant auf den erwarteten Mittelwert gedämpfter Beam. (UC-0013)

**REQ-EVA-0036 · Erhalt des operativen Schattenreferenzlaufs**

Die Schattensimulation muss bei einem Mittelpunktsample die operative RAW-Kurve erhalten und darf die gemeinsamen Gruppen-Clamps nicht umgehen.

**Abnahme** Ein Einzelsample erhält die Slotreihenfolge und RAW-Identität, eine gemeinsame 100-W-Grenze bleibt bei ungleich verschatteten Modulen eingehalten. (UC-0013)

**REQ-EVA-0040 · Gültiger Vergleichskandidat**

Die experimentelle Stichprobenauswertung darf eine rechnerisch ungültige Kandidatenkurve nicht bewerten.

**Abnahme** Der Test übergibt einen ungültigen Kandidaten und erhält ValueError anstatt eines Vergleichswerts. (UC-0018)

**REQ-EVA-0041 · Messbelege des Anlagenexports**

Die Auswertung muss Zeitstempel im Standortkalender auswerten, beschädigte Statistikwerte ausschließen und die gespeicherten Datei-Prüfsummen kontrollieren.

**Abnahme** Vollständige Tage über die Zeitumstellung werden erkannt. Ein veränderter Export wird abgewiesen und ein unbrauchbarer Wert zählt nicht als Messung. (UC-0013)

**REQ-EVA-0042 · Unveränderte Vergleichseingaben**

Der Modellvergleich muss Eingaben mit den deklarierten Rollen, Einheiten und Prüfsummen abgleichen und sie vor Überschreiben schützen.

**Abnahme** Falsche Prüfsummen und Ausgabepfade, die über einen zweiten Dateinamen auf die Eingabe zeigen, werden abgewiesen. (UC-0013)

**REQ-EVA-0043 · Kurzzeitkandidat mit abklingender Korrektur**

Der Vergleichskandidat darf auf die langsame Prognose mit Bias nur eine zum Ausgabezeitpunkt verfügbare, begrenzte Abweichung anwenden.

**Abnahme** Bei 100 Wh und Verhältnis 0,6 entstehen ohne Wetterabschlag zunächst 60 Wh, nach 60 Minuten 80 Wh und nach 120 Minuten 100 Wh. (UC-0013)

**REQ-EVA-0044 · Tagesbänder im Modellversuch**

Ein experimentelles Tagesband darf nur vollständige und bei Ausgabe verfügbare Tagesbelege verwenden und muss die Intervallgüte auf gemeinsamen Tagen bewerten.

**Abnahme** Ein verspäteter oder unvollständiger Tag erhöht die Stichprobe nicht. Für ein verfehltes enges Band fällt ein höherer Intervallfehler an. (UC-0013)

**REQ-EVA-0045 · Gemeinsame Geometriestichprobe**

Die Geometrieauswertung muss die zulässigen Intervalle vor dem Kandidatenvergleich aus einer bestätigten Referenz bestimmen.

**Abnahme** Eine fehlende Bestätigung oder eine ungültige Spannweite schließt das Intervall für alle Kandidaten aus. (UC-0013)

**REQ-EVA-0046 · Zeitgerechte Lernsimulation**

Die Wiederholungsrechnung darf Messungen erst nach ihrer Verfügbarkeit zum Lernen freigeben und muss Prognoseeingaben von Auswertungsdaten trennen.

**Abnahme** Ein verspätetes Label bleibt bis zur nächsten zulässigen Ausgabe ausstehend und die Varianten sehen denselben Qualitätsfilter. (UC-0013)

**REQ-EVA-0047 · Vergleich physikalischer Lernvarianten**

Die physikalische Wiederholung muss für jede Variante eigene Lernreferenzen bei identischen zulässigen Messungen führen.

**Abnahme** Widersprüchliche Zeitfolgen werden abgewiesen und eine unvollständige Strahlungsstunde fällt nur für die betroffenen Vergleichspaare aus. (UC-0013)

**REQ-EVA-0048 · Vollständige lokale Zielachse**

Der Vergleich muss geplante Ausgaben und die tatsächlichen Grenzen des lokalen Tages einschließlich der Zeitumstellung berücksichtigen.

**Abnahme** Fehlende Ausgabephasen bleiben im Nenner. Bei der Zeitumstellung bleiben beide wiederholten Stunden erhalten und Intervalle über die Tagesgrenze sind unzulässig. (UC-0013)

**REQ-EVA-0049 · Identische Vergleichsintervalle**

Die Auswertung muss Fehler je Ausgabe getrennt zählen und überlappende Ziele bei der Tagesaggregation vor Doppelzählung schützen.

**Abnahme** Zwei Ausgaben desselben Intervalls ergeben zwei Einzelfehler und höchstens einen Energiebeitrag. Widersprüchliche Messbelege dürfen keinen Kandidaten bevorzugen. (UC-0013)

**REQ-EVA-0050 · Bandgüte auf gemeinsamer Messbasis**

Bandbreite und Abdeckung dürfen nur für passende Messumfänge und belegte Intervalle ausgewiesen werden.

**Abnahme** Eine Teilmessung belegt kein Anlagenband. Ein Punktband erhöht die ausgewiesene Abdeckung echter Bandbreiten nicht. (UC-0013)

**REQ-EVA-0051 · Unabhängige Wettergliederung**

Die Güteauswertung muss Prognosewetter und beobachtetes Wetter getrennt ausweisen.

**Abnahme** Eine Wetterprognose allein belegt keine beobachtete Wetterlage und eine Verschlechterung innerhalb einer Gruppe bleibt sichtbar. (UC-0013)

**REQ-EVA-0052 · Vortagsvergleich ohne Vorgriff**

Ein Vortagswert muss zum Ausgabezeitpunkt verfügbar sein und auf derselben Zielmenge bewertet werden.

**Abnahme** Verspätet verfügbare Referenzwerte erhöhen die Zahl gemeinsamer Vergleichsintervalle nicht. (UC-0013)

**REQ-EVA-0053 · Getrennte Schattenphasen**

Die Phasenauswertung muss vorab deklarierte Viertelstunden je Modul und Schattenphase auf vollständige Belegung prüfen.

**Abnahme** Eine fehlende Viertelstunde bei M4 sperrt nur dessen Tag. Der vollständige M8-Tag bleibt getrennt nach Beginn, Übergang und Vollschatten auswertbar. (UC-0013)

**REQ-EVA-0054 · Eindeutige Sonneneinstrahlung für Schattenversuche**

Die Schattenstichprobe muss eine eindeutige Folge gültiger Viertelstunden verwenden.

**Abnahme** Leere, doppelte, rasterfremde oder physikalisch ungültige Wetterintervalle werden zurückgewiesen. (UC-0013)

**REQ-EVA-0064 · Historischer Vergleich auf belegten Eingaben**

Die lokale Auswertung muss bis zu 365 aufeinanderfolgende Ortstage aus archivierten Vorlaufexporten prüfen, fehlende Tage ausweisen und Kandidaten auf denselben belegten Ausgaben und Messwerten je Serie vergleichen.

**Abnahme** Bei einem gültigen Export in einem Jahresplan bleiben 364 Tage offen. Eine beschädigte Eingabe sperrt die Auswertung. Für die kurzen Vorläufe verwenden alle Persistenzvarianten ausschließlich zur Ausgabe bekannte Messmerkmale. Das Ergebnis kann kein Modell freischalten. (UC-0013)

**REQ-MSR-0020 · Anlagengebundene Datenaufnahme**

Die Auswertung muss aktive Messrollen über den gewählten Anlageneintrag auflösen und umbenannte Entitäten berücksichtigen.

**Abnahme** Ein ähnlicher Anzeigename, eine deaktivierte Entität oder ein fremder Eintrag erzeugt keine Messbindung. (UC-0013)

**REQ-QUA-0013 · Vorab festgelegte Modellbewertung**

Die Modellbewertung muss Ziel, Messbasis, Messzeitpunkte und Ausgabephasen vorab festlegen und spätere Testtage von der Modellauswahl trennen.

**Abnahme** Das Auswertungsprotokoll nennt diese Zuordnungen vor Sichtung der späteren Testtage und zählt fehlende geplante Zielintervalle als Verfügbarkeitsverlust. (UC-0018)

**REQ-QUA-0014 · Gepinnte Referenzvektoren**

Die Golden-Tests müssen eingecheckte pvlib-Referenzvektoren einschließlich Tiefstand und Konventionsgrenzen als Merge-Gate prüfen.

**Abnahme** Ein fehlendes Vektorartefakt führt zum Prüffehler und die Abweichungen für die vorhandenen Tieflagen bleiben innerhalb der Testtoleranzen. (UC-0018)

**REQ-QUA-0015 · Standortgebundene Sonnenstandsanker**

Die Sonnenstandsprüfung muss die verbindlichen Sonnenwendenanker für den Referenzstandort Landshut belegen.

**Abnahme** Die Mittagselevation liegt am Referenzstandort zur Sommersonnenwende bei 64,9° und zur Wintersonnenwende bei 18,0°, jeweils innerhalb von 0,4°. (UC-0018)

**REQ-QUA-0016 · Importwächter für den Kern**

Der Kern einschließlich const.py muss ohne HA- und Drittabhängigkeiten auskommen, abgesehen vom lazy aiohttp-Import im Backfill.

**Abnahme** Der AST-Wächter meldet einen eingefügten HA- oder unzulässigen Drittabhängigkeitsimport und akzeptiert die dokumentierte lazy-Ausnahme. (UC-0018)

**REQ-QUA-0017 · CI-Coverage-Gate**

Das portable CI-Testprofil muss mindestens 95 % Anweisungsabdeckung erzwingen und die Zweigabdeckung aus demselben Lauf getrennt ausweisen.

**Abnahme** Weniger als 95 % ausgeführte Anweisungen führen auch bei vollständiger Zweigabdeckung zum Fehler. Genau 95 % Anweisungsabdeckung bestehen auch bei geringer Zweigabdeckung. (UC-0018)

**REQ-QUA-0018 · Semantische Mutationsproben**

Die ausgewählten Mutationsproben müssen ohne Eingriff bestehen und nach der jeweiligen Mutation an der fachlichen Erwartung scheitern.

**Abnahme** Jeder in mutation_smoke.py registrierte Fall besteht im Original und liefert nach der Änderung genau einen fachlichen Fehlbeleg im ausgewählten Test. Ein Absturz, ein übersprungener Test oder ein Importfehler genügt nicht. (UC-0018)

**REQ-QUA-0019 · Getrennter HA-Lebenszyklus**

Die echte HA-Suite muss unter Linux neben der portablen Suite mit eigener Fixture-Grenze ohne PHACC laufen.

**Abnahme** Der Linux-Lauf belegt echte Recorder-Statistiken im Nachtjob, Rechteprüfungen und State-Erhalt nach erneuter Sicherung und Neustart. (UC-0018)

**REQ-QUA-0020 · Typdiagnose-Baseline**

Der Typwächter muss neue und weggefallene Baseline-Diagnosen melden.

**Abnahme** Eine neue Diagnose und eine entfernte gespeicherte Diagnose führen einzeln zu einem nicht erfolgreichen Ergebnis. (UC-0018)

**REQ-QUA-0021 · SPEC- und Traceability-Verträge**

Die Integritätswächter müssen doppelt gerichtete SPEC-, ADR- und Prüfnachweis-Referenzen sowie Versions-, Aktions- und Issue-Inventare validieren.

**Abnahme** Ein unauflösbares SPEC-Zitat, ein fehlender ADR-Rückverweis oder ein nicht dokumentierter Service löst in der jeweils zuständigen Prüfung einen Fehler aus. (UC-0018)

**REQ-QUA-0022 · Reproduzierbare Entwicklerinstallation**

Die Setup-Skripte müssen das gesperrte Entwicklungsprofil synchronisieren und den Ergebnisstatus an den Aufrufer weitergeben.

**Abnahme** Der PowerShell-Pfad verwendet vorhandenes uv zuerst und ein Fehlschlag des synchronisierenden Prozesses erscheint als entsprechender Aufrufstatus. (UC-0018)

**REQ-QUA-0023 · Isolierte Browserinstanzen**

Der Playwright-Launcher muss Browserprofil und Ausgabeverzeichnis pro gültigem Instanznamen trennen.

**Abnahme** Zwei erlaubte Instanznamen ergeben verschiedene Profile und Ausgaben, während ein Name mit Schrägstrich verworfen wird. (UC-0018)

**REQ-QUA-0024 · Prüfstatus der Anlagenauswertung**

Das Auswertungswerkzeug muss erfolgreiche, fehlgeschlagene und wegen fehlender Daten unvollständige Prüfungen mit getrennten Rückgabestatus liefern.

**Abnahme** Eine Kontrollreihe mit Nachtband, verschobener Ortsmitternacht und zwei Sprüngen liefert die zum Fall passenden C5- und C6-Befunde mit höchstens einem C6-Treffer je Tag. (UC-0018)

**REQ-QUA-0025 · Stabile Vertragskennungen**

Jede öffentliche Testdefinition muss mindestens eine konkrete Einzelregel prüfen. Jede automatisierbare Regel braucht eine Testzuordnung.

**Abnahme** Eine reine Abschnittszuordnung, eine automatisierbare Regel ohne Test oder ein Mutationspaar ohne gemeinsame Einzelregel oder mit falschem Testziel lässt die Prüfung scheitern. (UC-0018)

**REQ-QUA-0033 · Vollständiger Engine-Äquivalenzwächter**

Der Engine-Äquivalenztest muss neue Kurvenfelder ebenfalls in den Vergleich ganzer Prognoseergebnisse einschließen.

**Abnahme** Eine isolierte Änderung eines neuen Kurvenfelds muss den Gesamtvergleich scheitern lassen. (UC-0018)

**REQ-QUA-0035 · Store-Marker in Testdoubles**

Das Store-Testdouble für Nacht-Idempotenz muss die Marker-Zugriffe des ForecastStore abbilden.

**Abnahme** Die im Wiederanlauf- und Rollback-Test verwendeten Marker-Methoden stehen im realen und im Test-Store zur Verfügung. (UC-0018)

**REQ-QUA-0036 · DOM für Kartentests**

Der isolierte Kartenprüfstand muss Tastaturereignisse und Fokus an den tatsächlich erzeugten Bedienelementen nachbilden.

**Abnahme** Nach einem Fokuswechsel ist im selben Schattenbaum genau das zuletzt fokussierte Element aktiv. Der Tastaturhandler empfängt das auslösende Element und die gedrückte Taste. (UC-0018)

**REQ-QUA-0037 · Änderungsabhängige Regression**

Die lokale Entwicklung muss geänderte Symbole, Einzelregeln und Testdefinitionen in kurze, erklärbare Regressionen auflösen.

**Abnahme** Index, Arbeitsbaum und neue Dateien, alte Namen nach Löschungen, eine abweichende Basis, Methoden und Parametrisierungen liefern die zugehörigen Prüfungen. Bei manueller Auswahl bleiben weitere Änderungen sichtbar. (UC-0018)

**REQ-QUA-0038 · Begrenzte Prüfaussage**

Eine unklare Auswahl muss eine kurze Grundprüfung auslösen und den erforderlichen weiterführenden Lauf nennen.

**Abnahme** Leere Diffs, unbekannte Bereiche, defekte Zuordnungen oder fehlende Voraussetzungen ergeben keine positive Feature-Abnahme. Eine Vorschau führt keine Tests aus. (UC-0018)

**REQ-QUA-0039 · Isolierte Tests**

Testmodule müssen unabhängig aufrufbar sein und eigene Ressourcen freigeben. Gemeinsame Hilfen gehören in separate Module.

**Abnahme** Ein Wächter meldet direkte Testmodulimporte. Die Kartenprüfung lässt nach dem Abbau keine Auswahlzeitgeber zurück. Einzelausführung und geänderte Reihenfolge bleiben möglich. (UC-0018)

**REQ-QUA-0040 · Auswahlwirksamkeit und Mutationsisolation**

Der lokale Prüfplan muss für registrierte Mutationsstellen die zugehörige Regression erkennen. Jede Mutation erhält einen isolierten Quellstand.

**Abnahme** Alle registrierten Mutationsziele sind im betroffenen Prüfumfang enthalten. Einzelne Fälle und Gruppen sind wählbar. Unbekannte oder leere Auswahlen liefern einen Fehler. (UC-0018)

**REQ-QUA-0041 · Laufzeitnachweise**

Umfassende Prüfungen müssen technische Laufzeitdaten mit Profil, Testkennung und Status liefern.

**Abnahme** Collection und Testphasen, Parameterfälle, ausgelassene Tests und langsame Fälle sind unterscheidbar. Ein fehlgeschlagener Lauf gilt nie als bestandene Zeitmessung. Zeitüberschreitungen erzeugen Hinweise. (UC-0018)

**REQ-QUA-0042 · Kurze Prognoseregression**

Die lokale Prüfung muss typische Wetter-, Mess- und Betriebsgrenzen mit synthetischen Eingaben unabhängig von der Live-Anlage prüfen.

**Abnahme** Sommer, Winter, Nebel, wechselndes Licht, Verschattung, Wechselrichterruhe, Kanalausfall, Fremdleistung, Wiederanlauf und Zeitumstellung haben überprüfbare Erwartungen. Die vollständigen Referenz- und Freigabeprüfungen bleiben erhalten. (UC-0018)

**REQ-QUA-0043 · Vollständige parallele Testausführung**

Die portable Gesamtsuite muss sich begrenzt parallel und als serielle Referenz ausführen lassen. Ein Coverage-Lauf muss die von allen Prozessen erfassten Anweisungen und Zweige vor der Prüfung des Grenzwerts vereinigen.

**Abnahme** Jeder gesammelte Parameterfall wird genau einmal abgeschlossen. Abweichende Testlisten, fehlende Ergebnisse, Prozessausfälle und fehlende Coverage-Beiträge verhindern die Abnahme. Im Vergleich mit dem seriellen Referenzlauf stimmen die Fälle, Ergebnisse und pro Datei die ausgeführten und fehlenden Anweisungen und Zweige überein. (UC-0018)

**REQ-QUA-0044 · Aktualität der Vertragsprüfungen**

Die Integritätsprüfungen müssen den aktuellen Dateiinhalt und die aktuelle Git-Dateiliste auswerten. Gemeinsame Vorarbeit darf nur für dieselben Eingaben gelten.

**Abnahme** Eine gleich lange Änderung bei unveränderter Dateizeit wird auch im selben Prozess erkannt. Wiederholte Verweise, verschachtelte Importe und neu hinzugekommene oder entfernte Vertragsdateien bleiben prüfbar. (UC-0018)

**REQ-QUA-0045 · Devcontainer mit wiederverwendbaren Build-Layern**

Nur das kurze PR-Profil darf passende Build-Layer laden. Vollständige Läufe müssen ohne diesen Import starten. Die Erstellung der Umgebung und die fachlichen Prüfungen bleiben in beiden Profilen verbindlich.

**Abnahme** Nur ein erfolgreich geprüfter Main-Container darf Layer speichern. Basisimage, Containerdefinition, CLI und Runner müssen zum Schlüssel passen. Ein fehlender Cache oder ein unklarer Diff führt zum frischen Aufbau beziehungsweise zum vollen Prüfumfang. (UC-0018)

**REQ-QUA-0046 · Paketinstallation im Container**

Der uv-Cache muss standardmäßig im eingebundenen Arbeitsverzeichnis liegen. Der Container muss die Verknüpfbarkeit prüfen und bei fehlender Unterstützung auf Kopieren ausweichen.

**Abnahme** Beide Wege führen den gesperrten Abgleich der Entwicklungsumgebung aus, räumen die Probe auf und reichen Installationsfehler weiter. Cachezustand, Linkprobe und Installationszeit sind im Log erkennbar. (UC-0018)

**REQ-QUA-0047 · Laufzeitbasierte Mutationsprüfung**

Validate muss vier isolierte Mutationsprüfungen parallel zulassen und bekannte längere Fälle bevorzugen. Zeitdaten dürfen ausschließlich die Reihenfolge beeinflussen.

**Abnahme** Ohne brauchbare Zeitdaten laufen alle gewählten Fälle. Basis, fachlicher Fehlernachweis und eindeutige Zuordnung der Ergebnisse bleiben unabhängig von Start- und Abschlussreihenfolge erhalten. (UC-0018)

**REQ-QUA-0048 · Reproduzierbare Chromium-Prüfung**

Validate muss die zur Playwright-Version passende Headless-Shell verwenden und die Bestätigungsfrist der Modulauswahl mit einer kontrollierten Uhr prüfen.

**Abnahme** Nach 4.999 ms wartet die Karte auf Bestätigung. Nach 5.000 ms meldet sie die fehlende Bestätigung und zeigt die vorherige Auswahl. Alle Breiten, Farbschemata, Zoomstufen und Eingabemethoden bleiben geprüft. (UC-0018)

**REQ-QUA-0049 · Getrennte Typprüfungen und schlanke Testsammlung**

Validate darf für die reguläre Typprüfung kompatible mypy-Daten verwenden. Die unabhängige Typbaseline muss frisch entstehen. Portable Testmodule sollen Recorder-Importe bis zur Ausführung zurückstellen.

**Abnahme** Betriebssystem, Architektur, Python-Vorgabe, Konfiguration und Lockfile grenzen den Cache ein. Die Baseline liest keine inkrementellen Ergebnisse. Das Verschieben der Recorder-Importe erhält die vollständige Testauswahl. (UC-0018)

**REQ-QUA-0050 · Vergleichbare Validate-Laufzeiten**

Nach Validate muss ein separater, beratender Bericht die Dauer des Workflows, die einzelnen Jobzeiten und deren Summe mit fünf passenden früheren Läufen vergleichen.

**Abnahme** Nur erfolgreiche Erstversuche mit gleichem Auslöser, Containerprofil und Jobumfang zählen. Fehlende Messwerte und zu wenige Referenzen bleiben sichtbar. Der Bericht verarbeitet ausschließlich technische Metadaten, führt keinen PR-Code aus und beeinflusst die Freigabe nicht. (UC-0018)

**REQ-REL-0010 · Validierter Freigabestand**

Die Freigabeprüfung muss Versionsgleichheit, passende SPEC und Changelog sowie den erfolgreichen aktuellen Validate-Push-Lauf des exakt freizugebenden Main-Commits verlangen.

**Abnahme** Ein grüner Lauf eines anderen Commits oder ein veralteter erfolgreicher Lauf bei neuerem Fehler berechtigt nicht zur Freigabe. (UC-0018)

**REQ-SEC-0015 · Herkunftsbindung der Datenerfassung**

Der REST-Client der Auswertung darf die Autorisierung nur bei einer Weiterleitung innerhalb desselben Ursprungs weiterreichen.

**Abnahme** Ein Wechsel von Host, Schema oder effektivem Port wird abgelehnt. Ein expliziter HTTPS-Standardport bleibt zulässig. (UC-0018)

</details>

**Verbindliche Modellbewertung (§§11, 14 und 15).** Vor dem ersten Vergleich
werden Ziel, Module, Messquellen, lokale Tage, Zeitfenster und Ausgabephasen
festgelegt. Das gilt auch für die Zeitpunkte, an denen eine Prognose im
Betrieb tatsächlich verfügbar sein muss. Optimierung und Auswahl verwenden
frühere Zeiträume. Die spätere Testperiode bleibt bis zur Entscheidung getrennt.

| Ziel | Einheit und Stichtag | Zulässige Vergleichswerte | Umgang mit Lücken und Nachweis |
|---|---|---|---|
| AC-Tagesertrag | Wh oder kWh, eingefrorene Nachtprognose | archivierte AC-Prognose und vollständige AC-Tagesmessung derselben Anlage | Keine heutige η-Rekonstruktion als Beleg. Prüfung über AC-Score und lokale Tagesgrenzen |
| DC-Modulenergie | Wh je vorab gewähltem Intervall | dieselben Modulbindungen, Zeitfenster und vollständigen Leistungsstunden oder separat ausgewiesene Zählerdifferenzen | Fehlende Kanäle bleiben offen. Ausgabe- und Messzeitprüfung über `issue_timing` und `replay_benchmark` |
| Momentane Leistung | W AC oder W DC, vorab festgelegter Messzeitpunkt und Vorlauf | zeitlich passende Leistung derselben Messbasis, identischer Umfang, gültige und frische Quellen | Kein Vergleich einer Momentanleistung mit Stundenenergie. Alter und Verfügbarkeit getrennt ausweisen |
| Vorhersageband | P10 und P90 in der jeweiligen Zieleinheit | gleiches Ziel und Ausgabe wie beim Punktwert, Herkunft und Lernstand aus derselben Generation | Abdeckung, mittlere Breite und Anzahl gültiger Bänder ausweisen. Keine Ersatzintervalle bei fehlenden Grenzen |

Für jedes Ziel werden MAE, vorzeichenbehafteter Bias (Prognose minus Messung),
WAPE (Summe der absoluten Fehler geteilt durch die Summe der Messungen),
Datenverfügbarkeit und, wo vorhanden, Bandgüte getrennt berichtet. Ein
Nullnenner ergibt keine WAPE. Echte gemessene Nullen bleiben im Vergleich.
Eine fehlende Beobachtung oder ein Platzhalter für unbrauchbare Wetterdaten
gilt nie als Nullmessung. Überlappende Ausgaben zählen nicht als unabhängige Tage.

**Historische Vorlaufdaten.** Das lokale Werkzeug `scripts.validation.forecast_leads`
prüft einen vorgegebenen Zeitraum von einem bis 365 Ortstagen aus
Tagesexporten nach §19. Es nennt fehlende Tage und Datei-Prüfsummen,
trennt die Vergleichsserien und prüft je Serie Ausgaben und Messungen nach
§15.2. Für die Vorläufe unter zwei Stunden vergleicht es die Ausgabe mit
drei Persistenzvarianten auf denselben Viertelstunden mit beiden belegten
Panelverhältnissen. Die Kennzahl `wape` im Kandidatenvergleich ist ein
Verhältnis, `wape_pct` in der Zusammenfassung ein Prozentwert.
Fehlende historische Merkmale dürfen nicht mit späterem Wetter oder heutigen
Lernwerten ergänzt werden. Der Bericht ist deskriptiv.

**Entscheidung.** Nur die auf den vorab geplanten Intervallen vollständig
vergleichbaren lokalen Testtage zählen. Ohne expliziten Teilplan muss jede
Ausgabephase den ganzen Ortstag abdecken, einschließlich 23 bzw. 25 Stunden
bei Zeitumstellung. Ein geplanter Ausfall bleibt im Nenner. Die Vorbewertung
setzt mindestens 30 vollständige Tage, mindestens 5 % relativen MAE-Gewinn,
eine positive Untergrenze des nach Ortstagen gepaarten 95-%-Bootstrapintervalls
und keinen Verlust verfügbarer Referenzziele voraus. Teildaten sind
explorativ und begründen keine Freigabe. Gemeinsame Gewitter- oder Nebeltage
können zeitlich abhängig sein. Deshalb sind Wetterlagen, Vorlauf,
Modulgruppen, Einschränkungen durch den Wechselrichter und saisonale Abdeckung
vor einer Entscheidung fachlich zu prüfen. Für M4 und M8 werden Schattenbeginn,
Übergang und vollständige Verschattung je Modul getrennt ausgewiesen.
Eine Stunde, die mehrere Phasen umfasst, belegt keine getrennten Teilphasen.
Es gibt keine automatische Aktivierung des Kandidaten.

Die historische Begründung steht in [HISTORIE](HISTORIE.md) und den
[Architekturentscheidungen](adr/). Das [Auswertungshandbuch](../scripts/validation/README.md)
beschreibt Eingaben, Berechnung und die Grenzen der Stichprobe.

**Golden-Tests gegen pvlib-Referenzvektoren** über alle Ebenen — inklusive
Tiefstand 2–10° und der Konventionsgrenzen — sind **Merge-Blocker**. Die
Vektoren werden über das eingecheckte Referenzskript in einer getrennten,
gepinnten Entwicklungsumgebung erzeugt und als
`tests/core/reference_vectors.json` eingecheckt.
Die Prüfung vergleicht auch die Direkt-, Himmels- und Bodenanteile separat,
damit sich gegenläufige Fehler nicht in der Gesamtsumme aufheben.
pvlib und pandas sind **niemals** Laufzeitabhängigkeiten (§2).

**Sonnenstands-Anker:** gegen PVGIS verifizierte Referenzwerte mit dem
Genauigkeitsziel < 0,3° aus §4.1, plus das Tiefstands-/Nachtverhalten. Die
verbindlichen Anker sind **standortgebunden** und gelten für den
Betreiber-Referenzstandort Landshut (≈ 48,55° N) — **nicht** für den
generischen Mitteldeutschland-Standort des Auslieferungs-Defaults (§7.8) —:
die Mittags-Elevationen der beiden Sonnenwenden
**Sommersonnenwende 64,9° ± 0,4** und **Wintersonnenwende 18,0° ± 0,4**; dazu
die Konventionsanker Mittagsazimut ≈ 180° und Juni-Sonnenaufgangsazimut im
NO-Quadranten (0 = Nord, §20.1). Die Toleranz ist absichtlich weiter als das
Genauigkeitsziel, weil die Anker durch Abtasten der Tageskurve bestimmt werden.

**HA-Freiheit des Kerns:** `tests/core/` importiert die Kernmodule ohne HA.
Ein AST-Importwächter prüft zusätzlich `core/` und `const.py` gegen HA- und
Drittabhängigkeiten, einschließlich der einzigen lazy-aiohttp-Ausnahme (§2).
Die portable CI-Suite auf dem regulären HA-Profil erfasst Anweisungen und Zweige
in einem Lauf. Der JSON- und der XML-Bericht enthalten beide Kennzahlen.
Das Gate prüft den Anteil ausgeführter Anweisungen auf mindestens 95 %.
Die Zweigabdeckung dient der Auswertung und hat keine eigene Mindestquote.
Mutationstests laufen als eigener Job parallel.

Die portable Gesamtsuite verteilt Fälle mit pytest-xdist und fasst bei
aktivierter Coverage die Anweisungen und Zweige aller Prozesse mit
pytest-cov zusammen. Der Grenzwert gilt für die vereinigten Anweisungen.
Ein fehlender Prozessbeitrag, abweichende Testlisten, doppelte oder
unvollständige Fallergebnisse lassen den Lauf scheitern.
Automatisch laufen bis zu vier Testprozesse. Lokal wählt
`BSF_TEST_WORKERS=1` die serielle Referenz, Werte von 2 bis 8 legen die
Parallelität fest. Kleine Auswahlen, Vertragsprüfungen und echte HA-Tests
laufen weiterhin einzeln. Die Vertragswächter lesen bei jedem Aufruf die
aktuellen Inhalte und überprüfen Git-Verweise gegen den aktuellen Index.
Nur der lokale Vertragslauf darf bei unverändertem Inhalt, Prüfcode,
Suchmodus und Python-Version die aus dem Syntaxbaum ermittelten Namen
wiederverwenden. Die eigentlichen Vertragsprüfungen laufen immer.

Validate startet für PRs und für Pushes auf `main`. Neuere Änderungen
ersetzen einen laufenden Check desselben PRs. Die Nachweise einzelner
Main-Commits bleiben für den Release-Vorabcheck verfügbar. Der Devcontainer
führt bei gewöhnlichen PRs Setup, Node-Start, Vertrags-, HA-Setup- und
einen Kartentest aus. Bei Änderungen des Containers, des Setups, der
Abhängigkeiten oder des Workflows prüft er die volle portable Suite mit
Lint und Typprüfung. Das gilt auch für Main-Pushes, geplante und manuelle
Validate-Läufe. Scheitert die Bestimmung des PR-Diffs, läuft die volle Prüfung.

Der Devcontainer baut und startet einmal. Nur das kurze PR-Profil darf
BuildKit-Layer aus einem geprüften Main-Build übernehmen. Der Schlüssel
enthält den Digest des Basisimages, die Containerdateien, die CLI-Version
und die Runner-Plattform. Bei fehlender Unterstützung oder einem Cache-Miss
wird frisch gebaut. Der Paketcache liegt standardmäßig im Workspace.
Eine Linkprobe entscheidet, ob uv auf Kopieren ausweichen muss.
Setup und Prüfungen laufen unabhängig vom Cachezustand.

Validate plant bis zu vier isolierte Mutationen gleichzeitig. Frühere
erfolgreiche Messungen priorisieren längere Fälle. Sie ersetzen keinen
Nachweis. Die Browserprüfung installiert die zur Playwright-Version passende
Chromium-Headless-Shell und prüft das Bestätigungszeitlimit bei 4.999 und
5.000 ms mit einer eigenen Uhr. Die reguläre mypy-Prüfung darf frühere
Analysen verwenden, die separate Typbaseline läuft ohne inkrementelle Daten.
Recorder-Importe in portablen Testmodulen erfolgen erst bei Bedarf.

Der separate Zeitbericht nutzt ausschließlich GitHub-Metadaten. Er misst vom
Start des Workflow-Laufs bis zum Ende des letzten ausgeführten Jobs und
weist Jobzeiten sowie deren Summe getrennt aus. Die Summe ist keine
Abrechnung. Bis zu 24 Kandidaten desselben Auslösers werden geprüft.
Fünf frühere erfolgreiche Erstversuche mit gleichem Containerprofil und
gleicher Jobauswahl bilden die Referenzmediane. Ohne diesen Nachweis gibt
es keinen Median. Das Ziel von 90 s für gewöhnliche PRs ist ein Hinweis.

**Lokale Prüfprofile gemäß [ADR-0031](adr/ADR-0031-ci-pruefprofile.md)**

| Stufe | Aufruf | Prüfaussage |
|---|---|---|
| L0 | `make test-focus TESTS=…` | Angegebene Testdatei oder pytest-Knoten, HA getrennt |
| L1 | `make test-change` | Kurze Regressionen zu den bearbeiteten Funktionen, Methoden und Testdefinitionen |
| L2 | `make test-impact` | Betroffene Gruppen einschließlich aufwendiger Referenzen, Vertragsprüfungen und zugeordneter HA-Tests |
| L3 | `make test-pr` | Vollständige lokale portable Suite mit Coverage, installierte HA-Version, Ruff, Typprüfung mit Baseline und Importgrenze |
| L4 | Validate | Gesamte CI mit HA-Mindestprofil, Windows, Mutationen, Chromium und Containerprüfung |

Die Auswahl berücksichtigt den aktuellen Dateistand einschließlich Index
und neuer Dateien relativ zu HEAD oder zur gemeinsamen Basis mit `BASE`.
Sie liest beide Seiten der Änderung, die Einzelregeln der Symbol- und
Testtabellen und für geänderte ADRs deren Regelbezug. `REQ` und `FEATURE`
grenzen manuell ein und zeigen die übrigen Pfade an. `EXPLAIN=1` zeigt
die Entscheidung, ohne Tests zu starten. L1 begrenzt breite Änderungen
an mehr als zwölf relevanten Dateien auf sechs Kernprüfungen. Auch bei
unklarem Umfang, leerer Auswahl und defekten Zuordnungen kennzeichnet
der Runner die Einschränkung und nennt die erforderliche Folgeprüfung.
Ein fehlender Test, eine nicht verfügbare Voraussetzung oder eine
eingeschränkte Auswahl bestätigt keine vollständige Feature-Abnahme.

L1 bevorzugt kleine unabhängige Erwartungen. L2 und L3 erhalten numerische
Vergleiche, vollständige Tagesverläufe und die Äquivalenz gegen eingefrorene
Referenzen. Das lokale Prüfprofil für optionale Geometriearbeiten läuft in
L3 separat. `make test-fast TESTS=…` prüft wie bisher Verträge und gewählte
Tests zusammen. `make test-isolation` prüft einen isolierten Aufruf und
eine reproduzierbar gemischte Reihenfolge. `make test-benchmark` misst
pro Profil fünf frische Prozesse. Nur erfolgreiche, unveränderte Reihen
liefern einen Median. Für die CI werden technische Zeiten und Test-IDs
ohne Rohparameter oder Anlageninhalte veröffentlicht.

Gezielte Mutationen prüfen
Gruppengrenzen, Alter der Messung, Nachholen fehlender Tage, Leistungsdimension,
Importschema, Veröffentlichungsraster und Adminregistrierung. Weitere Proben
prüfen Konfigurationsgrenzen, Mess- und Lernbelege, getrennte AC/DC-Bänder,
Wetterzeitachsen, die Reihenfolge der Leistungsbegrenzung und die Zuordnung
der Strahlungskomponenten. Jede unveränderte
Probe muss erfolgreich sein und nach dem Eingriff an der fachlichen Aussage
scheitern. Die separate
HA-Suite prüft unter Linux unter anderem die Berechtigungen beim Aktionsaufruf,
Recorder-Statistiken im Nachtlauf und den Lernzustand nach Schreibfehler,
Wiederholung und Neustart. Karten- und HA-Tests teilen sich ein Antwortbeispiel
für `measurement_history`.

**Byte-Identitäts-Regressionen:**

- eine Alt-Config ergibt nach dem Upgrade ein identisches `to_dict()` (§7.6);
- eine Horizontzeile ohne `tau_points` / `diffuse_tau` verhält sich wie vor deren
  Einführung (§5.1);
- die Bootstrap-Dicts aus CLI und In-Process-Aktion sind byte-identisch (§12.4).

**Epoch-Größentest** gegen den Sekunden-vs-Millisekunden-Fehler (§9.7) ist
regressionsgetestet.

**Entwicklungs- und Prüfwerkzeuge**

- `scripts/setup-env.ps1` verwendet zuerst uv, sonst `py -3` oder Python
  und gibt den Prozessstatus weiter. `scripts/setup_env.py` (`main`) sucht uv,
  installiert es bei Bedarf per Benutzer-pip und synchronisiert wie der
  direkte Aufruf mit `uv sync --locked --group dev`.
- Home Assistant und pytest-asyncio sind direkte Entwicklungsabhängigkeiten.
  Das Entwicklungsprofil benötigt kein PHACC. Beide Aufrufe deaktivieren
  vorsorglich ein anderweitig installiertes Plugin. Die CI prüft die in
  `hacs.json` deklarierte HA-Mindestversion separat.

  ```bash
  uv run --no-sync pytest tests --ignore=tests/integration -p no:homeassistant
  uv run --no-sync pytest --confcutdir=tests/integration tests/integration -p no:homeassistant
  ```

- `scripts/playwright-mcp.sh` trennt Browserprofil und Ausgabeverzeichnis
  je `BSF_PLAYWRIGHT_INSTANCE`. Namen erlauben ASCII-Buchstaben, Ziffern,
  Bindestrich und Unterstrich. Laufzeit und Browserinstallation werden geteilt.
- `scripts/check_mypy_baseline.py` ordnet Diagnosen über `diagnostics` und
  `symbol_at` zu. `compare` meldet neue und weggefallene Baseline-Einträge.
  Beide Differenzen erfordern eine Korrektur.
- `scripts/release_guard.py` prüft mit `validate_versions` und `release_notes`
  Versionsgleichheit, SPEC-Stempel und Changelog-Abschnitt. `validate_runs`
  verlangt den erfolgreichen Abschluss des neuesten Validate-Push-Laufs
  für genau den freizugebenden Main-Commit.
- `scripts/validation/validate.py` (`main`) verlangt Ist-Tage und ruft
  `bsf_checks.py` (`run_all`) auf. Fehler, Warnung bzw. unvollständige
  Daten und Erfolg haben getrennte Rückgabestatus. `check_c5` prüft
  Bandkollaps und P10 gegen den Endstand. `check_c6` untersucht in
  Anlagenzeit von 06 Uhr bis vor 21 Uhr einschließlich des letzten verfügbaren
  Vorwerts desselben Tages alle Paare mit Abstand > 0 und ≤ 60 Minuten.
  Ein Sprung über 1,5 kWh mit |Skalar − 1| ≥ 0,4 im um je 45 Minuten
  erweiterten Intervall zählt den Tag einmal als auffällig. Ein größerer
  Sprung ohne diese Begleiterscheinung verdeckt ihn nicht.
- Zur Auswertung oben gehören `capture_lead_time` (`forecast_capture`,
  `actual_capture`, `export_bundle`), `experiment_candidates`
  (`evaluate_persistence`, `evaluate_daily_bands`), `learning_replay.replay`,
  `shade_phases.compare_shade_phases` und `shadow_gate.evaluate_shadow_gate`.
  Die [Prüfmatrix](traceability/README.md) verbindet Verträge mit Tests
  und Implementierung. Jede öffentliche Testdefinition muss mindestens einer
  Einzelregel zugeordnet sein. Jede automatisierbare Einzelregel braucht einen
  Test. Abschnittsverweise bleiben als zusätzlicher Kontext erhalten.
  Eine Zuordnung allein belegt keine Testwirksamkeit.

**SPEC-Integritätswächter** (`tests/test_spec_integrity.py`):

- (a) erkannte `SPEC §x.y`-Zitate in `custom_components/`, `tests/`, `scripts/`,
  `dashboards/` und `docs/` verweisen auf vorhandene Überschriften. Erfasst
  werden Python, YAML, JS (`.js`), JSON und Markdown, ausgenommen
  `docs/orders/`, die HISTORIE und die SPEC selbst.
- (b) jede Aktion aus `services.yaml` ist hier benannt. Die Adminliste in §19
  entspricht den Aufrufen von `async_register_admin_service` in
  `_services.async_register_services`.
- (c) jedes öffentliche `site`-Feld aus `const.py` ist hier benannt;
- (d) jeder Top-Level-Abschnitt ist über die Wegweisertabelle (§1.2) erreichbar;
- (e) jeder `docs/…`-Pfad in getrackten Dateien zeigt auf eine **getrackte**
  Datei;
- (f) jede `ISSUE_*`-Id ist hier benannt, in **beiden** ausgelieferten Sprachen
  übersetzt und öffnet exakt die Platzhalter, die
  `ISSUE_TRANSLATION_PLACEHOLDERS` deklariert;
- (g) der `async_setup`-Docstring nennt **Zahl und Namen** aller Aktionen;
- (h) der **Versionsstempel** im Kopf stimmt mit `const.INTEGRATION_VERSION`
  überein;
- (i) dieses Dokument führt **keine** als historisch markierten Abschnitte —
  Historie gehört nach `docs/HISTORIE.md` (§1.3).

`ruff check .` und die vollständige Testsuite sind **grün vor jedem Commit**.

Der Vertragsprüfer gleicht das ID-Register, die Anwendungsfälle, die Fachkataloge und die Test- und Symbolzuordnungen ab. Die Gesamtfassung wird aus den Detailkapiteln und den Fachkatalogen erzeugt. Eine Zuordnung belegt für sich keine erfolgreiche Abnahme.
