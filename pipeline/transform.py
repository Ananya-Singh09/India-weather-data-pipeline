"""Transform: turn raw API JSON into one clean row per city per day."""
import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import config


def pm25_category(value: float) -> str | None:
    """Map a daily average PM2.5 value to its India NAQI category."""
    if pd.isna(value):
        return None
    for upper, label in config.PM25_BANDS:
        if value <= upper:
            return label
    return None


def parse_weather(payload: dict, city_id: int) -> pd.DataFrame:
    daily = payload["daily"]
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(daily["time"]).date,
            "temp_max_c": daily["temperature_2m_max"],
            "temp_min_c": daily["temperature_2m_min"],
            "precipitation_mm": daily["precipitation_sum"],
            "wind_max_kmh": daily["wind_speed_10m_max"],
        }
    )
    df.insert(0, "city_id", city_id)
    return df


def parse_air_quality(payload: dict, city_id: int) -> pd.DataFrame:
    """Hourly PM readings -> daily average and peak."""
    hourly = payload["hourly"]
    df = pd.DataFrame(
        {
            "ts": pd.to_datetime(hourly["time"]),
            "pm2_5": pd.to_numeric(hourly["pm2_5"], errors="coerce"),
            "pm10": pd.to_numeric(hourly["pm10"], errors="coerce"),
        }
    )
    df["date"] = df["ts"].dt.date
    daily = (
        df.groupby("date")
        .agg(
            pm25_avg=("pm2_5", "mean"),
            pm25_max=("pm2_5", "max"),
            pm10_avg=("pm10", "mean"),
            hours_reported=("pm2_5", "count"),
        )
        .reset_index()
    )
    daily.insert(0, "city_id", city_id)
    return daily


def transform_run(run_dir: Path, run_date: date) -> pd.DataFrame:
    """Build the fact table rows for every raw file pair found in run_dir.

    Only complete days (strictly before run_date) are kept, because today's
    data is still partial.
    """
    frames = []
    for city_id, *_ in config.CITIES:
        w_file = run_dir / f"weather_{city_id}.json"
        aq_file = run_dir / f"air_quality_{city_id}.json"
        if not w_file.exists() or not aq_file.exists():
            continue
        weather = parse_weather(json.loads(w_file.read_text()), city_id)
        air = parse_air_quality(json.loads(aq_file.read_text()), city_id)
        frames.append(weather.merge(air, on=["city_id", "date"], how="left"))

    if not frames:
        raise FileNotFoundError(f"No raw files found in {run_dir}")

    df = pd.concat(frames, ignore_index=True)
    df = df[df["date"] < run_date]
    df = df.drop_duplicates(subset=["city_id", "date"], keep="last")

    # A day with fewer than 18 of 24 hourly readings is too patchy to trust.
    patchy = df["hours_reported"].fillna(0) < 18
    df.loc[patchy, ["pm25_avg", "pm25_max", "pm10_avg"]] = None

    for col in ["temp_max_c", "temp_min_c", "precipitation_mm", "wind_max_kmh",
                "pm25_avg", "pm25_max", "pm10_avg"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(2)

    df["aqi_category"] = df["pm25_avg"].apply(pm25_category)
    df["date_id"] = df["date"].map(lambda d: int(d.strftime("%Y%m%d")))
    return df.drop(columns=["hours_reported"]).sort_values(["city_id", "date"]).reset_index(drop=True)
