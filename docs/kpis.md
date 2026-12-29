# KPI dictionary · New York station activity

The default event window is 1 September 2025 inclusive through 1 March 2026 exclusive. Filter by local start for trip behaviour and departures, local end for arrivals. Use only accepted Silver records. March supplies late endings. The end-month quality cohort includes all seven archives. In the table below, a station means a source identifier. All flow and membership shares use unrounded counts.

| Measure | Calculation and unit | Aggregation and limitations |
| --- | --- | --- |
| Trips | Count ride_id by start window, rides | fct_trips also includes earlier starts ending inside the window. Specify start dates. Add over disjoint cohorts. Missing endpoints allowed |
| Station departures | Count known origins by start time, rides | Sum departures across disjoint station periods. An unidentified origin contributes only to trip metrics |
| Station arrivals | Count known destinations by end time, rides | Sum arrivals separately. Boundary crossings and missing IDs allow totals to differ |
| Net departure flow | Departures less arrivals, rides | Signed and additive. Recompute absolute rank after aggregation. Excludes operator moves and inventory |
| Average daily demand | Station departures divided by observed active station days, trips/day | Recompute denominator at chosen station grain. For system averages count distinct observed dates. Missing days are unknown |
| Rolling seven-day demand | Mean of daily departures over today and six preceding calendar dates, trips/active day | Includes days with either endpoint, crosses months and truncates at sample start. Never sum rolling values |
| Peak-hour demand | Maximum departures in one active station-hour, rides. Profile uses highest mean across clock hours within a day type | Re-aggregate to the desired hourly grain first. Repeated fall hour is combined |
| Member and casual shares | Members divided by known departures and its complement, percent | Divide summed counts. For rider behaviour use all starts by category divided by all starts, including missing origins |
| Average duration | Sum duration_seconds divided by trips, seconds | Use trip-weighted group means. Wall-clock durations near DST can be ambiguous |
| Median duration | 50th percentile of individual duration_seconds, seconds | Recompute from trips at report grain. Group medians cannot be averaged |
| Month-over-month change | Current station departures less previous calendar month, rides | Null across gaps. Month lengths and active days vary. Never add changes across overlapping periods |
| Volatility | Population standard deviation of departures across hours with any station activity, trips/hour | Recompute from hourly distribution. Missing inactive hours can bias comparisons |
| Concentration | Sum starts at stations ranked 1–10 divided by all known starts in month, percent | Includes ties. Rerank within the selected period before calculating a new share |
| Identifier completeness | Non-null origin or destination count divided by accepted archive rows, percent per role | Use separate numerators for each role. Missing names and missing IDs are distinct |
| Quarantine rate | (Source rows minus accepted) divided by source rows, percent | Weight by raw archive rows. Review flags can include valid unusual observations |
| Commute share | Monday–Friday starts in hours 07–09 or 16–18 divided by all segment starts, percent | Clock-time proxy. Holidays included. No inferred trip purpose |
| Active station count | Distinct known start IDs in a segment and period, identifiers | Recount distinct IDs over the desired slice. Multiple spellings may inflate totals |

Use a blank for zero denominators. Keep station roles separate in a semantic layer. Relate each fact to unique dimensions, filter from dimensions to facts and aggregate each fact to matching keys before comparisons. Never join daily rows directly to individual trips or multiply endpoints to estimate trip counts. Retain both numerator and denominator for weighted recomputation.
