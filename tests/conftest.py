"""Test fixtures: small fake API payloads shaped exactly like Open-Meteo's responses."""
import json
from datetime import date, timedelta

import pytest

RUN_DATE = date(2026, 11, 28)
DAYS = [RUN_DATE - timedelta(days=n) for n in (3, 2, 1, 0)]  # last day = today (partial)


def make_weather(base_temp: float) -> dict:
    return {
        "daily": {
            "time": [d.isoformat() for d in DAYS],
            "temperature_2m_max": [base_temp + i for i in range(len(DAYS))],
            "temperature_2m_min": [base_temp - 10 + i for i in range(len(DAYS))],
            "precipitation_sum": [0.0, 1.2, 0.0, 0.4],
            "wind_speed_10m_max": [10.5, 12.0, 8.3, 9.9],
        }
    }


def make_air_quality(pm25: float, missing_hours_on_day: int | None = None) -> dict:
    times, pm25s, pm10s = [], [], []
    for day_index, d in enumerate(DAYS):
        for hour in range(24):
            times.append(f"{d.isoformat()}T{hour:02d}:00")
            gap = missing_hours_on_day == day_index and hour < 10
            pm25s.append(None if gap else pm25 + hour)
            pm10s.append(None if gap else 2 * pm25 + hour)
    return {"hourly": {"time": times, "pm2_5": pm25s, "pm10": pm10s}}


@pytest.fixture
def raw_dir(tmp_path):
    """A raw folder for Delhi (city 1) and Bengaluru (city 2)."""
    files = {
        "weather_1.json": make_weather(28.0),
        "air_quality_1.json": make_air_quality(150.0, missing_hours_on_day=1),
        "weather_2.json": make_weather(26.0),
        "air_quality_2.json": make_air_quality(20.0),
    }
    for name, payload in files.items():
        (tmp_path / name).write_text(json.dumps(payload))
    return tmp_path
