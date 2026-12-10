"""Present the original, delay-trained, and calendar-only forecasts."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_comparison(rows, path):
    delays = [row[0] for row in rows]
    fig, ax = plt.subplots(figsize=(8.6, 4.6), layout="constrained")
    ax.plot(delays, [row[1] for row in rows], color="#93502d", marker="o", label="Original booster")
    ax.plot(delays, [row[2] for row in rows], color="#065d56", marker="o", label="Delay-trained booster")
    ax.plot(delays, [row[3] for row in rows], color="#586978", linestyle="--", label="Calendar only")
    ax.set(
        title="October 2025 forecast error under trip-feed delays",
        xlabel="Additional trip-count delay (hours)",
        ylabel="MAE (trips per station-hour)",
        xticks=delays,
        ylim=(0, None),
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_delay_training_report(con, train_size, augmented_size, station_hours, report_dir):
    table = con.execute("""
        SELECT delay_hours, avg(abs(actual - frozen)), avg(abs(actual - trained)),
               avg(abs(actual - calendar))
        FROM delay_training_predictions
        GROUP BY delay_hours ORDER BY delay_hours
    """).fetchall()
    by_period = con.execute("""
        SELECT delay_hours,
               CASE WHEN NOT weekday THEN 'Weekend'
                    WHEN hour_of_day BETWEEN 7 AND 9 THEN 'Weekday AM commute'
                    WHEN hour_of_day BETWEEN 16 AND 18 THEN 'Weekday PM commute'
                    ELSE 'Weekday outside commute' END AS period,
               avg(abs(actual - frozen)), avg(abs(actual - trained)), avg(abs(actual - calendar))
        FROM delay_training_predictions
        WHERE delay_hours IN (SELECT min(delay_hours) FROM delay_training_predictions
                              UNION ALL
                              SELECT max(delay_hours) FROM delay_training_predictions)
        GROUP BY delay_hours, period ORDER BY delay_hours, period
    """).fetchall()
    pooled = con.execute("""
        SELECT avg(abs(actual - frozen)), avg(abs(actual - trained)), avg(abs(actual - calendar))
        FROM delay_training_predictions
    """).fetchone()
    no_delay, max_delay = table[0], table[-1]
    wins = sum(trained < min(frozen, calendar) for _, frozen, trained, calendar in table[1:])
    report_dir.mkdir(parents=True, exist_ok=True)
    plot_comparison(table, report_dir / "october_delay_training.png")

    lines = [
        "# Training Citi Bike forecasts for delayed trip counts",
        "",
        f"The delay-trained booster sees several versions of the historical inputs during training. "
        f"All three models score the same {station_hours:,} October 2025 station-hours at "
        f"each of the {len(table)} tested delays.",
        "",
        f"With zero added delay, the delay-trained model scored **{no_delay[2]:.2f} MAE** "
        f"and the original scored **{no_delay[1]:.2f}**. At {max_delay[0]} hours, the "
        f"respective MAEs were **{max_delay[2]:.2f}** and **{max_delay[1]:.2f}**.",
        "",
        "| Added delay | Original booster | Delay-trained booster | Calendar only |",
        "| --- | ---: | ---: | ---: |",
    ]
    for delay, frozen, trained, calendar in table:
        lines.append(f"| {delay}h | {frozen:.2f} | {trained:.2f} | {calendar:.2f} |")
    lines += [
        f"| Equal weight across delays | {pooled[0]:.2f} | {pooled[1]:.2f} | {pooled[2]:.2f} |",
        "",
        "MAE is measured in trips per station-hour. The pooled result weights the tested "
        "delays equally. The frequency of each delay in a live feed is unknown.",
        "",
        f"The delay-trained booster had the lowest overall MAE at {wins} of the "
        f"{len(table) - 1} nonzero delays.",
        "",
        "![October MAE by simulated delay for the three models.](october_delay_training.png)",
        "",
        "## Results by time of day",
        "",
        "The table compares the shortest and longest tested delays. Weekday commute windows "
        "are 07:00–10:00 and 16:00–19:00 in New York time.",
        "",
        "| Delay | Period | Original booster | Delay-trained booster | Calendar only |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for delay, period, frozen, trained, calendar in by_period:
        lines.append(f"| {delay}h | {period} | {frozen:.2f} | {trained:.2f} | {calendar:.2f} |")
    lines += [
        "",
        "## Training and evaluation",
        "",
        f"All fits use the same {train_size:,} April–August station-hour targets available "
        f"by September 1. The original booster sees zero added lag delay during training. "
        f"The delay-trained booster sees each target once per delay, for {augmented_size:,} "
        "training examples. A count is withheld until its archived availability timestamp "
        "plus the simulated delay. The two boosters use the same feature set and tree "
        "settings. The calendar-only model uses station and calendar features.",
        "",
        "The delay-trained model learns from the lag values and the patterns of missing "
        "lags. Model weights stay fixed across all October replays. October was used in the "
        "earlier latency study, so these results are retrospective and live performance "
        "remains unverified.",
        "",
    ]
    (report_dir / "october_delay_training.md").write_text("\n".join(lines), encoding="utf-8")
