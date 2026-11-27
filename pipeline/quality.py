"""Data quality checks. The pipeline stops before loading if any check fails."""
import pandas as pd


class DataQualityError(Exception):
    pass


def run_checks(df: pd.DataFrame) -> list[str]:
    """Return a list of failed check descriptions (empty list = all passed)."""
    failures = []

    if df.empty:
        return ["no rows produced"]

    if df[["city_id", "date_id"]].isna().any().any():
        failures.append("null values in key columns")

    dupes = df.duplicated(subset=["city_id", "date_id"]).sum()
    if dupes:
        failures.append(f"{dupes} duplicate (city_id, date_id) rows")

    both = df.dropna(subset=["temp_min_c", "temp_max_c"])
    bad_order = (both["temp_min_c"] > both["temp_max_c"]).sum()
    if bad_order:
        failures.append(f"{bad_order} rows where temp_min > temp_max")

    out_of_range = ((df["temp_max_c"] < -30) | (df["temp_max_c"] > 55)).sum()
    if out_of_range:
        failures.append(f"{out_of_range} rows with temperature outside -30..55 C")

    negative = ((df["precipitation_mm"] < 0) | (df["pm25_avg"] < 0) | (df["pm10_avg"] < 0)).sum()
    if negative:
        failures.append(f"{negative} rows with negative precipitation or PM values")

    null_share = df["temp_max_c"].isna().mean()
    if null_share > 0.2:
        failures.append(f"{null_share:.0%} of rows are missing temperature")

    return failures


def assert_quality(df: pd.DataFrame) -> None:
    failures = run_checks(df)
    if failures:
        raise DataQualityError("; ".join(failures))
