"""Write the held-out comparison and its hourly error plot."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_comparison(profile, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), sharey=True, layout="constrained")
    fig.suptitle("September 2025 forecast error by local hour")
    for ax, weekday, title in zip(axes, (True, False), ("Weekdays", "Weekends")):
        if weekday:
            for start, end in ((6.5, 9.5), (15.5, 18.5)):
                ax.axvspan(start, end, color="#e5ede9", zorder=0)
        rows = [(hour, baseline, boosted) for day, hour, baseline, boosted in profile
                if day == weekday]
        if rows:
            hours, baseline, boosted = zip(*rows)
            ax.plot(hours, baseline, label="Weekly lag", color="#9b4e2e", marker="o", ms=3)
            ax.plot(hours, boosted, label="Gradient boosting", color="#065d56", marker="o", ms=3)
        ax.set(title=title, xlabel="Hour beginning (New York)", xticks=range(0, 24, 4),
               xlim=(-0.4, 23.4), ylim=(0, None))
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.25)
    axes[0].set_ylabel("MAE (trips per station-hour)")
    axes[1].legend(frameon=False)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_boosted_report(con, settings, trials, validation_sizes, train_size, report_dir):
    report_dir.mkdir(parents=True, exist_ok=True)
    con.execute("""
        CREATE TEMP VIEW paired_predictions AS
        SELECT * FROM boosted_predictions WHERE baseline_prediction IS NOT NULL
    """)
    eligible, all_mae = con.execute("""
        SELECT count(*), avg(boosted_absolute_error) FROM boosted_predictions
    """).fetchone()
    paired, baseline, boosted = con.execute("""
        SELECT count(*), avg(baseline_absolute_error), avg(boosted_absolute_error)
        FROM paired_predictions
    """).fetchone()
    if not paired:
        raise ValueError("No holdout station-hours have both forecasts")

    stations = con.execute("""
        SELECT station_id, station_name, count(*), avg(baseline_absolute_error),
               avg(boosted_absolute_error)
        FROM paired_predictions GROUP BY station_id, station_name ORDER BY station_id
    """).fetchall()
    segments = con.execute("""
        SELECT segment, count(*), avg(baseline_absolute_error), avg(boosted_absolute_error)
        FROM paired_predictions GROUP BY segment ORDER BY segment
    """).fetchall()
    profile = con.execute("""
        SELECT weekday, hour_of_day, avg(baseline_absolute_error), avg(boosted_absolute_error)
        FROM paired_predictions GROUP BY weekday, hour_of_day ORDER BY weekday, hour_of_day
    """).fetchall()
    hardest_segment, _, segment_baseline, segment_boosted = max(segments, key=lambda row: row[3])
    worst_date, worst_mae = con.execute("""
        SELECT hour_local::DATE AS day, avg(boosted_absolute_error)
        FROM boosted_predictions
        GROUP BY day ORDER BY avg(boosted_absolute_error) DESC, day LIMIT 1
    """).fetchone()

    plot_comparison(profile, report_dir / "boosted_mae.png")
    change = f", a {(boosted / baseline - 1):+.1%} change from the baseline" if baseline else ""
    leaves, trees = settings
    report = [
        "# Gradient boosting for hourly Citi Bike departures",
        "",
        "The model forecasts the published trip-start count at each of the same ten "
        "stations used in the weekly-lag benchmark. September 1–30, 2025 was held out "
        "from model fitting and parameter selection.",
        "",
        f"**September MAE was {boosted:.2f} for gradient boosting and {baseline:.2f} "
        f"for the weekly lag** across {paired:,} matched station-hours{change}. "
        "MAE is measured in trips per station-hour.",
    ]
    if eligible > paired:
        report += [
            "",
            f"The model's MAE across all {eligible:,} covered station-hours was {all_mae:.2f}. "
            "The tables and plot use only matched rows.",
        ]
    report += [
        "",
        "## Rolling validation",
        "",
        "Each fold trained on an expanding window starting April 1 and scored the next "
        "month. Training labels had to be available at the fold cutoff. Validation labels "
        "had to be available by September 1. The candidate with the lowest pooled MAE "
        "across June, July and August was fitted once using "
        f"{train_size:,} available labels before September 1. The winner used "
        f"{leaves} maximum leaves per tree and {trees} trees.",
        "",
        f"| Max leaves | Trees | June ({validation_sizes[0]:,}) | July ({validation_sizes[1]:,}) "
        f"| August ({validation_sizes[2]:,}) | Pooled MAE |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for (max_leaves, iterations), scores, pooled in trials:
        report.append(f"| {max_leaves} | {iterations} | {scores[0]:.3f} | {scores[1]:.3f} | "
                      f"{scores[2]:.3f} | {pooled:.3f} |")
    report += [
        "",
        "The station cohort was fixed using April–August trip starts, so these validation "
        "scores describe model selection for those stations. The September comparison "
        "uses the frozen cohort and model.",
        "",
        "## Holdout error by station",
        "",
        "| Start station ID | Station | Matched hours | Weekly-lag MAE | Boosted MAE |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for station_id, name, count, weekly, model in stations:
        report.append(f"| {station_id} | {name} | {count:,} | {weekly:.2f} | {model:.2f} |")

    report += [
        "",
        "## Holdout error by time of day",
        "",
        "Weekday commute windows are 07:00–10:00 and 16:00–19:00 New York time, "
        "including holidays that fall Monday through Friday.",
        "",
        "| Period | Matched station-hours | Weekly-lag MAE | Boosted MAE |",
        "| --- | ---: | ---: | ---: |",
    ]
    for segment, count, weekly, model in segments:
        report.append(f"| {segment} | {count:,} | {weekly:.2f} | {model:.2f} |")
    report += [
        "",
        "![September MAE at each local hour for weekly lag and gradient boosting, "
        "split by weekdays and weekends.](boosted_mae.png)",
        "",
        f"**{hardest_segment}** remained the model's hardest time group, with MAE "
        f"{segment_boosted:.2f} versus {segment_baseline:.2f} for the weekly lag. "
        f"The model's highest-error date was {worst_date:%B} {worst_date.day}, "
        f"with an MAE of {worst_mae:.2f}. The inputs capture recent counts and calendar "
        "patterns. Weather, events beyond the holiday calendar, and real-time bike inventory "
        "were outside this experiment.",
        "",
        "## What was available at forecast time",
        "",
        "The model uses station ID, local hour, day of week, federal holiday flags for "
        "the forecast day and one week earlier, and station lags of 1, 2, 3, 4, 24, 48, "
        "168 and 336 hours. A lag is available after its source hour and all recorded "
        "rides in it have ended. Uncovered or unfinished lag hours are missing values "
        "for the trees. September observations can supply later September lag features "
        "as they become available. The model stays fixed throughout September.",
        "",
        "The availability checks use archived timestamps. Live feed availability and "
        "station uptime remain unverified.",
        "",
    ]
    (report_dir / "boosted.md").write_text("\n".join(report), encoding="utf-8")
