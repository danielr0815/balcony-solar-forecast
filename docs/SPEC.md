# Spezifikation: Balcony Solar Forecast — Mehrebenen-PV-Prognose mit Selbstlernen

> **Gilt für Version: 0.36.0** · Zuletzt aktualisiert: 2026-12-26
>
> Diese Spezifikation beschreibt **ausschließlich den Ist-Stand dieser Version**:
> was die Integration `balcony_solar_forecast` heute tut und tun muss. Sie
> enthält keine Historie, keine Entscheidungsprotokolle, keinen Lieferplan und
> keine Herkunftsvermerke. Die Herleitung — Gründungskontext, Messdatenanalysen,
> Entscheidungspunkte, Phasenplan, abgelöste Regeln und die Zuordnung der alten
> Abschnittsnummern auf diese Gliederung — liegt in `docs/HISTORIE.md`
> (nicht normativ). Veröffentlichte Änderungen je Release stehen in
> `CHANGELOG.md`, architektonische Einzelentscheidungen unter `docs/adr/`.

## §1 Vertrag, Geltung und Änderungsregeln

### §1.1 Was dieses Dokument ist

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
Physik zu dem Absatz, der sie begründet. Jede Zitierung wird maschinell gegen
die Überschriften dieses Dokuments geprüft (§1.4).

### §1.2 Wegweiser: Thema → maßgeblicher Abschnitt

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

### §1.4 Maschinelle Wächter

`tests/test_spec_integrity.py` prüft diesen Vertrag mechanisch; die Guards sind
in §21 im Detail beschrieben. Kurz: jede `SPEC §x.y`-Zitierung löst auf, jede
Aktion aus `services.yaml`, jedes öffentliche `site`-Feld und jede `ISSUE_*`-Id
ist hier benannt, jeder Top-Level-Abschnitt steht im Wegweiser (§1.2), jeder
`docs/…`-Pfad zeigt auf eine getrackte Datei, der `async_setup`-Docstring nennt
Zahl und Namen aller Aktionen, der Versionsstempel stimmt mit
`INTEGRATION_VERSION` überein, und die SPEC führt keine als historisch
markierten Abschnitte mehr.

## §2 Systemüberblick: Paketierung, Modulschnitt, Takte

`balcony_solar_forecast` ist eine **eigenständige HA-Custom-Integration**
(HACS-Struktur). Konsumenten koppeln **ausschließlich über
Standard-HA-Schnittstellen** (§14) — Sensoren, Attribute, Service-with-Response,
Energy-Platform-Hook. Es gibt keine Code-Kopplung an ein Konsumentenprojekt.

**HA-freier Kern (harte Invariante).**
`custom_components/balcony_solar_forecast/core/` enthält ausschließlich reine
Funktionen über einfache Datentypen (`core/types.py`) und importiert **nichts**
aus Home Assistant. Er ist mit bare pytest testbar (`tests/core/`); der HA-Glue
(Coordinator, Config Flow, Plattformen, Services) liegt darüber. Diese Trennung
ist testbar formuliert und wird geprüft (§21).

**Laufzeit stdlib-only.** `requirements` bleibt **leer**: aiohttp kommt aus
HA-Core, alles Übrige ist stdlib (`math`). Kein numpy, kein pandas, kein pvlib
zur Laufzeit — musl- und update-sicher. pvlib/pandas erzeugen offline die
Referenzvektoren der Golden-Tests und sind **niemals** Laufzeitabhängigkeiten
(§21).

**Generik statt Hardcoding.** Ebenen (Azimut/Neigung/Wp/η), Horizonttabellen,
Wechselrichter-Gruppen und Ist-Mess-Entitäten sind **Konfiguration** (§7).
Nichts ist an einen Wechselrichter-Hersteller oder
einen Standort gebunden, und der mitgelieferte `const.DEFAULT_SITE` ist ein
Struktur-/Formatbeispiel (§7.8), kein Pflichtverhalten.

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
Intervalle mit numerisch gültigem GHI, DNI, DHI und Temperatur, deren Ende noch in der Zukunft liegt. Ein expliziter Strahlungswert von 0 ist gültig. Fehlende Strahlung oder Temperatur kennzeichnet einen unbekannten Slot. Der zeitneutrale Parser akzeptiert Lücken. Die inhaltliche Prüfung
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

### §4.1 Sonnenstand

`core/solpos.py` rechnet den Sonnenstand in **geschlossener NOAA-Form** (stdlib
`math`). **Genauigkeitsziel < 0,3°** gegen PVGIS-verifizierte Referenzwerte;
die Prüfanker liegen in `tests/core/test_solpos.py` (§21). Unter dem Horizont
und nachts liefert die Funktion definierte Werte (negative Elevation), sodass
nachgelagerte Stufen ohne Sonderfälle auf „Sonne unten" prüfen können.
`solpos.hours_from_solar_noon` liefert die scheinbare Sonnenzeit für die
Tagesabschnitts-Binnung (§8).

### §4.2 Clear-Sky und Clear-Sky-Index

`core/clearsky.py` liefert den **Haurwitz**-Klarhimmel-GHI und daraus den
**Clear-Sky-Index** `k_c = GHI / Haurwitz(Elevation)`. k_c ist **ausschließlich
Lern-Gate und Normierung** — nie Prognosequelle. Haurwitz ist bei Tiefstand
grob; Aufrufer gaten k_c deshalb **elevationsabhängig** (§9.1) bzw. fallen
unterhalb `CLOUD_KC_MIN_ELEVATION_DEG` auf eine andere Klassifikationsquelle
zurück (§8).

### §4.3 Transposition (Hay-Davies) je Ebene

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

ASHRAE-IAM `f = 1 − IAM_B0 · (1/cos θ − 1)` auf **Beam + Zirkumsolar**,
angewandt in der **Engine** nach der reinen Transposition (pvlib-analog, damit
die Golden-Vektoren vergleichbar bleiben) und **vor** der ungegateten
Trainer-Referenz (§9.1). Ohne diese Reihenfolge absorbierte die Shademap den
Glasreflexionsverlust (5–15 % bei AOI > 60°, auf steilen Fassaden großer
Tagesanteil) als AOI-förmige Phantom-Verschattung.

### §4.5 Bifazialer Beam-Gain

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

Bodenreflex `albedo · GHI · (1 − cos β) / 2` — bei 70–80° Neigung immerhin
~7–8 % der GHI. Ohne Konfiguration gilt `ALBEDO_DEFAULT`; ein site-weites
`albedo` (§7.2) überschreibt es geklemmt. Meldet das Wetterbild eine
**Schneedecke**, gilt für den Slot `ALBEDO_SNOW` (`engine._slot_albedo`).

### §4.7 Intervallmittel-vs.-Instant-Semantik

Die 15-min-Werte des Anbieters sind **Intervallmittel**; die Engine behandelt
sie konsistent als Mittelwert über den Slot (nicht als Momentanwert am
Slot-Rand). Diese Semantik ist empirisch verifiziert und mit einem klaren Morgen
als Unit-Test festgeschrieben. Der Offline-/In-Process-Backfill (§12) rechnet
**dieselben** Faktoren in derselben Reihenfolge.

## §5 Horizont, Verschattungsgeometrie und Sky-View-Faktor

### §5.1 Horizontzeile: Feldsemantik und Validierung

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

`core/horizon.py` wertet die Tabelle je Slot aus:

- Die Horizontlinie wird über den Azimut **linear interpoliert**
  (`interp_elevation`); die Tabellen liegen in **10°-Schritten** vor.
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
  migriert und nie monatlich neu verankert**. Nach der Migration ist einmal
  `reset_day_ahead_bias` zu fahren (die Fingerprint-Deckelung nach §7.7 tut das
  automatisch, weil `tau_points` / `tau_points_bare` / `diffuse_tau` in den
  Fingerprint eingehen) und ein LTS-Re-Bootstrap empfohlen (`docs/BACKFILL.md`).

### §5.3 Sky-View-Faktor: halbtransparenter Horizont fürs Diffus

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

Steht die Sonne **unter** der interpolierten Horizontlinie eines Azimuts,
werden **Beam + Zirkumsolar × τ** gerechnet; darüber gilt τ = 1. Der
**Iso-Diffus** wird immer mit dem ebenen-eigenen SVF skaliert.
`diffuse_tau` wirkt **ausschließlich** im SVF — der Beam-Pfad bleibt unberührt,
eine opake Wand bleibt für Beam mit τ 0 opak. Die Horizonttabellen liegen
**versioniert im Repo bzw. im Config-Export**, nicht nur in `.storage`.

## §6 Elektrik: Zelltemperatur, Wirkungsgrade, DC→AC-Kette und Clamps

### §6.1 Ross-Zelltemperatur

`core/electrical.py` rechnet `Tcell = Tamb + k · POA` und daraus den
Temperaturkoeffizienten **−0,34 %/K** auf die Modulleistung. Der
Ross-Koeffizient `k` ist **je Ebene überschreibbar** (`ross_coeff`, §7.3), weil
ihn die Montage bestimmt: ~0,02 freistehend/gut hinterlüftet bis ~0,056
fassadenparallel/schlecht hinterlüftet. Ohne Angabe gilt `ROSS_COEFF`.
Validierung: endlicher Wert in **[0,005; 0,12]**, sonst `bad_ross_coeff`.

### §6.2 DC-seitiger Systemwirkungsgrad

Je Ebene ein `efficiency`-Faktor (§7.3, Default `DEFAULT_EFFICIENCY`) auf die
DC-Leistung — Verkabelung, Mismatch, Verschmutzung.

### §6.3 DC→AC-Kette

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

- **DC ist Lern- und Bewertungsgrundwahrheit:** Lernschichten (§9),
  Skill-Scoreboard (§15) rechnen auf der DC-Kurve, gemessen gegen
  `measured_dc_power_total` (§14.3).
- **AC ist der betreiberseitige Standard:** die Haupt-Sensoren
  (`energy_production_today/_tomorrow/_d2`, `power_production_now`, die
  P10/P90-Bänder) melden AC (§14.1).
- Das DC-Modell bleibt als `*_dc`-Diagnose sichtbar (§14.2), damit die
  Grundwahrheit nachvollziehbar bleibt.

## §7 Konfiguration: `site`-Schema, Validierung, Fingerprint und Auslieferungs-Default

Die Generik-Zusage aus §2 ist nur so verbindlich wie die Feldnamen, in denen
sie sich ausdrückt. Dieser Abschnitt benennt die **öffentliche
Konfigurationsoberfläche**: die Schlüssel, die im Config-Entry persistiert
werden, im Objekt-Editor der HA-UI von Hand editierbar sind und teils in den
Config-Fingerprint (§7.7) eingehen. Die Bereichsprüfungen und ihre Fehlercodes
(Übersetzungsschlüssel der Config-Flow-Feldfehler) liegen HA-frei in
`_site_validation.py` (`validate_site`), die Typen in `core/types.py`
(`SiteConfig`, `PlaneConfig`, `HorizonRow`, `InverterGroup`).

### §7.1 Entry-Ebene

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

Der Rekonfigurationsdialog speichert strukturelle Änderungen in `entry.data`.
Dabei bleiben der bestehende Name und unbekannte Entry-Felder erhalten; veraltete
strukturelle Kopien werden im selben Update aus `entry.options` entfernt.
`async_update_entry` erhält die vollständig zusammengeführten `data`, keine
`data_updates`. Genau der Update-Listener übernimmt das anschließende Neuladen.

Nur **Laufzeitschalter** (Kill-Switches der Lernschichten §9, der Quantile
§11.2, der Ensemble-Bänder §11.3) leben in
den Options — ein strukturelles Feld dort verschattet `entry.data` dauerhaft.

**Entry-Migration (Feststellung).** Die Integration implementiert aktuell
**kein** `async_migrate_entry` — das Entry-Schema (`version = 1`) hat seit
Einführung keine Migration gebraucht: Alt-Configs laden unverändert, weil
optionale Felder nur-wenn-gesetzt serialisiert werden (§7.6) und
`SiteConfig.from_dict` fehlende Felder mit Defaults klemmt. Der Anker für eine
künftige Entry-Form-Migration ist `async_migrate_entry`; die **Store**-Migration
läuft davon getrennt über die innere `schema_version` (§16.1).

### §7.2 Site-Ebene (`site`)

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
| `display_name` | optionaler, editierbarer Anzeigename; ungesetzt ⇒ `name` | eindeutig unter allen effektiven Modulnamen; 1–100 Zeichen ohne Steuerzeichen, `bad_display_name`, `duplicate_display_name` | nein |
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

| Feld | Bereich / Regel | Fingerprint |
|---|---|---|
| `name` | eindeutig (`group_no_name`, `group_dup_name`) | nein (reine Bezeichnung) |
| `plane_names` | nicht leer, jeder Eintrag ein existierender Ebenenname; eine Ebene darf anlagenweit nur einmal vorkommen (`group_no_planes`, `group_unknown_plane`, `group_duplicate_plane`) | **ja** (bestimmt, welche Ebenen gemeinsam clippen) |
| `ac_limit_w` | > 0 und ≤ `AC_LIMIT_MAX_W` (`bad_ac_limit`) — der AC-Clamp der Gruppe (§6.4) | **ja** |
| `inverter_efficiency` | optional, geklemmt `[INVERTER_EFFICIENCY_MIN, INVERTER_EFFICIENCY_MAX]`, Default `DEFAULT_INVERTER_EFFICIENCY`; DC→AC-Kette (§6.3) | **ja** (verschiebt den DC-Clip-Punkt `ac_limit/eta`) |

### §7.6 Zwei Regeln für jedes neue Feld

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

**Keine Sentinel-Werte.** Eine fehlende Sichtweite ist **unbekannt** (`None`),
nicht „0 m": die Nebel-Regel feuert nur auf eine **gemessene** Sicht unter
`FOG_VISIBILITY_M` — ein echter 0-m-Wert ist dichter Nebel, eine
Provider-Lücke dagegen kein Nebelbeleg und löst die Regel nie aus (sonst
klassifizierte jede Datenlücke als Nebel und vergiftete die fog-Zelle). Der
Bootstrap (§12.4) mappt das Alt-Sentinel `0,0` historischer Daten weiterhin
auf „unbekannt".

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
nächtlichen Trainingspfad**: `_nightly.day_part_for_hourkey` liest die Länge per
`getattr` vom Coordinator und binnt nur dann nach Uhr, wenn sie fehlt — ein
Training läuft lieber gröber als dass jedes Sample verworfen wird. Im
**Servierpfad gibt es keinen Rückfall**: der Coordinator ruft
`solpos.hours_from_solar_noon(..., self._site.longitude)` unbedingt, und
`Site.longitude` ist ein nicht-optionales `float`. `bias.day_ahead_factor` (die
Uhr-Variante des Faktors) ist **Legacy und nicht normativ** — sie hat keine
Aufrufstelle im Produktivcode; verbindlich ist allein
`bias.day_ahead_factor_solar`.

## §9 Lernschichten

Leitsatz: **alles Gelernte ist geclampt, gegatet, abschaltbar und
rollbackbar**; Degradation ist nie still. Alle vier Schichten sind numpy-frei
und je einzeln über den Options-Flow abschaltbar.

### §9.1 Schicht 1 — Shademap (langsam, geometrisch)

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
benannte Gruppe ist erlaubt.

### §9.3 Gruppenvorschlag (`suggest_shade_groups`)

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
  liegen, werden übersprungen — das Verhältnis zweier Rauschböden ist
  bedeutungslos. Einseitig hohe Samples (modelliert hoch, gemessen niedrig =
  echte Überprognose) gehen durch; leert der Boden das Fenster, greift das
  Coverage-Gate (neutral).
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

### §9.5 Schicht 3 — Day-ahead-Bias (RLS)

Bias und Quantile lernen nur dann aus einer Stunde, wenn alle vier
verwendbaren Viertelstunden dieselbe Wolkenklasse und denselben solaren
Tagesabschnitt haben. Für die Wetterstatistik der Ausgabe zählt bei einem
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
- **Vergessensfaktor** λ = `RLS_FORGETTING_FACTOR`.
- Angewandt wird θ **stetig** über die Abschnittsgrenzen (§8).
- Ein vom Drift-Monitor automatisch deaktivierter Day-ahead-Lerner wird weder
  serviert **noch weiter trainiert**. Ändert der Betreiber die Slow-Schicht,
  ändert sich θs Eingabebasis: die Kovarianz wird deshalb wieder geöffnet und
  der abhängige Quantilring geleert; ein Wechsel der Day-ahead-Schicht leert
  den Quantilring ebenfalls. Jeder Basiswechsel setzt die davon betroffenen
  Drift-Streaks zurück.

### §9.6 Schicht 4 — Wechselrichter-η-Kalibrierung

Ein **einzelner** gelernter Skalar η_inv je Anlage, kalibriert gegen den
**Gesamt-AC-Zähler** (`ac_actual_entity`, optional invertiert über
`ac_actual_invert`). Es ist eine EMA (α 0,10, adaptiver Warm-up) der
**stündlichen** Verhältnisse `gemessene-AC / modellierte-DC`, aber nur über
**kalibrierfähige** Stunden:

- **ungeclippt je Gruppe** — `η_group · Σ DC_group` muss für **jede**
  konfigurierte Gruppe unter 90 % ihrer eigenen AC-Obergrenze liegen. Freie
  Kapazität einer Gruppe darf eine clipnahe Schwestergruppe nicht maskieren;
  eine Anlage ohne Gruppen hat keine modellierte Clip-Grenze und passiert
  dieses Gate;
- über einer **Mindestlast** (Σ DC > 100 W, sonst verzerren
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

Es ist **nie load-bearing**: kein AC-Zähler, zu wenige Samples oder ein
out-of-band-Verhältnis fallen alle auf das konfigurierte bzw. Default-η zurück;
DC-Lernen und Scoreboard bleiben unberührt. `InverterCalState` (`eta`, `n`) lädt
validate-and-clamp wie die übrigen Lerner und reitet **nicht** auf dem
Rollback-Ring (selbst-gatend).

### §9.7 Nächtlicher Trainingsjob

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
- **Kill-Switches je Lernschicht** im Options-Flow.
- **Snapshot-/Rollback-Ring** `LEARNER_SNAPSHOT_RING` (bewusst größer als
  `DRIFT_LOSS_STREAK_DAYS`, damit ein Rollback stets auf einen Stand **vor** dem
  Streak zugreift; `DRIFT_ROLLBACK_SNAPSHOTS` ist ein Legacy-Alias und **nicht**
  die wirksame Ringtiefe). Ein Snapshot je nächtlichem Lauf;
  `rollback_learners` setzt Bias, Shademap **und** Quantilzustand gemeinsam
  zurück (§16.2).
- **Validate-and-clamp beim Laden:** jede Lerner-Sektion geht durch ihr
  `from_dict`, das kaputte Werte auf neutrale Defaults klemmt. Ein korrupter
  Store ergibt neutrale Faktoren, **nie** einen Setup-Crash.

## §10 Lern-Sichtbarkeit: Messkanal-Präsenz, Verwurfssträhne, Anlaufphase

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

### §11.1 Verfahren: empirische historische Simulation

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
(`coordinator._dayahead_slot_strips`), nicht aus dem Band selbst. Ein
Intraday-Faktor > 1 dividiert sich damit heraus (das Tages-P10 fällt auf seinen
Day-ahead-Wert zurück), ein Faktor ≤ 1 behält das bereits herunterkorrigierte
Band. Das **Tages-P90** behält den Skalar (eine Aufwärtskorrektur darf die
optimistische Flanke weiten).

**Ausgabe:** über `get_forecast` (plane-agnostische Gesamt-P10/P50/P90 in 15 min
und stündlich), über optionale Tages-P10/P90-Sensoren und über die
`wh_period`-Bandattribute auf den Energie-Sensoren (§14.4). Enable-Flag Default
**AN**, Kill-Switch im Options-Flow.

### §11.3 Ensemble-Wetter-Bänder (opt-in, Standard AUS)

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

P50 = Planung; P10 = konservative Reserve; P90 = Load-Timing (Überschusslasten so
spät wie möglich, ohne Export).

## §12 Bootstrap und Re-Bootstrap: Lernzustand aus Historie rekonstruieren

### §12.1 Zweck und Verbindlichkeit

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

`balcony_solar_forecast.run_bootstrap` läuft **in-process** in den
Entwicklerwerkzeugen — ohne Long-Lived-Token, ohne `site.json`, und **immer mit
der Live-Config** dieser Installation (`coordinator._site`). Ein Site-Irrtum ist
damit strukturell ausgeschlossen.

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

Die Referenz für Tagesklarheit und Produktionsausfall berücksichtigt die
elektrische Begrenzung der gesamten Gruppe einschließlich ungemessener
Module. Erst danach wird die DC-Energie der tatsächlich gemessenen Teilmenge
summiert. Unbegrenzte Werte bleiben für die physikalische Ursachenanalyse
erhalten. Temperaturumrechnung, Begrenzung und Ausschluss von Mischstunden
verwenden dieselben fachlichen Regeln in Stunden- und Viertelstundenrechnung.

Historische Open-Meteo-Strahlungswerte sind Mittel der vorausgehenden Stunde:
`parse_hourly_payload` verschiebt ihren Endstempel um eine Stunde auf den
UTC-Intervallstart. Wolkenschichten, Sichtweite und Schneehöhe werden am Anfang dieses Intervalls nachgeschlagen. Sonnenpositionen werden am Mittelpunkt dieser Stunde
berechnet. Tagesgruppen, Ist-Zuordnung und Quantil-Evidenzdatum verwenden die
übergebene lokale Zeitzone (ohne Angabe UTC); UTC-Stundenidentitäten bleiben
auch bei Sommerzeitwechseln getrennt.

Numerisch ungültige DC-Stunden (NaN/Inf, negative, boolesche oder unlesbare
Werte), fehlende gemeterte Kanäle, eingefrorene positive Stundenfolgen und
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
über die Tageslichtstunden verteilt (bewusst grob — genau deshalb der n-Cap in
§12.5).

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

Der Quantilspeicher wird über **denselben** `quantiles.train_quantiles` befüllt
wie live: pro Stunde `relerr = gemessen / korrigiert` mit
`korrigiert = Gruppen-Clamp(θ_vor_Tag · Slow-only_vor_Tag)` in die Bins der Taxonomie aus §8,
also genau gegen die Prognose, die vor Kenntnis dieses Tages ausgegeben worden
wäre. Das Training ist datumsgefenstert auf
`QUANTILE_RING_DAYS` relativ zum **letzten Backfill-Tag**, mit denselben Ring-
und Per-Tag-Caps wie live (§11.1). Ohne dieses Seeding blieben am Tag 0 nur die
overcast-Bins trainiert und alle anderen Bänder wochenlang auf P50 kollabiert.

## §13 Degradationsleiter (nie still)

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

### §14.1 Prognose-Sensoren (AC) und die Heute-Headline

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
(mindestens null). Die bisherige Tagesprognose bleibt eigenständig.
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

### §14.2 DC-Diagnosesensoren

`power_production_now_dc` und `energy_production_today_dc` / `_tomorrow_dc` /
`_d2_dc` machen das modellinterne **DC** sichtbar; DC bleibt Lern- und
Scoreboard-Grundwahrheit (§6.5). Die η-Attribute lauten `inverter_efficiency`,
`inverter_efficiency_learned` und `inverter_efficiency_source`
(`config | learned`) — ohne AC-Zähler ist η ein wortwörtliches Config-Echo und
sagt das.

### §14.3 Ist-Messung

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

### §14.4 Volle Kurve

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

`async_get_solar_forecast(hass, config_entry_id)` liefert
`{"wh_hours": {iso_hour: wh, …}}` aus der servierten **AC**-Stundenkurve. Ohne
Prognose liefert der Hook `None` statt einer alten Kurve — das Dashboard zeigt
dann keinen Overlay statt eines stillen Altwerts (§13).

### §14.6 Diagnose-Dump (Config-Entry-Diagnostics)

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
auch bei vorhergesagtem Sonnenschein. Bei aktueller Wetterklasse `fog`
kennzeichnet zusätzlich `fog_likely` einen lokalen Nebelverdacht. Der Quotient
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
- Der `day_ahead_bias_status`-Sensor führt je Zelle zusätzlich `clamped: true`,
  wenn θ am Bandrand (`DAY_AHEAD_BIAS_MIN`/`MAX`) klebt.

### §14.7 Statusehrlichkeit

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

### §15.1 Metrikdefinitionen

- **Tages-kWh-Fehler** ist die **Primärmetrik**: der absolute Fehler der
  Tagesenergie gegen die gemessene Summe. „Tages-kWh" benennt die
  Metrik*familie*; der Ring speichert Wh.
- **Taglicht-Stunden-MAE** ist die berichtete **Zweitmetrik**: mittlerer
  absoluter Stundenfehler, **eingeschränkt auf Tageslichtstunden** (die
  Vereinigung wird auf Stunden beschränkt, in denen mindestens eine Seite
  materiell von 0 verschieden ist — Nacht- und Dämmerungszeilen dürfen den
  Mittelwert nicht verdünnen).
- **nRMSE** wird auf die installierte Anlagenleistung (kWp) normiert.
- **Stratifizierung** nach klar / bewölkt / Nebel / Winter (§8).
- **Zielkorridor:** Day-ahead nRMSE ≤ ~10 % kWp, Tages-kWh-MAE ≤ ~15 % an
  Mischtagen. Nebel bleibt die härteste Klasse; dort hilft vor allem der
  Intraday-Skalar plus breite Bänder.

### §15.2 Scoreboard-Berechnung

Die zeitliche Zulassung folgt für reguläre Wertung, Parallelvergleich
und die spätere Zählerauswertung derselben Regel. Maßgeblich ist der
spätere Zeitpunkt von Ausgabe und Berechnung. Die Prüfung umfasst die erste
positive Stunde der Referenz, beim Vergleich zusätzlich jene des Kandidaten,
sowie bestätigte frühere Messproduktion. Eine positive Stunde vor Verfügbarkeit
oder eine Ausgabe nach der lokalen Ausschlusszeit verhindert die Wertung.
Das Alter bei der Nachholung ändert diesen Entscheid nicht. Die gesonderten
Regeln für AC-Eigenverbrauch und den belegbaren Messbeginn bleiben erhalten.

Ist im Archiv eine andere Ausgabezeitzone als die aktuelle HA-Zeitzone
hinterlegt, setzt die Nachholung für diesen Tag aus. Dieselbe Datumsangabe
kann dann einen anderen UTC-Zeitraum bezeichnen. Die vorhandenen Messungen
und Wertungen bleiben erhalten. Aus dem Zonenwechsel entsteht kein
Verspätungsbeleg. Bei Rückkehr zur ursprünglichen Zone gelten wieder die
regulären Prüfungen. Ältere Ausgaben ohne Angabe der Zone durchlaufen die
bisherigen Zeit- und Abdeckungsprüfungen.

Nächtlich, **pro Vortag**, berechnet der Coordinator den Tages-kWh-Fehler der
Motor-Prognose **as issued** gegen die **gemessene** Ist-Summe, plus die
**Stunden-MAE** des Motors. Rollierendes Fenster
`DEFAULT_SCOREBOARD_WINDOW_DAYS` (**14** Tage — eine Konstante in `const.py`;
der Coordinator liest sie zwar defensiv per `cfg.get`, aber kein Feld des
Config-/Options-Flows belegt sie, betreiberseitig ist sie also **nicht**
einstellbar), **stratifiziert** nach der **dominanten Wetterklasse** des
Vortags (§8).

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
`mae_wh` in Wh DC. Die Zeitstempel im Diagnoseblock `dc_reviews` sind
UTC-Stunden- bzw. Intervallanfänge. Pro Tag stehen dort verglichene Energie,
Bias (Prognose minus Messung), belegte und fehlende Stunden sowie pro Modul
die Anzahl gültiger Messintervalle, ihre Grenzen und innere Lücken.
Bei verworfenen Auswertungen nennt `dc_review_exclusions` pro Datum den
Grund, etwa `late`, `production_collapse`, `dead_channel` oder
`frozen_channel`. Diese Tage zählen nicht zum Stundenmittel.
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
Prognosevariante. Die DC-Stundenmessungen bleiben im 14-Tage-Ring (§16.3).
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
nach archivierter Wetterklasse. Stunden mit Zellwechsel, unbekannter Klasse
oder ausschließlich Nullwerten entfallen. Die Fehler werden über die Zahl
der gültigen Stunden gewichtet.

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

### §15.5 Sensorik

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

### §16.1 Schema und Migrationsinvariante

Ein HA-`Store` je Config-Entry. Die **äußere** Store-Hülle (`STORAGE_VERSION`)
ist auf **1 gepinnt** und wird nie angehoben; migriert wird ausschließlich das
**innere** Schema (aktuell **v3**, additiv über v2).

**Migrationsinvariante (kritisch): kein Lernzustand wird je verworfen oder
zurückgesetzt.** Jeder v2-Schlüssel wird **byte-treu** durchgereicht; die neuen
v3-Sektionen (`quantile_state`, `scoreboard_state`, `comparison_ring`) werden
leer default-injiziert. Eine Migration, die irgendeinen Lernzustand verwirft, ist
ein kritischer Fehler. Der `comparison_ring` ist seit der Entfernung der externen
Vergleichsprognosen ein **Legacy-Schlüssel**: er hat keinen Schreiber und keinen
Leser mehr, bleibt aber im Schema, damit bestehende v3-Stores byte-treu laden.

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

- **Horizonttabellen-Cache** und **Last-Good-Wettercache** (§3).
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
- **Actuals-Ring** (Tagesenergie je Modul) und **Hourly-Actuals-Ring**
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

### §16.3 Schreibsemantik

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

Ein fehlender oder ungültiger Cachezeitpunkt einschließlich eines Überlaufs
bei der Umrechnung nach UTC verwirft ausschließlich den Wettercache. Danach
ist ein neuer Abruf möglich. Ältere Zeitangaben ohne Offset gelten als UTC.

**Validate-and-clamp je Sektion:** jede Sektion läuft durch ihre klemmende
Dataclass. Ein korrupter, falsch geformter oder unbekannter Blob ergibt eine
**neutrale** Sektion, **nie** einen Setup-Crash (auch bei nichtendlichen oder
überlaufenden Zählern), und lässt alle übrigen Sektionen
byte-treu. Auf sauberen Daten ist der Round-Trip die Identität.

### §16.5 Deinstallation und Cleanup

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

**Zweck:** für ein wählbares Modul und ein wählbares lokales Datum die
Sonnenbahn (Elevation über Sonnen-Azimut) mit der **effektiven** Beam-Transmittanz
τ zeigen, die die Prognose an jeder Sonnenposition tatsächlich anwendet
(statischer Konfig-Horizont, per Shrinkage geblendet mit der gelernten
Shademap), plus zwei Horizontlinien (statisch und gelernt). Es ist das
interaktive Gegenstück zur `dump_shademap`-Polartabelle.

### §17.1 Entitäten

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
  abweichend;
- `horizon_azimuth` / `static_horizon` / `shade_horizon` — Horizontlinien auf
  einem Azimut-Raster über die Tageslichtspanne;
- Zusammenfassung: `shaded_fraction`, `mean_transmittance`,
  `has_learned_data` / `learned_bins` (**nur** Bins des visualisierten
  Halbjahrs — Bins des anderen Halbjahrs können die gezeigte Kurve nie
  beeinflussen), `sunrise` / `sunset`, `max_elevation`,
  `axis_azimuth_min` / `axis_azimuth_max` (die jahresstabile Achsenspanne aus
  beiden Sonnenwenden).

### §17.2 Semantik: engine-exakt, nie schöner als die Prognose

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

`core/shadeprofile.py` ist pur und HA-frei. Sonnenbahn: der lokale Tag in
`SHADE_PROFILE_STEP_MINUTES`-Schritten, nur Samples mit Elevation > 0.
Horizontlinien: Azimut-Raster `SHADE_PROFILE_AZ_STEP_DEG` über die
Tageslicht-Azimutspanne; die gelernte Verschattungshorizont-Linie ist je Azimut
die höchste Elevation mit effektivem τ < `SHADE_PROFILE_TAU_THRESHOLD`,
gescannt in `SHADE_PROFILE_EL_SCAN_DEG`-Schritten. Der Day-of-Year
(Halbjahres-Split und Laub-Rampe) stammt vom **lokalen Kalenderdatum** — eine
dokumentierte Näherung, die für CET/CEST mit der Engine identisch ist.

## §18 Dashboard und mitgelieferte Lovelace-Karten

### §18.1 Referenz-Dashboard (nur Bordmittel)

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

Statt das Referenz-YAML zu kopieren und Objekt-IDs von Hand anzupassen, richtet
`balcony_solar_forecast.install_dashboard` das Dashboard mit den **echten
Entity-IDs dieser Installation** ein. Der Betreiber legt **einmal** über die UI
ein leeres Dashboard an und ruft dann die Aktion auf.

Der HA-freie Generator in `_dashboard.py` erzeugt vier Ansichten in der
HA-Sprache (Deutsch, ansonsten Englisch). Er verwendet die vorhandenen
Entitäten und die beiden mitgelieferten Karten. Nicht vorhandene Quellen
dürfen weder als gemessene Null noch als vollständige Anlage erscheinen.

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

**Gemeinsame Kartenverträge.** Registry-Auflösung und Servicezugriff liegen in
`frontend/card_data.js`, der HA-Kalender in `site_calendar.js`, zugängliche
UI-Bausteine in `card_ui.js`. Der Registry-Cache gehört zur Websocket-Verbindung,
nicht zum kurzlebigen `hass`-Stateobjekt. Ein gemeinsames Abonnement für
`entity_registry_updated` aktualisiert Umbenennungen und Entfernungen; die
letzte entfernte Karte meldet es ab. Eine unveränderte Kartenkonfiguration verwendet die bereits aufgelösten IDs bis zur nächsten Registry-Änderung erneut. Überholte Antworten ersetzen keinen
neueren Registrystand. Fehlgeschlagene Erkennung ist erneut
versuchbar. Optionales `entry_id` wählt die Anlage explizit, alternativ wird sie
aus einem expliziten Integrationssensor abgeleitet. Bei mehreren Anlagen ohne
eindeutige Auswahl erscheint ein Hinweis. Der Dashboard-Generator trägt die
Entry-ID ein; alle Profil- und Archivaufrufe bleiben an diese Anlage gebunden.
Beide Diagramme erhalten bei Zustandsupdates Tastaturfokus und aufgeklappte
Wertetabellen. Stundenlücken bleiben „—“; Wochen-Teilsummen werden mit `*`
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

`custom:balcony-power-history-card` (`frontend/power_history_card.js`) zeigt im
Stil des Energie-Dashboards **gestapelte stündliche Balken der gemessenen
Produktion je Modul** (aus den Recorder-Stundenstatistiken der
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
die bisherigen Messwerte. Fehlende Berechtigung, noch fehlende Statistiken
und technischer Ausfall werden soweit unterscheidbar getrennt angezeigt.

**Tages-/Wochennavigation** (karten-lokal, nicht persistiert): eine Kopfzeile
`◀ [Label] ▶` blättert den gewählten Tag (▶ deaktiviert am heutigen Tag); ein
**Tag|Woche**-Umschalter zeigt eine Wochenansicht mit sieben gestapelten
Tagesbalken. Alle sieben Tage werden aus **Stunden**statistiken summiert
(Stundenmittel × 1 h). Vor der Summation verwirft die Karte negative,
nicht-endliche oder oberhalb des indexgleichen `source_limits_w` liegende
Modulstunden. Die Stundenauflösung ist auch für abgeschlossene Tage verbindlich:
ein einzelner Ausreißer darf nicht durch einen Tagesmittelwert verdünnt und
dadurch unentdeckt in den Balken gelangen. Zugleich wird der laufende Tag nicht
auf 24 Stunden extrapoliert. Das Fenster endet am gewählten Tag und springt in
7-Tages-Schritten.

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

**Antwortvertrag `get_issued_forecast`** (gilt auch für §16.2 und §19):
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
angewandte Korrektur sichtbar. Ein Fehltreffer ist **kein Fehler**.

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
`state`, `reason`, `forecast_class`, `persistent_damping`, `fog_likely`,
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

### §18.5 Auslieferung und Registrierung

Beide Karten werden unter dem gemeinsamen statischen Prefix
`/balcony_solar_forecast/frontend/` ausgeliefert und in `_frontend._CARDS`
geführt. Im **Lovelace-Storage-Modus** werden sie beim Start automatisch je als
Dashboard-Ressource (Modul-Typ) registriert, sodass sie direkt im Kartenwähler
erscheinen; jede Ressourcen-URL ist per `?v=<INTEGRATION_VERSION>`
cache-gebustet. Die drei lokalen Shared-Module übernehmen denselben
Versionsparameter und werden statisch mitgeliefert, aber nicht als eigene
Lovelace-Ressourcen registriert. Im **YAML-Modus** wird
statt der Registrierung ein INFO-Hinweis mit den manuell einzutragenden
Ressourcenzeilen geloggt.

Die Registrierung ist ein Zusatznutzen, **nie ein Setup-Blocker**: jeder Fehler
wird geschluckt und protokolliert. Der opt-in-ApexCharts-Pfad
(`dashboards/shade_profile_apexcharts.yaml`, `custom:apexcharts-card`) bleibt das
einzige bewusst optionale HACS-Artefakt; Details in `docs/DASHBOARD.md`.

## §19 Aktionen (Services): Inventar, Registrierung, Lese-/Schreibgrenze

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
  `get_shade_profile`, `get_issued_forecast`, `run_bootstrap`) lösen über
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

**Berechtigungen.** Für `run_bootstrap` einschließlich Probelauf,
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

## §20 Konventionen und Inbetriebnahme-Checkliste

### §20.1 Azimut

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

Neigung ist gegen die **Horizontale** gemessen: 0 = flach liegend, **90 =
senkrecht** (fassadenparallel).

### §20.3 Inbetriebnahme-Checkliste (klarer Tag)

Pflicht nach der Erstkonfiguration und nach **jeder** Geometrieänderung. An
einem klaren Tag prüfen:

1. **Peak-Zeiten je Ebene** in plausibler Reihenfolge (Ost-Ebenen früh, Süd um
   den wahren Mittag, West-Ebenen am Nachmittag).
2. **Nachmittags-Cutoff sichtbar**, wo ein Hindernis konfiguriert ist.
3. **Modellierte vs. gemessene Kanalleistung** an 2–3 Sonnenständen innerhalb
   **±20 %**.
4. **Kein Output nachts**, plausible Winterflaute.

## §21 Qualitätssicherung: Referenzvektoren, Anker und maschinelle Wächter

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
`tests/core/reference_vectors.json` eingecheckt;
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
Die Zweigabdeckung wird getrennt berichtet. Gezielte Mutationen prüfen
Gruppengrenzen, Alter der Messung, Nachholen fehlender Tage, Leistungsdimension,
Importschema, Veröffentlichungsraster und Adminregistrierung. Jede unveränderte
Probe muss erfolgreich sein und nach dem Eingriff an der fachlichen Aussage
scheitern. Die portable Suite deaktiviert das PHACC-Plugin. Die separate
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

**SPEC-Integritätswächter** (`tests/test_spec_integrity.py`):

- (a) jede `SPEC §x.y`-Zitierung in `custom_components/`, `tests/`, `scripts/`,
  `dashboards/` und `docs/` löst auf eine reale Überschrift dieses Dokuments auf;
- (b) jede Aktion aus `services.yaml` ist hier benannt;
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
