"""Shape-controlled Open-Meteo payload blocks without HA imports."""

from datetime import datetime


def _minutely_block(n: int, start_iso: str = "2026-07-05T00:15") -> dict:
    """Build ``n`` 15-min samples with distinguishable values."""
    base = datetime.fromisoformat(start_iso)
    from datetime import timedelta

    times = [(base + timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M") for i in range(n)]
    return {
        "time": times,
        "shortwave_radiation": [float(i) for i in range(n)],
        "direct_normal_irradiance": [float(i) * 2 for i in range(n)],
        "diffuse_radiation": [float(i) * 0.5 for i in range(n)],
        "temperature_2m": [10.0 + i * 0.1 for i in range(n)],
    }


def _hourly_block(hours: int, start_iso: str = "2026-07-05T00:00") -> dict:
    base = datetime.fromisoformat(start_iso)
    from datetime import timedelta

    times = [(base + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    return {
        "time": times,
        "cloud_cover_low": [80.0] * hours,
        "cloud_cover_mid": [10.0] * hours,
        "cloud_cover_high": [0.0] * hours,
        "visibility": [20000.0] * hours,
        "snowfall": [0.0] * hours,
        "snow_depth": [0.0] * hours,
    }
