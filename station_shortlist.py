"""Rank stations by forecast departures and evaluate a limited review budget."""

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / "dashboard/october.json"
REPORT = ROOT / "reports/station_shortlist.md"


class StationHour(NamedTuple):
    station_id: str
    name: str
    actual: int
    boosted: float
    weekly: int | None


def hour_rows(snapshot, day, hour):
    return [
        StationHour(station["id"], station["name"], *station["days"][day][hour][:3])
        for station in snapshot["stations"] if station["days"][day][hour] is not None
    ]


def shortlist(rows, score, budget):
    return sorted(rows, key=lambda row: (-getattr(row, score), row.station_id))[:budget]


def matched_hours(snapshot):
    matched = []
    missing_counts = missing_weekly = 0
    for day, date in enumerate(snapshot["dates"]):
        for hour in range(24):
            rows = hour_rows(snapshot, day, hour)
            if len(rows) != len(snapshot["stations"]):
                missing_counts += 1
            elif any(row.weekly is None for row in rows):
                missing_weekly += 1
            else:
                matched.append((datetime.fromisoformat(date).replace(hour=hour), rows))
    return matched, missing_counts, missing_weekly


def result_row(label, hours, budget):
    captured = [
        sum(sum(row.actual for row in shortlist(rows, col, budget)) for _, rows in hours)
        for col in ("actual", "boosted", "weekly")
    ]
    oracle, boosted, weekly = captured
    return (f"| {label} | {budget} | {len(hours)} | {boosted / oracle:.1%} | "
            f"{weekly / oracle:.1%} | {(oracle - boosted) / len(hours):.2f} | "
            f"{(oracle - weekly) / len(hours):.2f} |")


def report(snapshot):
    hours, missing_counts, missing_weekly = matched_hours(snapshot)
    lines = [
        "# Which stations will have the most departures?", "",
        "Suppose an analyst can review only three of the ten stations at the start of "
        "each hour. Rank stations by predicted departures and count the trips that "
        "subsequently started at those stations. The hindsight benchmark picks the "
        "three busiest stations using their observed counts.", "",
        f"The October 2025 replay has {len(hours)} matched hours. We excluded "
        f"{missing_counts} hours with incomplete observations and {missing_weekly} additional "
        "hours missing a weekly forecast. Every comparison uses the same ten candidates.", "",
        "Capture divides total departures at shortlisted stations by the hindsight total "
        "for the same budget. Shortfall is the mean number of departures per hour by "
        "which the shortlist trails hindsight. Ties are broken by ascending station ID. "
        "Different selections with equal observed counts earn equal credit.", "",
        "| Hours (New York time) | Stations selected | Hours scored | Boosted capture | "
        "Weekly capture | Boosted shortfall | Weekly shortfall |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for budget in (1, 3, 5):
        lines.append(result_row("All", hours, budget))
    for label, start, end in [("Weekday AM (07–10)", 7, 10), ("Weekday PM (16–19)", 16, 19)]:
        subset = [(t, rows) for t, rows in hours if t.weekday() < 5 and start <= t.hour < end]
        lines.append(result_row(label, subset, 3))
    lines.extend(["", "The budgets represent hypothetical review capacity. These ten stations "
                  "were selected using April–August data. The replay measures the ability to "
                  "locate observed departures within that group. Estimating stockout risk or "
                  "the benefit of rebalancing would also require bike inventories and arrivals.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("report")
    build.add_argument("--output", type=Path, default=REPORT)
    rank = commands.add_parser("rank")
    rank.add_argument("hour", help="October 2025 New York hour, YYYY-MM-DDTHH")
    rank.add_argument("--budget", type=int, choices=range(1, 11), default=3)
    args = parser.parse_args()
    snapshot = json.loads(SNAPSHOT.read_text())
    if args.command == "report":
        args.output.write_text(report(snapshot), encoding="utf-8")
        return
    try:
        stamp = datetime.strptime(args.hour, "%Y-%m-%dT%H")
        day = snapshot["dates"].index(stamp.date().isoformat())
    except ValueError:
        parser.error("Choose an October 2025 local hour in YYYY-MM-DDTHH format")
    rows = hour_rows(snapshot, day, stamp.hour)
    if len(rows) != len(snapshot["stations"]):
        parser.error("The archive has incomplete coverage for this hour")
    print(f"{stamp:%Y-%m-%d %H:%M} New York | forecast departures")
    for station_id, name, _, point, _ in shortlist(rows, "boosted", args.budget):
        print(f"{point:6.1f}  {name} ({station_id})")


if __name__ == "__main__":
    main()
