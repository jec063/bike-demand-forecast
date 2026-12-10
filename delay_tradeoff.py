"""Compare two fixed forecast models under hypothetical feed-delay frequencies."""

import argparse
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np

DELAYS = (0, 1, 2, 3, 6)
MONTHS = {
    "October": (date(2025, 10, 1), "october_delay_training.parquet"),
    "December": (date(2025, 12, 1), "december_holdout.parquet"),
}


def daily_errors(path, start):
    """Keep station-hours paired across delays before aggregating error differences."""
    with duckdb.connect() as con:
        con.from_parquet(str(path)).create_view("scores")
        invalid = con.execute("""
            SELECT count(*) FROM (
                SELECT station_id, hour_local FROM scores GROUP BY ALL
                HAVING list_sort(list(delay_hours)) IS DISTINCT FROM [0, 1, 2, 3, 6]
                    OR count(DISTINCT actual) <> 1
                    OR count(actual) <> count(*)
                    OR NOT bool_and(coalesce(isfinite(frozen) AND isfinite(trained), false))
                    OR station_id IS NULL OR hour_local IS NULL
            )
        """).fetchone()[0]
        if invalid:
            raise ValueError("Expected paired, finite forecasts and matching labels across delays")
        rows = con.execute("""
            SELECT hour_local::DATE, delay_hours, count(*),
                   sum(abs(trained - actual) - abs(frozen - actual))
            FROM scores GROUP BY ALL ORDER BY 1, 2
        """).fetchall()
    expected = [(start + timedelta(days=i), d) for i in range(31) for d in DELAYS]
    if [(day, delay) for day, delay, _, _ in rows] != expected:
        raise ValueError("Expected all 31 evaluation dates and five delay scenarios")
    counts = np.array([row[2] for row in rows]).reshape(31, len(DELAYS))
    totals = np.array([row[3] for row in rows]).reshape(counts.shape)
    return totals, counts[:, 0]


def break_even(on_time, late):
    if on_time == late:
        return "All shares tie" if late == 0 else "No crossing"
    share = on_time / (on_time - late)
    return f"{share:.1%}" if 0 <= share <= 1 else "No crossing"


def block_estimates(totals, counts):
    """Sample seven consecutive dates at a time, jointly across all scenarios."""
    days = len(counts)
    rng = np.random.default_rng(2025)
    starts = rng.integers(days, size=(5000, (days + 6) // 7))
    indices = ((starts[:, :, None] + np.arange(7)) % days).reshape(5000, -1)[:, :days]
    return totals[indices].sum(axis=1) / counts[indices].sum(axis=1)[:, None]


def write_report(build_dir, output):
    lines = [
        "# When does delay training pay off?", "",
        "Suppose an operator must choose one model before knowing how fresh the trip "
        "counts will be. How often would counts have to arrive late for the delay-trained "
        "booster to have lower mean absolute error (MAE)?", "",
        "Each row mixes on-time counts with one specified delay. The break-even share is "
        "the fraction of late station-hours at which the two models tie. Above each "
        "reported crossing, the delay-trained model wins. The last two columns show a "
        "worked example with 25% late counts. Negative differences favor delay training.", "",
        "| Replay | Delay when late | Break-even late share | MAE difference at 25% late "
        "(trips/station-hour) | 95% block bootstrap range |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    sizes = []
    for month, (start, filename) in MONTHS.items():
        totals, counts = daily_errors(build_dir / filename, start)
        sizes.append(f"{month} ({counts.sum():,} station-hours)")
        delta = totals.sum(axis=0) / counts.sum()
        samples = block_estimates(totals, counts)
        for j, delay in enumerate(DELAYS[1:], 1):
            example = 0.75 * delta[0] + 0.25 * delta[j]
            low, high = np.quantile(0.75 * samples[:, 0] + 0.25 * samples[:, j], [.025, .975])
            lines.append(f"| {month} | {delay}h | {break_even(delta[0], delta[j])} | "
                         f"{example:+.3f} | [{low:+.3f}, {high:+.3f}] |")
    lines.extend([
        "", "## Reading the decision", "",
        "A single late-feed rate is insufficient to choose a model. Longer delays can "
        "justify delay training at a lower frequency. Use the row matching the anticipated "
        "delay length and compare the threshold with the measured late-feed share. "
        "For a mix of delay lengths, weight each delay-specific MAE difference by its "
        "share and add the results.", "",
        "## Method and scope", "",
        "The calculation pairs both models on every covered station-hour in "
        + " and ".join(sizes) + ". For late share p, the expected error difference is "
        "(1 − p) × on-time difference + p × delayed difference. This assumes delays "
        "are equally likely at every evaluated station-hour. Concentration during peak "
        "hours or outages linked to demand would change the calculation.", "",
        "The percentile ranges resample 5,000 sets of seven-day circular blocks within "
        "each month (seed 2025), truncating each draw to 31 days. All stations and delay "
        "scenarios for each sampled date stay together. Each replicate weights by covered "
        "station-hours. A range spanning zero leaves the model choice uncertain at 25% "
        "late. Each month contains only about four weeks, so treat these as sensitivity "
        "estimates. Actual feed latency frequencies and live performance remain unmeasured.", "",
    ])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=Path("build"))
    parser.add_argument("--output", type=Path, default=Path("reports/delay_tradeoff.md"))
    args = parser.parse_args()
    write_report(args.build_dir, args.output)
