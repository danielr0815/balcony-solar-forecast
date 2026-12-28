## Was und warum

<!-- Ein Absatz: welches Verhalten ändert sich, und was war der Anlass
     (Messbefund, Incident, Review-Punkt)? -->

## Anforderungen und Architekturentscheidungen

- Betroffene REQ-IDs und Abnahmekriterien oder Begründung ohne Vertragsänderung
  <!-- REQ-IDs und erwartetes Verhalten -->
- Neue oder aktualisierte ADR-IDs oder Begründung ohne neue Entscheidung
  <!-- ADR-IDs zu Architektur, Schnittstellen, Prognosemodell, Mess- oder Lerndaten -->

## Checkliste

- [ ] **Verknüpfungen geprüft**. SPEC, Anforderungen, ADRs, Code und Tests
      sind im Vertragsregister verbunden. Der Registercheck ist grün.
      <!-- uv run --no-sync python scripts/check_traceability.py -->

- [ ] **SPEC nachgezogen** — `docs/SPEC.md` beschreibt das neue Verhalten
      thematisch einsortiert (SPEC §1.3 „Änderungsregeln"; Abschnittsnummern
      sind append-only, kein Versionsbezug im Text, Historie gehört nach
      `docs/HISTORIE.md`). *Oder* hier begründet, warum keine
      Vertragsänderung nötig ist (reines Refactoring, nur Tests, nur Tooling):
      <!-- Begründung -->
- [ ] **Versionsstempel** im SPEC-Kopf („Gilt für Version") gezogen, falls
      dies ein Release-PR ist — der Wächter vergleicht ihn mit
      `const.INTEGRATION_VERSION`.
- [ ] **Wirksame Tests nachgewiesen** — Bugfix-Tests scheitern auf dem
      Parent-Commit semantisch; Refactorings zeigen Gleichheit mit dem alten
      Verhalten. Ergänzende Vertragstests nutzen unabhängige Erwartungen oder
      erkennen eine gezielte semantische Mutation (CLAUDE.md Regel 6).
- [ ] **`ruff check .` sauber und volle Suite grün**
      (`pytest tests -p no:homeassistant`, kein zusätzliches `-q`;
      kein `ruff format`).
- [ ] **Abwärtskompatibilität optionaler Config-Felder** — neue optionale
      Felder werden in `to_dict()` nur-wenn-gesetzt serialisiert (eine
      Alt-Config ergibt byte-identisch dasselbe Dict); ein Feld, das die
      RAW-Kurve verändert, ist im Config-Fingerprint ergänzt (SPEC §7.6).
      Store-Migrationen sind additiv und verwerfen keinen Lernzustand.
- [ ] **CHANGELOG.md** unter `[Unreleased]` ergänzt.
- [ ] **Version nur im Release-PR** angefasst — und dann an allen drei Stellen
      synchron (`manifest.json`, `pyproject.toml`, `const.INTEGRATION_VERSION`)
      **vor** dem Tag.
