"""Synthetic site and targets for prospective capture tests."""

from datetime import UTC, datetime, timedelta

DAY = "2026-06-21"


START = datetime.fromisoformat(DAY + "T10:00:00").replace(tzinfo=UTC)


PLAN = {
    "timezone": "Europe/Berlin",
    "entry_id": "synthetic",
    "dc_sources": {"A": "sensor.dc_a", "B": "sensor.dc_b"},
    "targets": [START.isoformat(), (START + timedelta(hours=1)).isoformat()],
    "development_end": "2026-06-19",
    "selection_end": "2026-06-20",
    "licence": "CC0-1.0 synthetic example",
}
