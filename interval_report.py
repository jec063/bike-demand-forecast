"""Render October coverage, interval width, and error by period."""

from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from intervals import COVERAGE, OCTOBER_START, OCTOBER_END


def plot_intervals(daily, path):
    fig, (top, bottom) = plt.subplots(2, 1, sharex=True, figsize=(10, 6), layout="constrained")
    for method, color in (("Pooled", "#94461b"), ("Demand-scaled", "#065d56")):
        rows = [(day.day, coverage, width) for label, day, coverage, width in daily
                if label == method]
        if rows:
            days, coverage, widths = zip(*rows)
            top.plot(days, coverage, marker="o", ms=3, color=color, label=method)
            bottom.plot(days, widths, marker="o", ms=3, color=color)
    top.axhline(COVERAGE * 100, color="#667078", linestyle="--", label="90% target")
    top.set(ylabel="Coverage (%)", title="October 2025 prediction intervals")
    # Keep low-coverage days visible even if they fall below the usual plotting range.
    top.set_ylim(min(60, min(row[2] for row in daily) - 3), 102)
    top.legend(loc="lower left", ncols=3, frameon=False)
    bottom.set(xlabel="October day (New York time)", ylabel="Mean interval width (trips)",
               xticks=range(1, 32, 3), ylim=(0, None))
    for ax in (top, bottom):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.25)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_interval_report(con, audit, train_size, calibration_size, pooled, scaled, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    con.execute("""
        CREATE TEMP TABLE measured_intervals AS
        SELECT method, station_id, station_name, hour_local::DATE AS local_day,
               CASE
                   WHEN date_part('isodow', hour_local) > 5 THEN 'Weekend'
                   WHEN date_part('hour', hour_local) BETWEEN 7 AND 9 THEN 'Weekday AM commute'
                   WHEN date_part('hour', hour_local) BETWEEN 16 AND 18 THEN 'Weekday PM commute'
                   ELSE 'Weekday outside commute'
               END AS period,
               actual BETWEEN lower_bound AND upper_bound AS covered,
               actual < lower_bound AS below,
               actual > upper_bound AS above,
               upper_bound - lower_bound AS width,
               upper_bound - lower_bound
                   + 2 * greatest(lower_bound - actual, actual - upper_bound, 0)
                     / (1 - ?) AS interval_score
        FROM october_intervals
        CROSS JOIN LATERAL (VALUES
            ('Pooled', pooled_lower, pooled_upper),
            ('Demand-scaled', scaled_lower, scaled_upper)
        ) AS bounds(method, lower_bound, upper_bound)
    """, [COVERAGE])
    count, point_mae, paired, weekly_mae, matched_point_mae = con.execute("""
        SELECT count(*), avg(abs(actual - point_prediction)), count(weekly_lag),
               avg(abs(actual - weekly_lag)),
               avg(abs(actual - point_prediction)) FILTER (WHERE weekly_lag IS NOT NULL)
        FROM october_intervals
    """).fetchone()
    summary = con.execute("""
        SELECT method, avg(covered::INT), avg(width),
               avg(below::INT), avg(above::INT), avg(interval_score)
        FROM measured_intervals GROUP BY method ORDER BY method DESC
    """).fetchall()
    by_period = con.execute("""
        SELECT period, count(*) FILTER (WHERE method = 'Pooled'),
               avg(covered::INT) FILTER (WHERE method = 'Pooled'),
               avg(width) FILTER (WHERE method = 'Pooled'),
               avg(covered::INT) FILTER (WHERE method = 'Demand-scaled'),
               avg(width) FILTER (WHERE method = 'Demand-scaled')
        FROM measured_intervals GROUP BY period ORDER BY period
    """).fetchall()
    daily = con.execute("""
        SELECT method, local_day, avg(covered::INT) * 100, avg(width)
        FROM measured_intervals GROUP BY method, local_day ORDER BY method, local_day
    """).fetchall()
    stations = con.execute("""
        SELECT station_id, station_name,
               avg(covered::INT) FILTER (WHERE method = 'Pooled') AS pooled_coverage,
               avg(covered::INT) FILTER (WHERE method = 'Demand-scaled') AS scaled_coverage
        FROM measured_intervals GROUP BY station_id, station_name
        ORDER BY scaled_coverage, station_id
    """).fetchall()
    excluded_hours = con.execute("""
        SELECT hour_local FROM coverage
        WHERE hour_local >= ?::TIMESTAMP AND hour_local < ?::TIMESTAMP AND populated_bins < 12
        ORDER BY hour_local
    """, [OCTOBER_START, OCTOBER_END]).fetchall()
    november_starts = next(month["retained_starts"] for month in audit
                           if date.fromisoformat(month["month"]) == OCTOBER_END)
    plot_intervals(daily, report_dir / "october_intervals.png")

    report = [
        "# October forecast ranges for hourly Citi Bike departures",
        "",
        f"Two interval methods target **90% coverage** on the same {count:,} October "
        "2025 station-hours. Coverage is the share of observed departure counts inside "
        "the forecast bounds, inclusive.",
        "",
        "| Interval | Coverage | Mean width | Below range | Above range | Mean interval score |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for method, coverage, width, below, above, score in summary:
        report.append(f"| {method} | {coverage:.1%} | {width:.2f} | {below:.1%} | "
                      f"{above:.1%} | {score:.2f} |")
    report += [
        "",
        "Widths and interval scores are in trips. The interval score adds a penalty for "
        "how far a missed count lies outside the range. Lower scores reflect narrower "
        "ranges, smaller misses, or both.",
        "",
        f"The frozen point model had an October MAE of {point_mae:.2f} trips per station-hour. "
        f"On the {paired:,} rows that also had a weekly lag, the MAEs were "
        f"{matched_point_mae:.2f} for boosting and {weekly_mae:.2f} for the weekly lag.",
        "",
        "## Coverage by time of day",
        "",
        "Weekday commute windows are 07:00–10:00 and 16:00–19:00 New York time.",
        "",
        "| Period | Station-hours | Pooled coverage | Pooled mean width | Scaled coverage | Scaled mean width |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for period, n, coverage, width, scaled_coverage, scaled_width in by_period:
        report.append(f"| {period} | {n:,} | {coverage:.1%} | {width:.2f} | "
                      f"{scaled_coverage:.1%} | {scaled_width:.2f} |")

    worst_period = min(by_period, key=lambda row: row[4])
    worst_station = stations[0]
    worst_day = min((row for row in daily if row[0] == "Demand-scaled"), key=lambda row: row[2])
    report += [
        "",
        "![Daily October coverage and mean width for the two interval methods.](october_intervals.png)",
        "",
        f"The scaled range covered {worst_period[4]:.1%} in its lowest-coverage time group "
        f"({worst_period[0]}). At {worst_station[1]}, its lowest-coverage station, "
        f"coverage was {worst_station[3]:.1%}. Its lowest day was October "
        f"{worst_day[1].day}, covering {worst_day[2]:.1f}% of station-hours.",
        "",
        "## Coverage by station",
        "",
        "| Start station ID | Station | Pooled coverage | Scaled coverage |",
        "| --- | --- | ---: | ---: |",
    ]
    for station_id, name, coverage, scaled_coverage in stations:
        report.append(f"| {station_id} | {name} | {coverage:.1%} | {scaled_coverage:.1%} |")
    report += [
        "",
        "## Training, calibration, and test dates",
        "",
        f"The point model reused the winning gradient-boosting settings and fitted "
        f"{train_size:,} April–August labels available by September 1. The two intervals "
        f"used {calibration_size:,} September residuals whose station-hour counts were "
        "available by October 1. Model parameters and interval calibration stayed fixed "
        "for October. Available departure lags could update each hour.",
        "",
        "The pooled method takes the split conformal order statistic of absolute errors. "
        "The scaled method divides errors by the square root of the point forecast, "
        "with a minimum scale of one. It takes the same finite-sample order statistic "
        "of the scaled errors and multiplies the radius back by the forecast's scale. "
        f"The fitted pooled radius was {pooled:.4f} trips and the scaled multiplier was "
        f"{scaled:.4f}. Lower bounds are clipped at zero.",
        "",
        "October kept the same ten stations and the source coverage rule. "
        f"The rule excluded {len(excluded_hours):,} of 744 October system hours. "
        f"The November archive contributed {november_starts:,} NYC October starts "
        "from trips ending in November.",
    ]
    if excluded_hours:
        hours = ", ".join(f"{hour:%Y-%m-%d %H:%M}" for hour, in excluded_hours)
        report[-1] += f" Excluded hour starts in New York time were {hours}."
    report += [
        "",
        "Time dependence and changing demand can shift coverage over time and across "
        "stations. The October values are empirical for one month. Live availability "
        "of the archived counts remains unverified.",
        "",
    ]
    (report_dir / "october_intervals.md").write_text("\n".join(report), encoding="utf-8")
