"""Tune a gradient-boosted model and compare it with the weekly lag."""

from datetime import date

import duckdb
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from pipeline import END_DATE, HOLDOUT_START, run_sql

CATEGORICAL = ("station_code", "hour_of_day", "day_of_week")
CALENDAR_FEATURES = CATEGORICAL + ("is_holiday", "prior_week_holiday")
LAG_FEATURES = ("lag_1h", "lag_2h", "lag_3h", "lag_4h", "lag_24h", "lag_48h", "lag_168h", "lag_336h")
FEATURES = CALENDAR_FEATURES + LAG_FEATURES
VALIDATION_BOUNDS = (date(2025, 6, 1), date(2025, 7, 1), date(2025, 8, 1), HOLDOUT_START)
# (Maximum leaves per tree, number of trees)
CANDIDATES = ((15, 160), (31, 160), (31, 250), (63, 200))


def build_features(con, delay_hours=0):
    run_sql(con, "features.sql", {"delay_hours": delay_hours})


def feature_rows(con, predicate, params):
    columns = con.execute(f"""
        SELECT row_id, actual, {", ".join(FEATURES)}
        FROM model_features WHERE {predicate}
        ORDER BY row_id
    """, params).fetchnumpy()
    values = np.column_stack([
        np.ma.asarray(columns[name], dtype=np.float64).filled(np.nan)
        for name in FEATURES
    ])
    return columns["row_id"], values, columns["actual"]


def training_rows(con, cutoff):
    return feature_rows(con, """
        hour_local < $cutoff::TIMESTAMP
        AND count_available_at <= timezone('America/New_York', $cutoff::TIMESTAMP)
    """, {"cutoff": cutoff})


def evaluation_rows(con, start, end, available_by=None):
    return feature_rows(con, """
        hour_local >= $start::TIMESTAMP AND hour_local < $end::TIMESTAMP
        AND ($available_by::TIMESTAMP IS NULL
             OR count_available_at <= timezone('America/New_York', $available_by::TIMESTAMP))
    """, {"start": start, "end": end, "available_by": available_by})


def fit_model(x, y, settings, features=FEATURES):
    leaves, trees = settings
    return HistGradientBoostingRegressor(
        loss="absolute_error",
        categorical_features=[name in CATEGORICAL for name in features],
        max_leaf_nodes=leaves,
        max_iter=trees,
        learning_rate=0.08,
        min_samples_leaf=25,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=42,
    ).fit(x, y)


def tune(con):
    folds = []
    for start, end in zip(VALIDATION_BOUNDS[:-1], VALIDATION_BOUNDS[1:]):
        _, x_train, y_train = training_rows(con, start)
        _, x_validation, y_validation = evaluation_rows(
            con, start, end, available_by=HOLDOUT_START
        )
        folds.append((x_train, y_train, x_validation, y_validation))

    sizes = [len(y_validation) for _, _, _, y_validation in folds]
    trials = []
    for settings in CANDIDATES:
        scores = []
        for x_train, y_train, x_validation, y_validation in folds:
            model = fit_model(x_train, y_train, settings)
            scores.append(np.abs(y_validation - model.predict(x_validation).clip(min=0)).mean())
        trial = (settings, scores, np.average(scores, weights=sizes))
        trials.append(trial)
        print(f"Validation MAE {trial[2]:.3f} for {settings[0]} leaves, {settings[1]} trees",
              flush=True)
    return min(trials, key=lambda trial: trial[2])[0], trials, sizes


def compare_with_baseline(con, row_ids, predictions):
    if len(row_ids) != len(predictions) or not np.isfinite(predictions).all():
        raise ValueError("Expected one finite model forecast per holdout row")
    con.execute("""
        CREATE TEMP TABLE boosted_scores AS
        SELECT unnest(?::BIGINT[]) AS row_id, unnest(?::DOUBLE[]) AS boosted_prediction
    """, [row_ids.tolist(), predictions.tolist()])
    con.execute("""
        CREATE TEMP TABLE boosted_predictions AS
        SELECT b.station_id, b.station_name, b.hour_local, b.hour_instant, b.actual,
               b.prediction AS baseline_prediction, s.boosted_prediction,
               b.absolute_error AS baseline_absolute_error,
               abs(b.actual - s.boosted_prediction) AS boosted_absolute_error,
               CASE
                   WHEN NOT b.weekday THEN 'Weekend'
                   WHEN b.hour_of_day BETWEEN 7 AND 9 THEN 'Weekday AM commute'
                   WHEN b.hour_of_day BETWEEN 16 AND 18 THEN 'Weekday PM commute'
                   ELSE 'Weekday outside commute'
               END AS segment,
               b.weekday, b.hour_of_day,
               b.actual IS NOT DISTINCT FROM f.actual
                   AND b.prediction IS NOT DISTINCT FROM f.lag_168h AS baseline_matches
        FROM boosted_scores AS s
        JOIN model_features AS f USING (row_id)
        JOIN baseline_holdout AS b USING (station_id, hour_local)
    """)
    expected = con.execute("SELECT count(*) FROM baseline_holdout").fetchone()[0]
    count, distinct_keys, matches = con.execute("""
        SELECT count(*), count(DISTINCT (station_id, hour_local)),
               count(*) FILTER (WHERE baseline_matches)
        FROM boosted_predictions
    """).fetchone()
    if not (count == distinct_keys == matches == expected == len(row_ids)):
        raise ValueError("Model targets and weekly lags must match the baseline holdout by key")
    con.execute("ALTER TABLE boosted_predictions DROP COLUMN baseline_matches")


def run_boosted(build_dir, report_dir):
    from boosted_report import write_boosted_report

    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        con.read_parquet(str(build_dir / "hourly_departures.parquet")).create_view(
            "hourly_departures"
        )
        con.read_parquet(str(build_dir / "holdout_predictions.parquet")).create_view(
            "baseline_holdout"
        )
        build_features(con)
        settings, trials, sizes = tune(con)
        _, x_train, y_train = training_rows(con, HOLDOUT_START)
        model = fit_model(x_train, y_train, settings)
        row_ids, x_holdout, _ = evaluation_rows(con, HOLDOUT_START, END_DATE)
        compare_with_baseline(con, row_ids, model.predict(x_holdout).clip(min=0))
        write_boosted_report(con, settings, trials, sizes, len(y_train), report_dir)
        con.table("boosted_predictions").order("hour_local, station_id").write_parquet(
            str(build_dir / "boosted_predictions.parquet")
        )
