"""Evaluate the prespecified trip-feed delay claim on the December holdout."""

from datetime import date

from delay_training import evaluate_delays

DECEMBER_START = date(2025, 12, 1)
DECEMBER_END = date(2026, 1, 1)
FALL_BACK_DATE = date(2025, 11, 2)
REQUIRED_DELAYS = (2, 3, 6)
ON_TIME_LIMIT = 0.05


def assess_claim(rows):
    errors = {delay: (original, trained) for delay, original, trained, _ in rows}
    original, trained = errors[0]
    penalty = (trained - original) / original
    wins = [delay for delay in REQUIRED_DELAYS if errors[delay][1] < errors[delay][0]]
    passed = trained < original * (1 + ON_TIME_LIMIT) and len(wins) == len(REQUIRED_DELAYS)
    return penalty, wins, passed


def run_december_holdout(con, audit, build_dir, report_dir):
    train_size, _, station_hours = evaluate_delays(con, DECEMBER_START, DECEMBER_END)
    rows = con.execute("""
        SELECT delay_hours, avg(abs(actual - frozen)), avg(abs(actual - trained)),
               avg(abs(actual - calendar))
        FROM delay_training_predictions GROUP BY delay_hours ORDER BY delay_hours
    """).fetchall()
    periods = con.execute("""
        WITH commute AS (
            SELECT *, CASE WHEN hour_of_day BETWEEN 7 AND 9 THEN 'AM' ELSE 'PM' END AS period
            FROM delay_training_predictions
            WHERE weekday AND (hour_of_day BETWEEN 7 AND 9 OR hour_of_day BETWEEN 16 AND 18)
        )
        SELECT delay_hours, period, count(*), avg(abs(actual - frozen)),
               avg(abs(actual - trained)), avg(abs(actual - calendar))
        FROM commute GROUP BY delay_hours, period ORDER BY delay_hours, period
    """).fetchall()
    gaps = con.execute("""
        SELECT hour_local FROM coverage WHERE hour_local >= ?::TIMESTAMP
        AND hour_local < ?::TIMESTAMP AND populated_bins < 12 ORDER BY hour_local
    """, [DECEMBER_START, DECEMBER_END]).fetchall()
    carried = next(source["retained_starts"] for source in audit
                   if source["month"] == DECEMBER_END.isoformat())
    penalty, wins, passed = assess_claim(rows)
    improvement = ", ".join(f"{delay}h" for delay in wins) if wins else "none"
    verdict = "met both criteria" if passed else "fell short of the combined claim"
    lines = [
        "# December 2025 holdout for delay-trained forecasts",
        "",
        f"**The December replay {verdict}.** The relative change in on-time MAE was "
        f"**{penalty:+.2%}**. Among the three prespecified delays (2h, 3h and 6h), "
        f"the delay-trained booster improved at **{improvement}**.",
        "",
        "The claim requires lower MAE at each of 2h, 3h and 6h and an on-time MAE "
        "increase strictly below 5%. The comparison uses unrounded errors. The "
        "calendar-only model provides a reference.",
        "",
        "| Added delay | Original booster | Delay-trained booster | Calendar only |",
        "| --- | ---: | ---: | ---: |",
    ]
    for delay, original, trained, calendar in rows:
        lines.append(f"| {delay}h | {original:.2f} | {trained:.2f} | {calendar:.2f} |")
    lines += [
        "",
        f"MAE is in trips per station-hour. All models score the same {station_hours:,} "
        "station-hours per delay.",
        "",
        "## Weekday commute",
        "",
        "AM covers 07:00–10:00 and PM covers 16:00–19:00 in New York time.",
        "",
        "| Delay | Period | Station-hours | Original booster | Delay-trained booster | Calendar only |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for delay, period, count, original, trained, calendar in periods:
        lines.append(f"| {delay}h | {period} | {count:,} | {original:.2f} | {trained:.2f} | {calendar:.2f} |")
    lines += [
        "",
        "## Data and frozen protocol",
        "",
        f"The three models use the original {train_size:,} eligible April–August targets "
        "and October experiment settings. The ten stations are unchanged. The holiday "
        "features include the known November and December federal holidays. December "
        "targets and errors were reserved for evaluation. Past trips can supply lag "
        "features once the source count has settled and the simulated delay has elapsed.",
        "",
        "The November 2 clock-change day was dropped because archive timestamps lack "
        "offsets. The longest December lag looks back 14 days, so November 2 is outside "
        "the holdout's lag window.",
        "",
        f"The January archive supplied {carried:,} December starts whose rides ended in January. "
        f"The source coverage rule excluded {len(gaps)} of 744 December hours.",
    ]
    if gaps:
        excluded = ", ".join(f"{hour:%Y-%m-%d %H:%M}" for hour, in gaps)
        lines.append(f"Excluded New York hour starts were {excluded}.")
    lines += ["", "Feed delays were simulated. Performance on a live feed remains unverified.", ""]
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "december_holdout.md").write_text("\n".join(lines), encoding="utf-8")
    build_dir.mkdir(parents=True, exist_ok=True)
    con.table("delay_training_predictions").order("delay_hours, hour_local, station_id").write_parquet(
        str(build_dir / "december_holdout.parquet")
    )
