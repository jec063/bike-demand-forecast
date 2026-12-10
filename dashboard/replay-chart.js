const COLORS = {
  ink: "#536673", grid: "#dfe8eb", actual: "#13425b", forecast: "#b35019",
  weekly: "#7253a3", band: "#bfe3df", gap: "#e9edf0", cursor: "#658495",
};

export function intervalFor(row, method) {
  return method === "scaled" ? row.slice(3, 5) : row.slice(5, 7);
}

function roundAxis(maximum) {
  const roughStep = Math.max(maximum, 4) / 4;
  const order = 10 ** Math.floor(Math.log10(roughStep));
  const step = [1, 2, 2.5, 5, 10].find((size) => size * order >= roughStep) * order;
  return { step, ceiling: Math.ceil(maximum / step) * step || 4 };
}

export function drawChart(canvas, rows, method, showWeekly, selectedHour) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return null;

  const pixelRatio = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * pixelRatio);
  const pixelHeight = Math.round(height * pixelRatio);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const plot = { left: 37, right: width - 10, top: 14, bottom: height - 46 };
  const spacing = (plot.right - plot.left) / 24;
  const x = (hour) => plot.left + (hour + 0.5) * spacing;
  const limits = rows.filter(Boolean).map((row) => (
    Math.max(row[0], intervalFor(row, method)[1], showWeekly ? (row[2] ?? 0) : 0)
  ));
  const { step, ceiling } = roundAxis(Math.max(4, ...limits));
  const y = (count) => plot.bottom - (plot.bottom - plot.top) * count / ceiling;

  ctx.font = "11px system-ui, sans-serif";
  ctx.fillStyle = COLORS.ink;
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (let count = 0; count <= ceiling; count += step) {
    ctx.strokeStyle = COLORS.grid;
    ctx.beginPath();
    ctx.moveTo(plot.left, y(count));
    ctx.lineTo(plot.right, y(count));
    ctx.stroke();
    ctx.fillText(count.toLocaleString("en-US"), plot.left - 7, y(count));
  }

  ctx.save();
  ctx.beginPath();
  ctx.rect(plot.left, plot.top, plot.right - plot.left, plot.bottom - plot.top);
  ctx.clip();
  rows.forEach((row, hour) => {
    if (row !== null) return;
    ctx.fillStyle = COLORS.gap;
    ctx.fillRect(x(hour) - spacing / 2, plot.top, spacing, plot.bottom - plot.top);
  });

  const band = (start, end) => {
    ctx.fillStyle = COLORS.band;
    if (start === end) {
      const [lower, upper] = intervalFor(rows[start], method);
      ctx.fillRect(x(start) - spacing / 4, y(upper), spacing / 2, y(lower) - y(upper));
      return;
    }
    ctx.beginPath();
    ctx.moveTo(x(start), y(intervalFor(rows[start], method)[1]));
    for (let hour = start + 1; hour <= end; hour++) {
      ctx.lineTo(x(hour), y(intervalFor(rows[hour], method)[1]));
    }
    for (let hour = end; hour >= start; hour--) {
      ctx.lineTo(x(hour), y(intervalFor(rows[hour], method)[0]));
    }
    ctx.closePath();
    ctx.fill();
  };

  let bandStart = null;
  for (let hour = 0; hour <= rows.length; hour++) {
    if (rows[hour]) {
      bandStart ??= hour;
    } else if (bandStart !== null) {
      band(bandStart, hour - 1);
      bandStart = null;
    }
  }

  const line = (column, color, dash, weight) => {
    let connected = false;
    ctx.strokeStyle = color;
    ctx.lineWidth = weight;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.setLineDash(dash);
    ctx.beginPath();
    rows.forEach((row, hour) => {
      const value = row?.[column];
      if (value == null) {
        connected = false;
        return;
      }
      if (connected) ctx.lineTo(x(hour), y(value));
      else ctx.moveTo(x(hour), y(value));
      connected = true;
    });
    ctx.stroke();
  };

  if (showWeekly) line(2, COLORS.weekly, [5, 4], 1.6);
  line(1, COLORS.forecast, [], 2.15);
  line(0, COLORS.actual, [], 2.45);
  ctx.setLineDash([3, 3]);
  ctx.strokeStyle = COLORS.cursor;
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(x(selectedHour), plot.top);
  ctx.lineTo(x(selectedHour), plot.bottom);
  ctx.stroke();
  const selected = rows[selectedHour];
  if (selected) {
    for (const [column, color] of [[0, COLORS.actual], [1, COLORS.forecast]]) {
      ctx.beginPath();
      ctx.fillStyle = color;
      ctx.arc(x(selectedHour), y(selected[column]), 3.8, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.restore();

  ctx.fillStyle = COLORS.ink;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const ticks = width < 520 ? [0, 6, 12, 18, 23] : [0, 3, 6, 9, 12, 15, 18, 21, 23];
  for (const hour of ticks) {
    ctx.fillText(`${String(hour).padStart(2, "0")}:00`, x(hour), plot.bottom + 9);
  }
  ctx.fillText("Hour beginning (New York time)", (plot.right + plot.left) / 2, height - 13);
  return { left: plot.left, spacing };
}
