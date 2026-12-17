import { useEffect, useMemo, useRef, useState } from "react";
import { day } from "../lib/format";

// Gráfico de barras de uma série (contagens por dia). Barras finas com topo arredondado de 4px ancoradas
// na base, 2px de folga entre barras, grade discreta, dica ao passar o mouse e uma visão em tabela.

interface Point {
  label: string;
  value: number;
}

function niceMax(value: number): number {
  if (value <= 4) return 4;
  const power = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 2.5, 5, 10]) {
    if (step * power >= value) return step * power;
  }
  return 10 * power;
}

function shortDay(value: string): string {
  const [, month, dayOfMonth] = value.split("-");
  return dayOfMonth && month ? `${dayOfMonth}/${month}` : value;
}

function barPath(x: number, y: number, width: number, height: number, radius: number): string {
  if (height <= 0) return "";
  const r = Math.min(radius, width / 2, height);
  return `M${x},${y + height}V${y + r}Q${x},${y} ${x + r},${y}H${x + width - r}Q${x + width},${y} ${x + width},${y + r}V${y + height}Z`;
}

function useWidth<T extends HTMLElement>(fallback: number) {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(200, Math.round(entry.contentRect.width))));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

export function DailyBars({ data, series = "var(--series-1)", unit, title, height = 210 }: { data: Point[]; series?: string; unit: string; title: string; height?: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const [box, width] = useWidth<HTMLDivElement>(480);
  const left = 30;
  const bottom = 22;
  const top = 8;
  const max = useMemo(() => niceMax(Math.max(0, ...data.map((point) => point.value))), [data]);
  const plotWidth = width - left;
  const plotHeight = height - bottom - top;
  const slot = plotWidth / Math.max(1, data.length);
  const barWidth = Math.max(3, slot - 2);
  const ticks = [0, max / 2, max];
  const total = data.reduce((sum, point) => sum + point.value, 0);
  const labelEvery = Math.max(1, Math.ceil(data.length / Math.max(2, Math.floor(plotWidth / 56))));

  return (
    <div className="viz-root" ref={box}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <div>
          <div className="text-sm font-medium text-slate-500">{title}</div>
          <div className="text-2xl font-semibold tabular-nums tracking-tight text-slate-900">
            {total} <span className="text-sm font-normal text-slate-400">{unit} em {data.length} dias</span>
          </div>
        </div>
        <button onClick={() => setTable(!table)} className="text-xs font-medium text-indigo-600 hover:underline">
          {table ? "Ver gráfico" : "Ver tabela"}
        </button>
      </div>
      {table ? (
        <div className="scrollbar-thin max-h-56 overflow-y-auto rounded-xl ring-1 ring-slate-100">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-slate-50 text-xs text-slate-500">
              <tr>
                <th className="px-3 py-1.5 text-left font-medium">Dia</th>
                <th className="px-3 py-1.5 text-right font-medium">{unit}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...data].reverse().map((point) => (
                <tr key={point.label}>
                  <td className="px-3 py-1.5 text-slate-600">{day(point.label)}</td>
                  <td className="px-3 py-1.5 text-right tabular-nums text-slate-900">{point.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="relative">
          <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="block" role="img" aria-label={`${title}: ${total} ${unit}`}>
            {ticks.map((tick) => {
              const y = top + plotHeight - (tick / max) * plotHeight;
              return (
                <g key={tick}>
                  <line x1={left} x2={width} y1={y} y2={y} stroke="var(--grid)" strokeWidth={1} />
                  <text x={left - 8} y={y + 4} textAnchor="end" fontSize={11} fill="var(--text-secondary)" className="tabular-nums">
                    {Number.isInteger(tick) ? tick : tick.toFixed(1)}
                  </text>
                </g>
              );
            })}
            {data.map((point, index) => {
              const x = left + index * slot + 1;
              const barHeight = (point.value / max) * plotHeight;
              const y = top + plotHeight - barHeight;
              return (
                <g key={point.label}>
                  <path d={barPath(x, y, barWidth, barHeight, 4)} fill={series} opacity={hover === null || hover === index ? 1 : 0.45} />
                  {index % labelEvery === 0 && (
                    <text x={x + barWidth / 2} y={height - 6} textAnchor="middle" fontSize={11} fill="var(--text-secondary)" className="tabular-nums">
                      {shortDay(point.label)}
                    </text>
                  )}
                  <rect x={left + index * slot} y={top} width={slot} height={plotHeight} fill="transparent" onMouseEnter={() => setHover(index)} onMouseLeave={() => setHover(null)} />
                </g>
              );
            })}
          </svg>
          {hover !== null && data[hover] && (
            <div
              className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs text-white shadow-lg"
              style={{ left: `${((left + hover * slot + slot / 2) / width) * 100}%` }}
            >
              <div className="text-slate-300">{day(data[hover].label)}</div>
              <div className="font-semibold tabular-nums">
                {data[hover].value} {unit}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function BarList({ items, emptyText }: { items: { label: string; value: number }[]; emptyText: string }) {
  const max = Math.max(1, ...items.map((item) => item.value));
  if (!items.length) return <p className="py-6 text-center text-sm text-slate-400">{emptyText}</p>;
  return (
    <ul className="space-y-2.5">
      {items.map((item) => (
        <li key={item.label} className="group">
          <div className="mb-1 flex items-center justify-between text-sm">
            <span className="text-slate-700">{item.label}</span>
            <span className="tabular-nums text-slate-500">{item.value}</span>
          </div>
          <div className="h-2 rounded-full bg-slate-100">
            <div className="h-2 rounded-full bg-[#257de0] transition-all" style={{ width: `${Math.max(3, (item.value / max) * 100)}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
