"""Train one boosted model across multiple trip-feed delays."""

import numpy as np

from boosted import CALENDAR_FEATURES, build_features, evaluation_rows, fit_model, training_rows
from intervals import OCTOBER_END, OCTOBER_START, POINT_MODEL_SETTINGS
from latency import DELAY_HOURS
from pipeline import HOLDOUT_START


def evaluate_delays(con, start, end):
    training = []
    holdout = []
    for delay in DELAY_HOURS:
        build_features(con, delay_hours=delay)
        train_ids, x_train, y_train = training_rows(con, HOLDOUT_START)
        test_ids, x_test, y_test = evaluation_rows(con, start, end)
        if delay == 0:
            original_train_ids, train_targets = train_ids, y_train
            original_test_ids, test_targets = test_ids, y_test
        elif not (
            np.array_equal(train_ids, original_train_ids)
            and np.array_equal(y_train, train_targets)
            and np.array_equal(test_ids, original_test_ids)
            and np.array_equal(y_test, test_targets)
        ):
            raise ValueError("Changing the lag delay must preserve both training and scoring rows")
        training.append(x_train)
        holdout.append((delay, x_test))

    if not len(train_targets) or not len(test_targets):
        raise ValueError("Expected eligible training and holdout scoring rows")

    calendar_count = len(CALENDAR_FEATURES)
    frozen = fit_model(training[0], train_targets, POINT_MODEL_SETTINGS)
    calendar = fit_model(
        training[0][:, :calendar_count], train_targets, POINT_MODEL_SETTINGS,
        features=CALENDAR_FEATURES,
    )
    augmented_features = np.concatenate(training)
    augmented_targets = np.tile(train_targets, len(training))
    print(f"Training on {len(augmented_targets):,} feature rows across {len(training)} delays",
          flush=True)
    robust = fit_model(augmented_features, augmented_targets, POINT_MODEL_SETTINGS)
    calendar_forecast = calendar.predict(holdout[0][1][:, :calendar_count]).clip(min=0)

    con.execute("""
        CREATE TEMP TABLE delay_training_scores (
            row_id BIGINT, delay_hours INTEGER, frozen DOUBLE, trained DOUBLE, calendar DOUBLE
        )
    """)
    for delay, features in holdout:
        forecasts = (
            frozen.predict(features).clip(min=0),
            robust.predict(features).clip(min=0),
            calendar_forecast,
        )
        if any(len(values) != len(original_test_ids) or not np.isfinite(values).all()
               for values in forecasts):
            raise ValueError("Expected a finite forecast for every October scoring row")
        con.execute("""
            INSERT INTO delay_training_scores
            SELECT unnest(?::BIGINT[]), ?::INTEGER,
                   unnest(?::DOUBLE[]), unnest(?::DOUBLE[]), unnest(?::DOUBLE[])
        """, [original_test_ids.tolist(), delay, *(forecast.tolist() for forecast in forecasts)])
        print(f"Compared three models on {len(features):,} holdout rows at +{delay}h",
              flush=True)

    con.execute("""
        CREATE TEMP TABLE delay_training_predictions AS
        SELECT b.station_id, b.station_name, b.hour_local, b.actual, b.weekday, b.hour_of_day,
               s.* EXCLUDE (row_id)
        FROM delay_training_scores AS s
        JOIN model_features AS f USING (row_id)
        JOIN holdout_predictions AS b USING (station_id, hour_local)
    """)
    count, unique = con.execute("""
        SELECT count(*), count(DISTINCT (delay_hours, station_id, hour_local))
        FROM delay_training_predictions
    """).fetchone()
    if not count == unique == len(original_test_ids) * len(holdout):
        raise ValueError("Each delay must score one forecast per covered holdout station-hour")

    return len(train_targets), len(augmented_targets), len(test_targets)


def run_delay_training(con, build_dir, report_dir):
    from delay_training_report import write_delay_training_report

    sizes = evaluate_delays(con, OCTOBER_START, OCTOBER_END)
    write_delay_training_report(con, *sizes, report_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    con.table("delay_training_predictions").order("delay_hours, hour_local, station_id").write_parquet(
        str(build_dir / "october_delay_training.parquet")
    )
