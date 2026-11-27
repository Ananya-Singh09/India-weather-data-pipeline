"""Load: write clean rows into a SQLite star schema with idempotent upserts."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS dim_city (
    city_id   INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    state     TEXT NOT NULL,
    latitude  REAL NOT NULL,
    longitude REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_id    INTEGER PRIMARY KEY,   -- YYYYMMDD
    date       TEXT NOT NULL,
    year       INTEGER NOT NULL,
    month      INTEGER NOT NULL,
    day        INTEGER NOT NULL,
    weekday    TEXT NOT NULL,
    is_weekend INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_daily_weather (
    city_id          INTEGER NOT NULL REFERENCES dim_city(city_id),
    date_id          INTEGER NOT NULL REFERENCES dim_date(date_id),
    temp_max_c       REAL,
    temp_min_c       REAL,
    precipitation_mm REAL,
    wind_max_kmh     REAL,
    pm25_avg         REAL,
    pm25_max         REAL,
    pm10_avg         REAL,
    aqi_category     TEXT,
    loaded_at        TEXT NOT NULL,
    PRIMARY KEY (city_id, date_id)
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    status       TEXT NOT NULL,
    rows_loaded  INTEGER,
    message      TEXT
);
"""

FACT_COLUMNS = [
    "city_id", "date_id", "temp_max_c", "temp_min_c", "precipitation_mm",
    "wind_max_kmh", "pm25_avg", "pm25_max", "pm10_avg", "aqi_category",
]


def connect(db_path: Path = config.DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert_dim_city(conn: sqlite3.Connection) -> None:
    conn.executemany(
        """INSERT INTO dim_city (city_id, name, state, latitude, longitude)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(city_id) DO UPDATE SET
             name=excluded.name, state=excluded.state,
             latitude=excluded.latitude, longitude=excluded.longitude""",
        config.CITIES,
    )


def upsert_dim_date(conn: sqlite3.Connection, dates) -> None:
    rows = []
    for d in sorted(set(dates)):
        rows.append((
            int(d.strftime("%Y%m%d")), d.isoformat(), d.year, d.month, d.day,
            d.strftime("%A"), int(d.weekday() >= 5),
        ))
    conn.executemany(
        """INSERT OR IGNORE INTO dim_date
           (date_id, date, year, month, day, weekday, is_weekend)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def upsert_facts(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Insert new rows and overwrite existing ones for the same city and day."""
    loaded_at = _now()
    records = [
        tuple(None if pd.isna(v) else v for v in row) + (loaded_at,)
        for row in df[FACT_COLUMNS].itertuples(index=False, name=None)
    ]
    update_cols = ", ".join(f"{c}=excluded.{c}" for c in FACT_COLUMNS[2:] + ["loaded_at"])
    conn.executemany(
        f"""INSERT INTO fact_daily_weather ({", ".join(FACT_COLUMNS)}, loaded_at)
            VALUES ({", ".join("?" * (len(FACT_COLUMNS) + 1))})
            ON CONFLICT(city_id, date_id) DO UPDATE SET {update_cols}""",
        records,
    )
    return len(records)


def load(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Load dimensions and facts in a single transaction."""
    with conn:
        upsert_dim_city(conn)
        upsert_dim_date(conn, df["date"])
        return upsert_facts(conn, df)


def export_csv(conn: sqlite3.Connection, out_path: Path) -> None:
    """Write a readable, denormalised CSV of the whole fact table (browsable on GitHub)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.read_sql_query(
        """SELECT d.date, c.name AS city, c.state, f.temp_max_c, f.temp_min_c,
                  f.precipitation_mm, f.wind_max_kmh, f.pm25_avg, f.pm25_max,
                  f.pm10_avg, f.aqi_category
           FROM fact_daily_weather f
           JOIN dim_city c USING (city_id)
           JOIN dim_date d USING (date_id)
           ORDER BY d.date DESC, c.name""",
        conn,
    )
    df.to_csv(out_path, index=False)


def start_run(conn: sqlite3.Connection) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO pipeline_runs (started_at, status) VALUES (?, 'running')", (_now(),)
        )
    return cur.lastrowid


def finish_run(conn: sqlite3.Connection, run_id: int, status: str,
               rows: int | None = None, message: str | None = None) -> None:
    with conn:
        conn.execute(
            """UPDATE pipeline_runs SET finished_at=?, status=?, rows_loaded=?, message=?
               WHERE run_id=?""",
            (_now(), status, rows, message, run_id),
        )
