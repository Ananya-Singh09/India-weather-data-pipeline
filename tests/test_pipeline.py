import sqlite3

import pandas as pd
import pytest

from pipeline import load, quality, run, transform
from tests.conftest import RUN_DATE


def test_pm25_category_bands():
    assert transform.pm25_category(25) == "Good"
    assert transform.pm25_category(60) == "Satisfactory"
    assert transform.pm25_category(100) == "Poor"
    assert transform.pm25_category(300) == "Severe"
    assert transform.pm25_category(float("nan")) is None


def test_transform_keeps_only_complete_days(raw_dir):
    df = transform.transform_run(raw_dir, RUN_DATE)
    assert len(df) == 6  # 2 cities x 3 complete days; today is dropped
    assert (df["date"] < RUN_DATE).all()


def test_transform_aggregates_hourly_air_quality(raw_dir):
    df = transform.transform_run(raw_dir, RUN_DATE)
    blr = df[df["city_id"] == 2].iloc[0]
    assert blr["pm25_avg"] == pytest.approx(20 + 11.5)  # mean of 20..43
    assert blr["pm25_max"] == 43
    assert blr["aqi_category"] == "Satisfactory"


def test_patchy_air_quality_day_is_blanked(raw_dir):
    df = transform.transform_run(raw_dir, RUN_DATE)
    delhi = df[df["city_id"] == 1].reset_index(drop=True)
    assert pd.isna(delhi.loc[1, "pm25_avg"])  # only 14 of 24 hours reported
    assert pd.isna(delhi.loc[1, "aqi_category"])
    assert not pd.isna(delhi.loc[1, "temp_max_c"])  # weather is still kept


def test_quality_checks_pass_on_clean_data(raw_dir):
    df = transform.transform_run(raw_dir, RUN_DATE)
    assert quality.run_checks(df) == []


def test_quality_checks_catch_bad_rows(raw_dir):
    df = transform.transform_run(raw_dir, RUN_DATE)
    df.loc[0, "temp_min_c"] = df.loc[0, "temp_max_c"] + 5
    df = pd.concat([df, df.iloc[[1]]])
    failures = quality.run_checks(df)
    assert any("temp_min > temp_max" in f for f in failures)
    assert any("duplicate" in f for f in failures)
    with pytest.raises(quality.DataQualityError):
        quality.assert_quality(df)


def test_load_is_idempotent(raw_dir, tmp_path):
    db = tmp_path / "test.db"
    run.run(RUN_DATE, raw_dir=raw_dir, db_path=db)
    run.run(RUN_DATE, raw_dir=raw_dir, db_path=db)  # same data again

    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM fact_daily_weather").fetchone()[0] == 6
    assert conn.execute("SELECT COUNT(*) FROM dim_date").fetchone()[0] == 3
    statuses = [r[0] for r in conn.execute("SELECT status FROM pipeline_runs")]
    assert statuses == ["success", "success"]
    conn.close()


def test_failed_run_is_logged(tmp_path):
    db = tmp_path / "test.db"
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(FileNotFoundError):
        run.run(RUN_DATE, raw_dir=empty, db_path=db)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT status FROM pipeline_runs").fetchone()[0] == "failed"
    conn.close()
