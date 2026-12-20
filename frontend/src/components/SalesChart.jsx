import { useMemo, useRef, useState } from "react";

// Daily units sold (solid) and the forecast for the next days (dashed, same series),
// with a crosshair tooltip and a table view. Plain SVG: no chart library needed (F4, M6).
const W = 960, H = 240, M = { top: 16, right: 16, bottom: 28, left: 40 };
const SERIES = "#257de0";

// About four gridlines on round numbers: 0, 10, 20, ... or 0, 25, 50, ...
function niceScale(value) {
  const raw = Math.max(value, 1) / 4;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((m) => m >= raw);
  const max = Math.ceil(value / step) * step || step;
  return { max, ticks: Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step) };
}

const shortDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });

export default function SalesChart({ history, forecast, name }) {
  const [hover, setHover] = useState(null);
  const svgRef = useRef(null);
  const points = useMemo(() => [
    ...history.map((p) => ({ ...p, kind: "sold" })),
    ...forecast.map((p) => ({ ...p, kind: "forecast" })),
  ], [history, forecast]);

  if (points.length < 2) return <p className="muted">Not enough sales history for a chart yet.</p>;

  const { max, ticks } = niceScale(Math.max(...points.map((p) => p.units)));
  const x = (i) => M.left + (i / (points.length - 1)) * (W - M.left - M.right);
  const y = (v) => H - M.bottom - (v / max) * (H - M.top - M.bottom);
  const path = (list, offset) => list.map((p, i) => `${i ? "L" : "M"}${x(i + offset).toFixed(1)},${y(p.units).toFixed(1)}`).join("");
  const soldPath = path(history, 0);
  const lastSold = history.length - 1;
  const forecastPath = forecast.length ? path([history[lastSold], ...forecast], lastSold) : "";
  const xLabels = [0, Math.floor(lastSold / 2), points.length - 1];

  const onMove = (e) => {
    const box = svgRef.current.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((px - M.left) / (W - M.left - M.right)) * (points.length - 1));
    setHover(Math.max(0, Math.min(points.length - 1, i)));
  };
  const h = hover != null ? points[hover] : null;

  return (
    <figure className="chart">
      <div className="chart-plot">
        <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} role="img"
          aria-label={`${name}: units sold per day for ${history.length} days and forecast for ${forecast.length} days`}
          onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={W - M.right} y1={y(t)} y2={y(t)} className="grid" />
              <text x={M.left - 6} y={y(t) + 4} className="tick" textAnchor="end">{Math.round(t)}</text>
            </g>
          ))}
          {xLabels.map((i) => (
            <text key={i} x={x(i)} y={H - 8} className="tick" textAnchor={i === 0 ? "start" : i === points.length - 1 ? "end" : "middle"}>
              {shortDate(points[i].day)}
            </text>
          ))}
          <line x1={x(lastSold)} x2={x(lastSold)} y1={M.top} y2={H - M.bottom} className="today" />
          <path d={soldPath} fill="none" stroke={SERIES} strokeWidth="2" strokeLinejoin="round" />
          {forecastPath && <path d={forecastPath} fill="none" stroke={SERIES} strokeWidth="2" strokeDasharray="5 4" />}
          <text x={x(lastSold) - 4} y={M.top + 8} className="label" textAnchor="end">sold</text>
          {forecast.length > 0 && <text x={x(lastSold) + 4} y={M.top + 8} className="label">forecast</text>}
          {h && (
            <g>
              <line x1={x(hover)} x2={x(hover)} y1={M.top} y2={H - M.bottom} className="crosshair" />
              <circle cx={x(hover)} cy={y(h.units)} r="4.5" fill={SERIES} stroke="#fff" strokeWidth="2" />
            </g>
          )}
        </svg>
        {h && (
          <div className="chart-tip" style={{ left: `${(x(hover) / W) * 100}%`,
            transform: x(hover) > W * 0.85 ? "translateX(-100%)" : x(hover) < W * 0.15 ? "none" : "translateX(-50%)" }}>
            <strong>{Math.round(h.units * 10) / 10}</strong> {h.kind === "sold" ? "sold" : "expected"}
            <span>{shortDate(h.day)}</span>
          </div>
        )}
      </div>
      <details className="chart-table">
        <summary>Show as table</summary>
        <table className="table">
          <thead><tr><th>Day</th><th>Units</th><th /></tr></thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.day}><td>{shortDate(p.day)}</td><td>{Math.round(p.units * 10) / 10}</td><td className="muted">{p.kind}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
