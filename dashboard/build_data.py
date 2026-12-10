"""Export the October holdout as a static dashboard dataset."""

import argparse
import json
from datetime import date, timedelta
from math import isfinite
from pathlib import Path
from statistics import mean

import duckdb

ROOT = Path(__file__).resolve().parents[1]
START = date(2025, 10, 1)
END = date(2025, 11, 1)
TARGET_COVERAGE = 0.90
METHODS = ("scaled", "pooled")
PERIODS = ("Weekday AM commute", "Weekday PM commute", "Weekday outside commute", "Weekend")


def time_group(hour):
    if hour.weekday() >= 5:
        return "Weekend"
    if 7 <= hour.hour < 10:
        return "Weekday AM commute"
    if 16 <= hour.hour < 19:
        return "Weekday PM commute"
    return "Weekday outside commute"


def export_data(rows):
    dates = [(START + timedelta(days=offset)).isoformat() for offset in range((END - START).days)]
    day_index = {day: index for index, day in enumerate(dates)}
    stations = {}
    hours = set()
    errors = []
    matched_errors = []
    baseline_errors = []
    measurements = {
        method: {period: [] for period in ("Overall", *PERIODS)} for method in METHODS
    }

    for row in rows:
        station_id, name, hour, actual, weekly, point, scaled_low, scaled_high, pooled_low, pooled_high = row
        day = hour.date().isoformat()
        if day not in day_index or hour.minute or hour.second or hour.microsecond:
            raise ValueError(f"Expected an October clock-hour boundary, got {hour}")
        if station_id not in stations:
            stations[station_id] = {
                "id": station_id, "name": name, "days": [[None] * 24 for _ in dates]
            }
        station = stations[station_id]
        day_values = station["days"][day_index[day]]
        if name != station["name"] or day_values[hour.hour] is not None:
            raise ValueError(f"Conflicting values for {station_id} at {hour}")
        if actual < 0 or (weekly is not None and weekly < 0):
            raise ValueError(f"Invalid departure count for {station_id} at {hour}")

        day_values[hour.hour] = [actual, point, weekly, scaled_low, scaled_high, pooled_low, pooled_high]
        hours.add(hour)
        point_error = abs(actual - point)
        errors.append(point_error)
        if weekly is not None:
            matched_errors.append(point_error)
            baseline_errors.append(abs(actual - weekly))

        for method, lower, upper in zip(METHODS, (scaled_low, pooled_low), (scaled_high, pooled_high)):
            if not (all(isfinite(value) for value in (lower, point, upper))
                    and 0 <= lower <= point <= upper):
                raise ValueError(f"Invalid {method} bounds for {station_id} at {hour}")
            measurement = (lower <= actual <= upper, upper - lower)
            measurements[method]["Overall"].append(measurement)
            measurements[method][time_group(hour)].append(measurement)

    if not stations or len(errors) != len(hours) * len(stations):
        raise ValueError("Expected every covered hour to have one row per station")

    def summarize(values):
        if not values:
            return None
        covered, widths = zip(*values)
        return {"coverage": mean(covered), "meanWidth": mean(widths)}

    return {
        "dates": dates,
        "targetCoverage": TARGET_COVERAGE,
        "summary": {
            "scored": len(errors),
            "excludedHours": len(dates) * 24 - len(hours),
            "forecastMae": mean(errors),
            "matchedHours": len(matched_errors),
            "matchedForecastMae": mean(matched_errors) if matched_errors else None,
            "weeklyMae": mean(baseline_errors) if baseline_errors else None,
            "intervals": {
                method: {period: summarize(values) for period, values in groups.items()}
                for method, groups in measurements.items()
            },
        },
        "stations": sorted(stations.values(), key=lambda station: (station["name"], station["id"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "build" / "october_intervals.parquet")
    parser.add_argument("--output", type=Path, default=ROOT / "dashboard" / "october.json")
    args = parser.parse_args()
    with duckdb.connect() as con:
        rows = con.execute("""
            SELECT station_id, station_name, hour_local, actual, weekly_lag, point_prediction,
                   scaled_lower, scaled_upper, pooled_lower, pooled_upper
            FROM read_parquet(?) ORDER BY station_id, hour_local
        """, [str(args.input)]).fetchall()
    data = export_data(rows)
    args.output.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
