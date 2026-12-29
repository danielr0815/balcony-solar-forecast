# Architekturentscheidungen

Stand 29.12.2026. Maßgeblich ist die [SPEC](../SPEC.md).
Die [Historie, §H6](../HISTORIE.md#h6-entscheidungspunkte-d-p1--d-p11)
bewahrt die ursprünglichen Ziele und Betreiberentscheidungen. Die folgenden
Codepfade beginnen unter `custom_components/balcony_solar_forecast/`.

| Beschluss | Heutige Geltung | Vertrag und Code |
| --- | --- | --- |
| D-P1 | Gültig. Eigenständige HA-Integration mit Standard-Schnittstellen. | SPEC §2 und §14, `__init__.py` mit `async_setup` · [REQ-SYS-0001](../requirements/SYS.md#req-sys-0001) |
| D-P2 | Gültige Wetterquelle sind Open-Meteo-Rohkomponenten. Die frühere Zahl von einem Abruf ist keine Obergrenze für Ensemble und Historie. | SPEC §3, §11.3 und §12.4, `fetcher.py` mit `build_params` · [REQ-WTH-0001](../requirements/WTH.md#req-wth-0001) |
| D-P3 | Gültig. Hay-Davies mit Standardbibliothek. | SPEC §4.3, `core/transpose.py` mit `hay_davies_poa` · [REQ-PHY-0007](../requirements/PHY.md#req-phy-0007) |
| D-P4 | Gültig für Ebenenhorizonte, Transmission, Saison und diffuse Sicht. Die Beschaffung vor Ort bleibt frei. | SPEC §5.2 und §5.3, `core/horizon.py` mit `transmittance_at` und `sky_view_factor` · [REQ-GEO-0006](../requirements/GEO.md#req-geo-0006) |
| D-P5 | Erweitert. Langsame Shademap und schneller Intraday-Skalar werden durch Bias und AC-Kalibrierung ergänzt. | SPEC §9, §9.1 und §9.4, `core/shademap.py` mit `geometry_transmittance`, `core/bias.py` mit `compute_intraday_scalar` · [REQ-LRN-0005](../requirements/LRN.md#req-lrn-0005) |
| D-P6 | Historische Betreiberwahl. Die externe Vergleichsanlage ist keine Laufzeitvoraussetzung. Der frühere Vergleichsring bleibt als Altbestand lesbar. | SPEC §15.2 und §16.1, `_store_state.py` mit `_coerce_comparison_ring` · [REQ-STO-0006](../requirements/STO.md#req-sto-0006) |
| D-P7 | Präzisiert. Sensoren, Aktionen und Energy-Hook liefern unterschiedliche Messbasen. Das empirische DC-P50 unterscheidet sich von der AC-Punktprognose. | SPEC §11.2 und §14, `core/quantiles.py` mit `band_curve_from_corrected` · [REQ-API-0002](../requirements/API.md#req-api-0002) |
| D-P8 | Eingeschränkt. Schalter, Begrenzung und Wiederherstellung hängen von der jeweiligen Schicht ab. | SPEC §9.6, §9.8, §13 und §16.2, `store.py` mit `ForecastStore.push_snapshot` · [REQ-LRN-0006](../requirements/LRN.md#req-lrn-0006) |
| D-P9 | Gültig für die generische Anlagenkonfiguration. Optionaler Hoymiles-Adapter und passiver M4/M8-Versuch haben engere Voraussetzungen. | SPEC §2, §7.2, §7.8 und §15.2, `core/types.py` mit `SiteConfig.from_dict` · [REQ-CFG-0008](../requirements/CFG.md#req-cfg-0008) |
| D-P10 | Die gemeinsame Einführung ist abgeschlossen. Für die Attribution bleiben ausgegebene RAW-, Slow-only- und korrigierte Kurven maßgeblich. | SPEC §9.7 und §16.2, `_nightly.py` mit `snapshot_issued` · [REQ-STO-0007](../requirements/STO.md#req-sto-0007) |
| D-P11 | Scoreboard, Quantilbänder und Dashboard sind umgesetzt. Externe Vergleichsprognosen entfallen. Ein Wechsel des Verbrauchers bleibt eine eigene Betreiberentscheidung. | SPEC §11.2, §15.1, §15.2 und §18.2, `core/scoreboard.py` mit `score_day` · [REQ-EVA-0004](../requirements/EVA.md#req-eva-0004) |

## Einzelentscheidungen

- [ADR-0022](ADR-0022-horizont-tau-und-diffus-floor.md) akzeptiert H-A und D2. D3 bleibt zurückgestellt. Die [Begleitrechnung](ADR-0022-rechnungen-diffus-floor.md) belegt die Herleitung.
- [ADR-0023](ADR-0023-onboarding-standortkonfiguration.md) dokumentiert den umgesetzten Assistenten und weiterführende Vorschläge.
- [ADR-0024](ADR-0024-postclip-korrekturen-und-positive-himmelsintegration.md) hält die Postclip-Referenz und die positive Himmelsintegration fest.
- [ADR-0025](ADR-0025-stabile-modulidentitaet-und-anzeigenamen.md) trennt stabile Modul-ID und editierbares Label.
- [ADR-0026](ADR-0026-zeit-und-lernevidenz.md) regelt Zeitbezug, Messbelege und historischen Zugriff.
- [ADR-0027](ADR-0027-publikation-und-speicherung.md) trennt Veröffentlichung und bestätigte Speicherung.
- [ADR-0028](ADR-0028-vertragsregister.md) regelt stabile Kennungen und die Generierung.

- [ADR-0029](ADR-0029-ac-messung-bei-dunkelheit.md) begründet die Sperre bei anhaltender scheinbarer AC-Erzeugung im Dunkeln.
- [ADR-0030](ADR-0030-intraday-schwachlicht.md) begründet die gedämpfte Intraday-Korrektur bei anhaltendem Schwachlicht.

- [ADR-0031](ADR-0031-ci-pruefprofile.md) ordnet Tests nach Anlass und erhält die vollständige Freigabeprüfung.
- [ADR-0032](ADR-0032-naechtliche-lernschritte.md) begründet die optionale Schrittgrenze des Nachtlernens.
- [ADR-0033](ADR-0033-wetterlage-und-lernklasse.md) trennt Wetterdiagnose und bestehende Lernzellen.
- [ADR-0034](ADR-0034-verlauf-und-messdauer.md) bindet DC-Energie im Verlauf an die Messdauer.
- [ADR-0035](ADR-0035-dc-betriebsfenster.md) beschreibt den Vergleich über gemeinsame Betriebsstunden.

- [ADR-0036](ADR-0036-ac-messwege.md) beschreibt die getrennte Prüfung der Wechselrichter und des AC-Anlagenzählers.
- [ADR-0037](ADR-0037-revisionen-der-tagesprognose.md) bindet den Verlauf an veröffentlichte Tageswerte und belegte Änderungen der Eingaben.
- [ADR-0038](ADR-0038-vorlaufvergleich.md) legt die Zeitfenster, Messbasis und Aufbewahrung für Vorlaufvergleiche fest.

Die [Prüfmatrix](../traceability/README.md) führt von der SPEC zu Tests und Implementierung.
