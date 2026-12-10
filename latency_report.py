"""Summarize point-forecast error and lag availability under added delays."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_latency(rows, path):
    frozen = [row for row in rows if row[0] is not None]
    fallback = next(row for row in rows if row[0] is None)
    delays = [row[0] for row in frozen]

    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    fig.suptitle("October 2025 forecasts with delayed trip counts")
    left.plot(delays, [row[1] for row in frozen], color="#065d56", marker="o", label="Frozen model")
    left.axhline(fallback[1], color="#94461b", linestyle="--", label="Calendar only")
    left.set(title="Forecast error", ylabel="MAE (trips per station-hour)", ylim=(0, None))
    left.legend(frameon=False)
    right.plot(delays, [row[5] * 100 for row in frozen], color="#065d56", marker="o")
    right.set(title="At least one 1–4 hour lag available", ylabel="October station-hours (%)",
              ylim=(0, 103))
    for ax in (left, right):
        ax.set(xlabel="Additional delay (hours)", xticks=delays)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.25)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def write_latency_report(con, station_hours, train_size, report_dir):
    rows = con.execute("""
        SELECT delay_hours, avg(abs(actual - forecast)),
               avg(abs(actual - forecast)) FILTER (WHERE weekday AND hour_of_day BETWEEN 7 AND 9),
               avg(abs(actual - forecast)) FILTER (WHERE weekday AND hour_of_day BETWEEN 16 AND 18),
               avg(abs(actual - forecast)) FILTER (WHERE NOT weekday),
               avg(recent_lag_available::INT), avg(lags_available)
        FROM latency_predictions
        GROUP BY delay_hours ORDER BY delay_hours NULLS LAST
    """).fetchall()
    normal, longest, fallback = rows[0], rows[-2], rows[-1]
    first_worse = next((row for row in rows[:-1] if row[1] > fallback[1]), None)
    report_dir.mkdir(parents=True, exist_ok=True)
    plot_latency(rows, report_dir / "october_latency.png")
    lines = [
        "# How late trip counts affect Citi Bike forecasts",
        "",
        f"An October 2025 replay compares the frozen boosted model under five added "
        f"trip-count delays with a separately fitted calendar-only model. Every scenario "
        f"scores the same {station_hours:,} station-hours across the same ten stations.",
        "",
        f"The frozen model's MAE was **{normal[1]:.2f} without an added delay** and "
        f"**{longest[1]:.2f} with {longest[0]} hours of added delay**. "
        f"The calendar-only model scored **{fallback[1]:.2f} MAE** without using trip counts.",
        "",
        "| Scenario | Overall MAE | Weekday AM | Weekday PM | Weekend | Any 1–4h lag | Mean lags available |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for delay, overall, am, pm, weekend, recent, available in rows:
        scenario = "Calendar only" if delay is None else f"Frozen, +{delay}h"
        lines.append(
            f"| {scenario} | {overall:.2f} | {am:.2f} | {pm:.2f} | {weekend:.2f} | "
            f"{recent:.1%} | {available:.2f} |"
        )
    lines += [
        "",
        "MAE is measured in trips per station-hour. Weekday AM covers 07:00–10:00 and "
        "weekday PM covers 16:00–19:00 in New York. Availability is computed at each "
        "forecast hour. The lag-based model has eight lag features.",
        "",
        "![Forecast error and short-lag availability as simulated delay increases.](october_latency.png)",
    ]
    if first_worse:
        lines += [
            "",
            f"At the first tested delay where the calendar-only model did better overall "
            f"({first_worse[0]} hours), MAE was {fallback[1]:.2f} versus {first_worse[1]:.2f}.",
        ]
    if longest[3] < fallback[3]:
        lines += [
            "",
            f"During weekday evening commutes, the frozen model still had lower MAE "
            f"at {longest[0]} hours of delay ({longest[3]:.2f} versus {fallback[3]:.2f}).",
        ]
    lines += [
        "",
        "## What the replay simulates",
        "",
        "A count first becomes eligible when its source hour and all recorded trips "
        "from that station-hour have ended. Each scenario adds a constant delay to "
        "that timestamp and hides any count that would still be pending when the "
        "forecast is issued. The underlying October target counts stay fixed.",
        "",
        f"Both models were fitted on the same {train_size:,} April–August labels available "
        "by September 1, using the existing boosted model's settings. The calendar-only "
        "model uses station ID, local hour, day of week, and holiday flags. The original "
        "model's fit stays fixed across delay scenarios. October was already used for "
        "the interval study, so this is a retrospective sensitivity analysis.",
        "",
        "Actual trip-feed delays and performance with a model retrained for delayed "
        "data remain unverified.",
        "",
    ]
    (report_dir / "october_latency.md").write_text("\n".join(lines), encoding="utf-8")
