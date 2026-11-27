"""Central configuration: cities, API endpoints and file paths."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "warehouse.db"

TIMEZONE = "Asia/Kolkata"
PAST_DAYS = 7  # re-pull the last week every run, so late corrections are picked up

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

WEATHER_DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "wind_speed_10m_max",
]
AIR_QUALITY_HOURLY_VARS = ["pm2_5", "pm10"]

# city_id, name, state, latitude, longitude
CITIES = [
    (1, "Delhi", "Delhi", 28.6139, 77.2090),
    (2, "Bengaluru", "Karnataka", 12.9716, 77.5946),
    (3, "Mumbai", "Maharashtra", 19.0760, 72.8777),
    (4, "Chennai", "Tamil Nadu", 13.0827, 80.2707),
    (5, "Kolkata", "West Bengal", 22.5726, 88.3639),
    (6, "Hyderabad", "Telangana", 17.3850, 78.4867),
    (7, "Lucknow", "Uttar Pradesh", 26.8467, 80.9462),
    (8, "Mathura", "Uttar Pradesh", 27.4924, 77.6737),
]

# PM2.5 (ug/m3, 24h average) bands from India's National Air Quality Index (CPCB)
PM25_BANDS = [
    (30, "Good"),
    (60, "Satisfactory"),
    (90, "Moderate"),
    (120, "Poor"),
    (250, "Very Poor"),
    (float("inf"), "Severe"),
]
