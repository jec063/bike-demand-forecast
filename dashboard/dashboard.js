import { drawChart, intervalFor } from "./replay-chart.js";

const byId = (id) => document.getElementById(id);
const setText = (id, value) => { byId(id).textContent = value; };
const number = new Intl.NumberFormat("en-US");
const twoDecimals = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const percent = new Intl.NumberFormat("en-US", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const dateLabel = new Intl.DateTimeFormat("en-US", {
  timeZone: "UTC", weekday: "long", month: "long", day: "numeric",
});
const methodLabels = { scaled: "Demand-scaled", pooled: "Pooled" };
const timeLabel = (hour) => `${String(hour).padStart(2, "0")}:00`;
const inRange = (row, method) => {
  const [lower, upper] = intervalFor(row, method);
  return lower <= row[0] && row[0] <= upper;
};
const formatRange = (row, method) => {
  const [lower, upper] = intervalFor(row, method);
  return `${number.format(Math.ceil(lower))}–${number.format(Math.floor(upper))}`;
};

function renderSummary(data, method) {
  const stats = data.summary;
  setText("boosted-mae", twoDecimals.format(stats.matchedForecastMae ?? stats.forecastMae));
  setText("matched-scope", stats.matchedHours
    ? `${number.format(stats.matchedHours)} matched station-hours`
    : "All scored station-hours");
  setText("weekly-mae", stats.weeklyMae === null ? "—" : twoDecimals.format(stats.weeklyMae));
  setText("overall-coverage-label", `${methodLabels[method]} coverage`);
  const overall = stats.intervals[method].Overall;
  setText("overall-coverage", percent.format(overall.coverage));
  setText("overall-width", `${twoDecimals.format(overall.meanWidth)} trips mean width`);
  setText("scored-count", number.format(stats.scored));
  const word = stats.excludedHours === 1 ? "hour" : "hours";
  setText("excluded-count", `${number.format(stats.excludedHours)} source ${word} excluded`);
}

function renderCoverage(data, method) {
  setText("coverage-subtitle", `${methodLabels[method]} intervals across all 10 stations`);
  const target = `${Math.round(data.targetCoverage * 100)}% target`;
  setText("coverage-target", target);
  setText("interval-legend", `${Math.round(data.targetCoverage * 100)}% interval`);
  const elements = [];
  for (const [period, stats] of Object.entries(data.summary.intervals[method])) {
    if (period === "Overall" || stats === null) continue;

    const row = document.createElement("div");
    row.className = "coverage-row";
    const label = document.createElement("span");
    label.textContent = period;
    const track = document.createElement("div");
    track.className = "coverage-track";
    const bar = document.createElement("span");
    bar.className = "coverage-bar";
    bar.setAttribute("aria-hidden", "true");
    const fill = document.createElement("i");
    fill.className = "coverage-fill";
    fill.classList.toggle("below", stats.coverage < data.targetCoverage);
    fill.style.width = `${stats.coverage * 100}%`;
    const marker = document.createElement("i");
    marker.className = "coverage-marker";
    marker.style.left = `${data.targetCoverage * 100}%`;
    bar.append(fill, marker);
    const observed = document.createElement("strong");
    observed.textContent = percent.format(stats.coverage);
    track.append(bar, observed);
    const width = document.createElement("span");
    width.className = "coverage-width";
    width.textContent = `${twoDecimals.format(stats.meanWidth)} trips`;
    row.append(label, track, width);
    elements.push(row);
  }
  byId("coverage-rows").replaceChildren(...elements);
}

function renderHour(row, hour, method, showWeekly) {
  setText("hour-title", timeLabel(hour));
  byId("hour-values").hidden = row === null;
  byId("hour-gap").hidden = row !== null;
  if (row === null) return;
  setText("hour-actual", number.format(row[0]));
  setText("hour-forecast", decimal.format(row[1]));
  byId("hour-weekly-row").hidden = !showWeekly;
  setText("hour-weekly", row[2] === null ? "—" : number.format(row[2]));
  setText("hour-range", formatRange(row, method));
  const inside = inRange(row, method);
  const verdict = byId("hour-verdict");
  verdict.textContent = inside ? "Actual was within the range." : "Actual was outside the range.";
  verdict.className = inside ? "inside" : "outside";
}

function renderDay(rows, method) {
  const scored = rows.filter(Boolean);
  const count = scored.length;
  const total = scored.reduce((sum, row) => sum + row[0], 0);
  const absoluteError = scored.reduce((sum, row) => sum + Math.abs(row[0] - row[1]), 0);
  const covered = scored.filter((row) => inRange(row, method)).length;
  setText("day-actual", count ? number.format(total) : "—");
  setText("day-mae", count ? twoDecimals.format(absoluteError / count) : "—");
  setText("day-coverage", count ? percent.format(covered / count) : "—");
  setText("day-scored", `${count} / 24`);
  byId("gap-legend").hidden = count === 24;

  const tableRows = rows.map((row, hour) => {
    const tr = document.createElement("tr");
    const hourCell = document.createElement("th");
    hourCell.scope = "row";
    hourCell.textContent = timeLabel(hour);
    tr.append(hourCell);
    if (row === null) {
      const gap = tr.insertCell();
      gap.colSpan = 5;
      gap.textContent = "Source gap · not scored";
      tr.className = "gap-row";
      return tr;
    }

    const values = [
      number.format(row[0]), decimal.format(row[1]), row[2] === null ? "—" : number.format(row[2]),
      formatRange(row, method), inRange(row, method) ? "Within range" : "Outside range",
    ];
    for (const value of values) tr.insertCell().textContent = value;
    return tr;
  });
  byId("hourly-rows").replaceChildren(...tableRows);
}

async function main() {
  const response = await fetch("./october.json");
  if (!response.ok) throw new Error(`Forecast data returned HTTP ${response.status}`);
  const data = await response.json();
  const stations = new Map(data.stations.map((station) => [station.id, station]));
  const params = new URLSearchParams(window.location.search);

  const stationField = byId("station");
  for (const station of stations.values()) {
    const option = document.createElement("option");
    option.value = station.id;
    option.textContent = station.name;
    stationField.append(option);
  }
  stationField.value = stations.has(params.get("station")) ? params.get("station") : "6140.05";
  if (!stationField.value) stationField.selectedIndex = 0;
  const dateField = byId("day");
  dateField.min = data.dates[0];
  dateField.max = data.dates.at(-1);
  let currentDay = data.dates.includes(params.get("date")) ? params.get("date") : "2025-10-15";
  dateField.value = currentDay;

  const methodField = byId("method");
  methodField.value = params.get("interval") === "pooled" ? "pooled" : "scaled";
  const weeklyToggle = byId("weekly-toggle");
  const canvas = byId("chart");
  let selectedHour = 8;
  let rows = [];
  let chartMetrics = null;

  const redraw = () => {
    chartMetrics = drawChart(canvas, rows, methodField.value, weeklyToggle.checked, selectedHour);
  };

  const selectHour = (hour) => {
    const next = Math.min(Math.max(hour, 0), 23);
    if (next === selectedHour) return;
    selectedHour = next;
    renderHour(rows[selectedHour], selectedHour, methodField.value, weeklyToggle.checked);
    redraw();
  };

  const render = () => {
    if (data.dates.includes(dateField.value)) currentDay = dateField.value;
    else dateField.value = currentDay;

    const dayIndex = data.dates.indexOf(currentDay);
    const station = stations.get(stationField.value);
    const label = dateLabel.format(new Date(`${currentDay}T00:00:00Z`));
    rows = station.days[dayIndex];
    byId("previous-day").disabled = dayIndex === 0;
    byId("next-day").disabled = dayIndex === data.dates.length - 1;
    byId("weekly-legend").hidden = !weeklyToggle.checked;
    setText("chart-day", label);
    setText("table-caption", `Hourly forecasts for ${station.name} on ${label}`);
    canvas.setAttribute("aria-label", `Hourly departures for ${station.name} on ${label}`);
    renderSummary(data, methodField.value);
    renderCoverage(data, methodField.value);
    renderDay(rows, methodField.value);
    renderHour(rows[selectedHour], selectedHour, methodField.value, weeklyToggle.checked);
    redraw();

    const nextUrl = new URL(window.location.href);
    nextUrl.searchParams.set("station", station.id);
    nextUrl.searchParams.set("date", currentDay);
    nextUrl.searchParams.set("interval", methodField.value);
    window.history.replaceState(null, "", nextUrl);
  };

  const stepDay = (offset) => {
    dateField.value = data.dates[data.dates.indexOf(currentDay) + offset] ?? currentDay;
    render();
  };
  byId("previous-day").addEventListener("click", () => stepDay(-1));
  byId("next-day").addEventListener("click", () => stepDay(1));
  for (const field of [stationField, dateField, methodField, weeklyToggle]) {
    field.addEventListener("change", render);
  }
  const inspectPointer = (event) => {
    if (!chartMetrics) return;
    const offset = event.clientX - canvas.getBoundingClientRect().left - chartMetrics.left;
    selectHour(Math.floor(offset / chartMetrics.spacing));
  };
  canvas.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse") inspectPointer(event);
  });
  canvas.addEventListener("click", inspectPointer);
  canvas.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    selectHour(selectedHour + (event.key === "ArrowLeft" ? -1 : 1));
  });

  byId("load-status").hidden = true;
  byId("dashboard").hidden = false;
  render();
  new ResizeObserver(redraw).observe(canvas);
}

main().catch((error) => {
  console.error(error);
  byId("dashboard").hidden = true;
  byId("load-status").hidden = false;
  setText("load-status", "The forecast data could not be loaded. Refresh the page to try again.");
});
