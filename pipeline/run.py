"""Pipeline entry point.

    python -m pipeline.run                      # extract from the APIs, then transform + load
    python -m pipeline.run --from-raw data/raw/2026-11-28   # re-process saved raw files only
"""
import argparse
import logging
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, extract, load, quality, transform

log = logging.getLogger("pipeline")


def run(run_date: date, raw_dir: Path | None = None, db_path: Path = config.DB_PATH) -> int:
    conn = load.connect(db_path)
    run_id = load.start_run(conn)
    try:
        if raw_dir is None:
            raw_dir = extract.extract_all(config.RAW_DIR / run_date.isoformat())
        else:
            log.info("Skipping extract; re-processing %s", raw_dir)

        df = transform.transform_run(raw_dir, run_date)
        log.info("Transformed %d rows", len(df))

        quality.assert_quality(df)
        log.info("All data quality checks passed")

        rows = load.load(conn, df)
        load.finish_run(conn, run_id, "success", rows=rows)
        log.info("Loaded %d rows into %s", rows, db_path)

        load.export_csv(conn, db_path.parent / "exports" / "daily_weather.csv")
        return rows
    except Exception as exc:
        load.finish_run(conn, run_id, "failed", message=str(exc)[:500])
        log.error("Run failed: %s", exc)
        raise
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="India weather & air quality ETL")
    parser.add_argument("--from-raw", type=Path, help="re-process an existing raw folder")
    parser.add_argument("--run-date", type=date.fromisoformat,
                        default=datetime.now(ZoneInfo(config.TIMEZONE)).date(),
                        help="treat this as today (YYYY-MM-DD); defaults to today in IST")
    parser.add_argument("--db", type=Path, default=config.DB_PATH)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run(args.run_date, raw_dir=args.from_raw, db_path=args.db)


if __name__ == "__main__":
    main()
