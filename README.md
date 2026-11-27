# India Weather & Air Quality Data Pipeline

An automated ETL pipeline that collects daily weather and air-quality data for 8 Indian cities, cleans and validates it, and loads it into a star-schema SQLite warehouse. It runs every morning on GitHub Actions and commits the updated warehouse back to this repo.

**Stack:** Python, Pandas, SQL (SQLite), Requests, Pytest, GitHub Actions, Render

**Live dashboard:** [india-weather-dashboard.onrender.com](https://india-weather-dashboard.onrender.com) (free tier: the first load after a quiet spell can take up to a minute)

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo Weather API] --> E[Extract<br/>retries + backoff]
    B[Open-Meteo Air Quality API] --> E
    E --> R[(Raw JSON<br/>landing zone)]
    R --> T[Transform<br/>Pandas]
    T --> Q{Data quality<br/>checks}
    Q -- pass --> L[Load<br/>idempotent upsert]
    Q -- fail --> X[Run logged as failed,<br/>nothing loaded]
    L --> W[(SQLite warehouse<br/>star schema)]
    W --> S[SQL analysis]
    W --> C[CSV export]
    W --> D[Dashboard on Render<br/>redeploys on each data commit]
    G[GitHub Actions<br/>daily 07:00 IST] -.triggers.-> E
```

| Stage | File | What it does |
| --- | --- | --- |
| Extract | `pipeline/extract.py` | Calls two APIs per city, retries on failures, saves the raw JSON unchanged |
| Transform | `pipeline/transform.py` | Aggregates hourly PM2.5/PM10 to daily average and peak, joins with daily weather, keeps only complete days, assigns the India NAQI category |
| Validate | `pipeline/quality.py` | Checks for duplicate keys, nulls, impossible values (min temp above max, negative rainfall or PM) and missing data; stops the run if any fail |
| Load | `pipeline/load.py` | Upserts into dimension and fact tables in one transaction, logs every run |
| Orchestrate | `.github/workflows/pipeline.yml` | Runs tests, then the pipeline, every day, and commits the result |
| Serve | `dashboard/app.py`, `render.yaml` | Read-only web dashboard and JSON API (`/api/latest`, `/api/history`, `/api/runs`) hosted on Render |

## Data model

```mermaid
erDiagram
    dim_city ||--o{ fact_daily_weather : has
    dim_date ||--o{ fact_daily_weather : has
    dim_city {
        int city_id PK
        text name
        text state
        real latitude
        real longitude
    }
    dim_date {
        int date_id PK "YYYYMMDD"
        text date
        int year
        int month
        text weekday
        int is_weekend
    }
    fact_daily_weather {
        int city_id PK
        int date_id PK
        real temp_max_c
        real temp_min_c
        real precipitation_mm
        real wind_max_kmh
        real pm25_avg
        real pm25_max
        real pm10_avg
        text aqi_category
        text loaded_at
    }
```

A `pipeline_runs` table records the start time, end time, status, row count and error message for every run.

## Design decisions

- **Raw data is kept unchanged.** If the transform logic changes, past runs can be re-processed with `--from-raw` without calling the API again.
- **Loads are idempotent.** The pipeline re-pulls the last 7 days on every run and upserts on `(city_id, date_id)`, so re-running never creates duplicates and late corrections from the source are picked up.
- **Only complete days are loaded.** Today's data is still partial, so it is skipped until tomorrow's run.
- **Patchy air-quality days are blanked, not guessed.** If fewer than 18 of 24 hourly readings exist, the day's PM values are set to null rather than averaged from partial data.
- **Bad data never reaches the warehouse.** Quality checks run before the load, and a failed run is logged in `pipeline_runs`.

## Run it locally

```bash
pip install -r requirements.txt
pytest -q                     # 8 tests
python -m pipeline.run        # pull today's data and load it
sqlite3 data/warehouse.db < sql/analysis.sql
python -m dashboard.app       # dashboard on http://localhost:8000
```

Re-process a saved raw folder without calling the APIs:

```bash
python -m pipeline.run --from-raw data/raw/2026-11-28 --run-date 2026-11-28
```

## Example analysis (`sql/analysis.sql`)

- Cities ranked by PM2.5 on the latest day (`RANK()`)
- 7-day rolling average PM2.5 per city (window `AVG ... ROWS BETWEEN 6 PRECEDING`)
- Day-over-day temperature change (`LAG()`)
- Days per AQI category per city
- Weekday vs weekend pollution
- Pipeline health from `pipeline_runs`

The latest data is also exported to [`data/exports/daily_weather.csv`](data/exports/daily_weather.csv) after every run.

## Data source

Weather and air-quality data from [Open-Meteo](https://open-meteo.com/) (free, no API key). AQI categories follow the PM2.5 bands of India's National Air Quality Index (CPCB).

## Ideas for next steps

- Move the warehouse to PostgreSQL or BigQuery
- Replace GitHub Actions with Apache Airflow for scheduling
- Add more cities, or pollutants such as NO2 and O3
