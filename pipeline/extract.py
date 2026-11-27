"""Extract: pull raw JSON from the Open-Meteo APIs and land it unchanged on disk.

Raw files are kept exactly as the API returned them, so any run can be
re-processed later without calling the API again (see `run.py --from-raw`).
"""
import json
import logging
import time
from pathlib import Path

import requests

from . import config

log = logging.getLogger(__name__)


def fetch_json(url: str, params: dict, retries: int = 3, backoff: float = 2.0) -> dict:
    """GET a JSON payload, retrying on network errors and 5xx responses."""
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, timeout=30)
            if resp.status_code >= 500:
                raise requests.HTTPError(f"server error {resp.status_code}")
            resp.raise_for_status()
            return resp.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if attempt == retries:
                raise
            wait = backoff ** attempt
            log.warning("Attempt %d failed for %s (%s); retrying in %.0fs", attempt, url, exc, wait)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _weather_params(lat: float, lon: float) -> dict:
    return {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(config.WEATHER_DAILY_VARS),
        "past_days": config.PAST_DAYS,
        "forecast_days": 1,
        "timezone": config.TIMEZONE,
    }


def _air_quality_params(lat: float, lon: float) -> dict:
    return {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(config.AIR_QUALITY_HOURLY_VARS),
        "past_days": config.PAST_DAYS,
        "forecast_days": 1,
        "timezone": config.TIMEZONE,
    }


def extract_all(run_dir: Path) -> Path:
    """Fetch weather + air quality for every city and write raw JSON into run_dir."""
    run_dir.mkdir(parents=True, exist_ok=True)
    for city_id, name, _state, lat, lon in config.CITIES:
        sources = {
            "weather": (config.WEATHER_URL, _weather_params(lat, lon)),
            "air_quality": (config.AIR_QUALITY_URL, _air_quality_params(lat, lon)),
        }
        for source, (url, params) in sources.items():
            payload = fetch_json(url, params)
            out = run_dir / f"{source}_{city_id}.json"
            out.write_text(json.dumps(payload))
            log.info("Extracted %s for %s -> %s", source, name, out.name)
    return run_dir
