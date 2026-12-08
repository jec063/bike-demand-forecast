"""Calibrate prediction intervals in September and evaluate them in October."""

from datetime import date
from math import ceil

import numpy as np

from boosted import evaluation_rows, fit_model, training_rows
from pipeline import END_DATE, HOLDOUT_START, run_sql

OCTOBER_START = END_DATE
OCTOBER_END = date(2025, 11, 1)
COVERAGE = 0.90
# The winner of the April–August rolling validation in the boosted milestone.
POINT_MODEL_SETTINGS = (63, 200)


def conformal_quantile(scores, coverage):
    """Return the finite-sample split conformal order statistic."""
    if not 0 < coverage < 1 or scores.ndim != 1 or not np.isfinite(scores).all():
        raise ValueError("Expected finite residual scores and a coverage target between zero and one")
    rank = ceil((len(scores) + 1) * coverage)
    if rank > len(scores):
        raise ValueError("Too few calibration rows for the requested coverage")
    return float(np.partition(scores, rank - 1)[rank - 1])


def demand_scale(point):
    return np.sqrt(np.maximum(point, 1))


def bounds(point, radius):
    return np.maximum(point - radius, 0), point + radius


def save_october_forecasts(con, row_ids, point, pooled, scaled):
    pooled_lower, pooled_upper = bounds(point, pooled)
    scaled_lower, scaled_upper = bounds(point, scaled * demand_scale(point))
    con.execute("""
        CREATE TEMP TABLE october_scores AS
        SELECT unnest(?::BIGINT[]) AS row_id, unnest(?::DOUBLE[]) AS point_prediction,
               unnest(?::DOUBLE[]) AS pooled_lower, unnest(?::DOUBLE[]) AS pooled_upper,
               unnest(?::DOUBLE[]) AS scaled_lower, unnest(?::DOUBLE[]) AS scaled_upper
    """, [column.tolist() for column in
          (row_ids, point, pooled_lower, pooled_upper, scaled_lower, scaled_upper)])
    con.execute("""
        CREATE TEMP TABLE october_intervals AS
        SELECT b.station_id, b.station_name, b.hour_local, b.hour_instant, b.actual,
               b.prediction AS weekly_lag, s.* EXCLUDE (row_id)
        FROM october_scores AS s
        JOIN model_features AS f USING (row_id)
        JOIN holdout_predictions AS b USING (station_id, hour_local)
    """)
    expected = con.execute("""
        SELECT count(*) FROM holdout_predictions WHERE hour_local >= ?::TIMESTAMP
    """, [OCTOBER_START]).fetchone()[0]
    count, distinct_keys = con.execute("""
        SELECT count(*), count(DISTINCT (station_id, hour_local)) FROM october_intervals
    """).fetchone()
    if not (0 < expected == count == distinct_keys == len(row_ids)):
        raise ValueError("Expected an interval for each covered October station-hour")


def run_intervals(con, audit, build_dir, report_dir):
    from interval_report import write_interval_report

    run_sql(con, "features.sql")
    _, x_train, y_train = training_rows(con, HOLDOUT_START)
    model = fit_model(x_train, y_train, POINT_MODEL_SETTINGS)

    _, x_cal, y_cal = evaluation_rows(con, HOLDOUT_START, OCTOBER_START,
                                     available_by=OCTOBER_START)
    calibration_point = model.predict(x_cal).clip(min=0)
    error = np.abs(y_cal - calibration_point)
    pooled = conformal_quantile(error, COVERAGE)
    scaled = conformal_quantile(error / demand_scale(calibration_point), COVERAGE)
    print(f"Calibrated on {len(y_cal):,} September rows: radii {pooled:.3f} and {scaled:.3f}",
          flush=True)

    row_ids, x_october, _ = evaluation_rows(con, OCTOBER_START, OCTOBER_END)
    point = model.predict(x_october).clip(min=0)
    if not np.isfinite(point).all():
        raise ValueError("Expected a finite point forecast for each October interval")
    save_october_forecasts(con, row_ids, point, pooled, scaled)
    write_interval_report(con, audit, len(y_train), len(y_cal), pooled, scaled, report_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    con.table("october_intervals").order("hour_local, station_id").write_parquet(
        str(build_dir / "october_intervals.parquet")
    )
