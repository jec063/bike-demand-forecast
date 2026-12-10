"""Replay the October forecasts with additional trip-feed delays."""

import numpy as np

from boosted import CALENDAR_FEATURES, build_features, evaluation_rows, fit_model, training_rows
from intervals import OCTOBER_END, OCTOBER_START, POINT_MODEL_SETTINGS
from pipeline import HOLDOUT_START

DELAY_HOURS = (0, 1, 2, 3, 6)


def add_predictions(con, row_ids, prediction, delay_hours, lag_available):
    if len(prediction) != len(row_ids) or not np.isfinite(prediction).all():
        raise ValueError("Expected a finite forecast for each October station-hour")
    con.execute("""
        INSERT INTO latency_scores
        SELECT unnest(?::BIGINT[]), ?::INTEGER, unnest(?::DOUBLE[]),
               unnest(?::BIGINT[]), unnest(?::BOOLEAN[])
    """, [
        row_ids.tolist(), delay_hours, prediction.tolist(),
        lag_available.sum(axis=1).tolist(), lag_available[:, :4].any(axis=1).tolist(),
    ])


def run_latency(con, build_dir, report_dir):
    from latency_report import write_latency_report

    build_features(con)
    _, x_train, y_train = training_rows(con, HOLDOUT_START)
    model = fit_model(x_train, y_train, POINT_MODEL_SETTINGS)
    calendar_count = len(CALENDAR_FEATURES)
    calendar_model = fit_model(
        x_train[:, :calendar_count], y_train, POINT_MODEL_SETTINGS, features=CALENDAR_FEATURES
    )

    con.execute("""
        CREATE TEMP TABLE latency_scores (
            row_id BIGINT, delay_hours INTEGER, forecast DOUBLE,
            lags_available BIGINT, recent_lag_available BOOLEAN
        )
    """)
    row_ids, x_original, actual = evaluation_rows(con, OCTOBER_START, OCTOBER_END)
    for delay in DELAY_HOURS:
        if delay:
            build_features(con, delay_hours=delay)
        keys, features, targets = evaluation_rows(con, OCTOBER_START, OCTOBER_END)
        if not (np.array_equal(keys, row_ids) and np.array_equal(targets, actual)):
            raise ValueError("October scoring rows changed under the delay scenario")
        available = np.isfinite(features[:, calendar_count:])
        add_predictions(con, keys, model.predict(features).clip(min=0), delay, available)
        print(f"Scored {len(keys):,} October rows with {delay}h additional delay", flush=True)

    # A separate fit uses the same training labels, with calendar and station features only.
    fallback = calendar_model.predict(x_original[:, :calendar_count]).clip(min=0)
    add_predictions(con, row_ids, fallback, None, np.zeros((len(row_ids), 0), dtype=bool))

    con.execute("""
        CREATE TEMP TABLE latency_predictions AS
        SELECT b.station_id, b.station_name, b.hour_local, b.actual, b.weekday, b.hour_of_day,
               s.* EXCLUDE (row_id)
        FROM latency_scores AS s
        JOIN model_features AS f USING (row_id)
        JOIN holdout_predictions AS b USING (station_id, hour_local)
    """)
    counts = con.execute("""
        SELECT delay_hours, count(*), count(DISTINCT (station_id, hour_local))
        FROM latency_predictions GROUP BY delay_hours
    """).fetchall()
    if not (len(counts) == len(DELAY_HOURS) + 1
            and all(total == unique == len(row_ids) for _, total, unique in counts)):
        raise ValueError("Each scenario must score the same October station-hours")
    write_latency_report(con, len(row_ids), len(y_train), report_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    con.table("latency_predictions").order("delay_hours NULLS LAST, hour_local, station_id").write_parquet(
        str(build_dir / "october_latency.parquet")
    )
