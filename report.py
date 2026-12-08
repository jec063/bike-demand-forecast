"""Render the September holdout results from the DuckDB prediction table."""

from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_errors(rows, path):
    fig, ax = plt.subplots(figsize=(10, 4.5), layout="constrained")
    for start, end in [(6.5, 9.5), (15.5, 18.5)]:
        ax.axvspan(start, end, color="#dceee6", zorder=0)
    for weekday, label, color in [
        (True, "Weekdays", "#065d4e"),
        (False, "Weekends", "#94461b"),
    ]:
        points = [(hour, mae) for day_type, hour, mae in rows if day_type == weekday]
        if points:
            hours, errors = zip(*points)
            ax.plot(hours, errors, label=label, color=color, marker="o", markersize=4)
    ax.set(
        title="Weekly-lag forecast error by local hour",
        xlabel="Hour beginning (America/New_York)",
        ylabel="Mean absolute error (trips per station-hour)",
        xticks=range(0, 24, 2),
        xlim=(-0.3, 23.3),
        ylim=(0, None),
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_report(con, audit, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    con.execute("""
        CREATE TEMP VIEW scored AS
        SELECT *,
               CASE
                   WHEN NOT weekday THEN 'Weekend'
                   WHEN hour_of_day BETWEEN 7 AND 9 THEN 'Weekday AM commute'
                   WHEN hour_of_day BETWEEN 16 AND 18 THEN 'Weekday PM commute'
                   ELSE 'Weekday outside commute'
               END AS segment
        FROM holdout_predictions
        WHERE prediction IS NOT NULL
    """)
    eligible, scored, mae, mean_actual = con.execute("""
        SELECT count(*), count(prediction), avg(absolute_error), avg(actual)
        FROM holdout_predictions
    """).fetchone()
    if not scored:
        raise ValueError("No September forecasts have both a verified target and a verified lag")

    stations = con.execute("""
        SELECT s.station_id, s.station_name, s.selection_departures, count(p.prediction),
               avg(p.absolute_error)
        FROM selected_stations AS s
        LEFT JOIN scored AS p USING (station_id)
        GROUP BY ALL
        ORDER BY s.selection_departures DESC, s.station_id
    """).fetchall()
    segments = con.execute("""
        SELECT segment, count(*), avg(actual), avg(absolute_error), avg(prediction - actual)
        FROM scored GROUP BY segment ORDER BY segment
    """).fetchall()
    profile = con.execute("""
        SELECT weekday, hour_of_day::INT, avg(absolute_error)
        FROM scored GROUP BY weekday, hour_of_day ORDER BY weekday, hour_of_day
    """).fetchall()
    worst_date, worst_mae, worst_actual, worst_prediction = con.execute("""
        SELECT hour_local::DATE AS local_date, avg(absolute_error), avg(actual), avg(prediction)
        FROM scored
        WHERE segment IN ('Weekday AM commute', 'Weekday PM commute')
        GROUP BY local_date
        ORDER BY avg(absolute_error) DESC, local_date
        LIMIT 1
    """).fetchone()
    peak_hour, peak_mae = max(
        ((hour, error) for weekday, hour, error in profile if weekday),
        key=lambda row: row[1],
    )
    gaps = con.execute("""
        SELECT hour_local, empty_bins_local FROM coverage
        WHERE populated_bins < 12 ORDER BY hour_local
    """).fetchall()
    plot_errors(profile, report_dir / "baseline_mae.png")

    report = [
        "# Citi Bike weekly-lag baseline",
        "",
        "The forecast is the observed departure count at the same station and local hour "
        "one week earlier. The target is the count of published trips starting during "
        "the hour, assigned by start station ID.",
        "",
        "**Station selection** used April 1–August 31, 2025. **Holdout** covered "
        "September 1–30, 2025. All dates and hours are in America/New_York.",
        "",
        f"**September MAE was {mae:.2f} trips per station-hour** across {scored:,} "
        f"scored forecasts out of {eligible:,} covered station-hours. Mean actual departures "
        f"were {mean_actual:.2f} per covered station-hour.",
        "",
        "## Error by station",
        "",
        "| Start station ID | Station | Apr–Aug departures | September forecasts | MAE |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for station_id, name, count, forecasts, station_mae in stations:
        report.append(f"| {station_id} | {name} | {count:,} | {forecasts:,} | {station_mae:.2f} |")

    report += [
        "",
        "## Weekday commute",
        "",
        "AM covers hours starting 07:00–09:00. PM covers hours starting 16:00–18:00. "
        "Weekday means Monday through Friday, including holidays. Bias is prediction "
        "minus actual. All means are per station-hour.",
        "",
        "| Period | Forecasts | Mean actual | MAE | Mean bias |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, count, actual, error, bias in segments:
        report.append(f"| {label} | {count:,} | {actual:.2f} | {error:.2f} | {bias:+.2f} |")
    report += [
        "",
        "![Line chart of September forecast MAE by local hour for weekdays and "
        "weekends, with weekday commute hours shaded.](baseline_mae.png)",
        "",
        f"Weekday error peaked in the {peak_hour:02d}:00 hour at {peak_mae:.2f} trips "
        f"per station-hour. On {worst_date:%B} {worst_date.day}, the highest-error weekday commute date, "
        f"the baseline averaged {worst_prediction:.1f} predicted trips against "
        f"{worst_actual:.1f} actual, with an MAE of {worst_mae:.2f}.",
    ]
    if worst_date == date(2025, 9, 8):
        report[-1] += (
            " These forecasts used September 1, Labor Day, as their reference. "
            "The lower counts from that Monday carried forward into the following week."
        )
    report += [
        "",
        "## Source coverage",
        "",
        "Every archive member passed the header and CRC checks. All retained ride IDs "
        "were unique across the archives. Archives group rows by trip end month. The "
        "October archive supplies September starts that ended in October. The table "
        "shows the archive audit alongside the coverage of each local start month.",
        "",
        "An hour passes the coverage check when all twelve five-minute bins contain "
        "at least one NYC systemwide departure with a known start station ID.",
        "",
        "| Archive | CSV parts | Retained starts | Starts in prior month | Verified hours | "
        "Empty 5-min bins | Fewest systemwide departures in an hour |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for month in audit:
        archive_line = (
            f"| {month['month'][:7]} | {len(month['files'])} | {month['retained_starts']:,} | "
            f"{month['retained_starts_from_prior_month']:,} |"
        )
        if "covered_hours" in month:
            archive_line += (
                f" {month['covered_hours']:,} / {month['expected_hours']:,} | "
                f"{month['empty_five_minute_bins']:,} | {month['min_system_hour_departures']:,} |"
            )
        else:
            archive_line += " — | — | — |"
        report.append(archive_line)
    retained = sum(month["retained_starts"] for month in audit)
    missing_station = sum(month["missing_start_station"] for month in audit)
    longest_trip = max(month["longest_retained_trip_hours"] for month in audit
                       if month["longest_retained_trip_hours"] is not None)
    if len(gaps) == 1:
        hour, bins = gaps[0]
        times = ", ".join(f"{start:%H:%M}" for start in bins)
        report += [
            "",
            f"The coverage check excluded the {hour:%Y-%m-%d %H:%M} hour. "
            f"Empty five-minute intervals start at {times} local time.",
        ]
    report += [
        "",
        f"Of {retained:,} retained starts, {missing_station:,} lacked a start station ID "
        "and were excluded from station counts and the coverage check. This check "
        "detects blank time intervals in the exports. Individual station uptime and "
        "partial data loss within populated bins remain unverified.",
        "",
        f"The longest retained ride lasted {longest_trip:.1f} hours. The baseline uses "
        "a past count only after its hour has ended and all recorded rides departing "
        "in that station-hour have ended. This cutoff uses the timestamps in the export. "
        "Availability from an operational feed remains unverified.",
        "",
        "## Next experiment",
        "",
        "Compare a gradient-boosted model with this baseline using lagged counts, "
        "calendar features, and rolling validation in April–August. Use only features "
        "available at each hour's start, then score the frozen model on September.",
        "",
    ]
    (report_dir / "baseline.md").write_text("\n".join(report), encoding="utf-8")
