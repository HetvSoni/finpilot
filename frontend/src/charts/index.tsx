/**
 * Recharts components built on one shared spec: single y-axis, recessive grid,
 * thin marks with 4px rounded data-ends, 2px lines, a hover tooltip on every chart,
 * a legend whenever there are 2+ series, and categorical colours from the
 * validated palette (identity), never reused for status.
 */
import * as React from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip,
  XAxis, YAxis, type TooltipProps,
} from "recharts";

import type { CategoryAmount, SeriesPoint } from "@/types";
import { cn } from "@/utils/cn";
import { money, moneyCompact } from "@/utils/format";

export const PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const COLORS = { income: "#257de0", expense: "#f47230", neutral: "#9aa3b2", grid: "#e7eaf0", axis: "#7b8494" };

const axisProps = {
  tick: { fill: COLORS.axis, fontSize: 12 },
  tickLine: false,
  axisLine: false,
} as const;

type Row = { name: string; value: number; color: string; dashed?: boolean };

function TooltipBox({ title, rows, footer }: { title: React.ReactNode; rows: Row[]; footer?: React.ReactNode }) {
  return (
    <div className="min-w-[160px] rounded-lg border bg-card px-3 py-2 text-xs shadow-lift">
      <p className="mb-1.5 font-medium text-foreground">{title}</p>
      <div className="space-y-1">
        {rows.map((r) => (
          <div key={r.name} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span className="inline-block h-2 w-2 rounded-sm" style={{ background: r.color }} />
              {r.name}
            </span>
            <span className="tabular font-medium text-foreground">{money(r.value)}</span>
          </div>
        ))}
      </div>
      {footer && <div className="mt-1.5 border-t pt-1.5 text-muted-foreground">{footer}</div>}
    </div>
  );
}

export function Legend({ items, className }: { items: { label: string; color: string; dashed?: boolean }[]; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground", className)}>
      {items.map((i) => (
        <span key={i.label} className="flex items-center gap-1.5">
          {i.dashed ? (
            <span className="inline-block h-0 w-3.5 border-t-2 border-dashed" style={{ borderColor: i.color }} />
          ) : (
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color }} />
          )}
          {i.label}
        </span>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ Income vs expenses */
export function IncomeExpenseChart({ data, height = 260 }: { data: SeriesPoint[]; height?: number }) {
  const IETooltip = ({ active, payload, label }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload as SeriesPoint;
    return (
      <TooltipBox
        title={label}
        rows={[{ name: "Income", value: p.income, color: COLORS.income }, { name: "Expenses", value: p.expenses, color: COLORS.expense }]}
        footer={<span>Net <span className={cn("font-medium", p.net >= 0 ? "text-positive" : "text-negative")}>{money(p.net, { sign: true })}</span></span>}
      />
    );
  };
  return (
    <div>
      <Legend className="mb-3" items={[{ label: "Income", color: COLORS.income }, { label: "Expenses", color: COLORS.expense }]} />
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} barGap={2} barCategoryGap="28%" margin={{ top: 4, right: 4, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLORS.grid} />
          <XAxis dataKey="label" {...axisProps} />
          <YAxis {...axisProps} width={56} tickFormatter={(v) => moneyCompact(v)} />
          <Tooltip content={<IETooltip />} cursor={{ fill: "rgba(15,27,61,0.04)" }} />
          <Bar dataKey="income" name="Income" fill={COLORS.income} radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Bar dataKey="expenses" name="Expenses" fill={COLORS.expense} radius={[4, 4, 0, 0]} maxBarSize={28} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------------ Cumulative spending this month vs last */
export function SpendingTrendChart({ data, height = 260 }: { data: { day: number; current?: number; previous?: number }[]; height?: number }) {
  const TrendTooltip = ({ active, payload, label }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload as { current?: number; previous?: number };
    const rows: Row[] = [];
    if (p.current !== undefined) rows.push({ name: "This month", value: p.current, color: COLORS.income });
    if (p.previous !== undefined) rows.push({ name: "Last month", value: p.previous, color: COLORS.neutral });
    return <TooltipBox title={`Day ${label}`} rows={rows} />;
  };
  return (
    <div>
      <Legend className="mb-3" items={[{ label: "This month", color: COLORS.income }, { label: "Last month", color: COLORS.neutral, dashed: true }]} />
      <ResponsiveContainer width="100%" height={height}>
        <AreaChart data={data} margin={{ top: 4, right: 8, left: -8, bottom: 0 }}>
          <defs>
            <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={COLORS.income} stopOpacity={0.16} />
              <stop offset="100%" stopColor={COLORS.income} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={COLORS.grid} />
          <XAxis dataKey="day" {...axisProps} interval="preserveStartEnd" minTickGap={18} />
          <YAxis {...axisProps} width={56} tickFormatter={(v) => moneyCompact(v)} />
          <Tooltip content={<TrendTooltip />} cursor={{ stroke: COLORS.axis, strokeDasharray: "3 3" }} />
          <Area type="monotone" dataKey="previous" stroke={COLORS.neutral} strokeWidth={2} strokeDasharray="5 4" fill="none" dot={false} activeDot={{ r: 4 }} />
          <Area type="monotone" dataKey="current" stroke={COLORS.income} strokeWidth={2} fill="url(#trendFill)" dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} connectNulls={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------------ Category donut (max 7 slices + "Everything else") */
export function foldCategories(items: CategoryAmount[], max = 7): (CategoryAmount & { fill: string })[] {
  const sorted = [...items].sort((a, b) => b.amount - a.amount);
  const head = sorted.slice(0, max).map((c, i) => ({ ...c, fill: PALETTE[i] }));
  const tail = sorted.slice(max);
  if (tail.length) {
    const amount = tail.reduce((s, c) => s + c.amount, 0);
    const percent = tail.reduce((s, c) => s + c.percent, 0);
    head.push({ category_id: null, name: `Everything else (${tail.length})`, color: COLORS.neutral, icon: "circle", amount, count: 0, percent, fill: COLORS.neutral });
  }
  return head;
}

export function CategoryDonut({ data, height = 220 }: { data: CategoryAmount[]; height?: number }) {
  const folded = foldCategories(data);
  const total = folded.reduce((s, c) => s + c.amount, 0);
  const [active, setActive] = React.useState<number | null>(null);
  const shown = active !== null ? folded[active] : null;
  return (
    <div className="grid items-center gap-4 sm:grid-cols-[minmax(0,220px)_1fr]">
      <div className="relative mx-auto w-full max-w-[220px]" style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={folded}
              dataKey="amount"
              nameKey="name"
              innerRadius="64%"
              outerRadius="96%"
              paddingAngle={1.2}
              stroke="#fff"
              strokeWidth={2}
              onMouseEnter={(_, i) => setActive(i)}
              onMouseLeave={() => setActive(null)}
              isAnimationActive={false}
            >
              {folded.map((c, i) => (
                <Cell key={c.name} fill={c.fill} opacity={active === null || active === i ? 1 : 0.35} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="text-xs text-muted-foreground">{shown ? shown.name : "Total spent"}</p>
            <p className="tabular text-lg font-semibold">{money(shown ? shown.amount : total, { whole: true })}</p>
            {shown && <p className="text-xs text-muted-foreground">{shown.percent.toFixed(0)}%</p>}
          </div>
        </div>
      </div>
      <ul className="space-y-1.5 text-sm" aria-label="Spending by category">
        {folded.map((c, i) => (
          <li
            key={c.name}
            className={cn("flex items-center justify-between gap-3 rounded-md px-2 py-1 transition-colors", active === i && "bg-accent")}
            onMouseEnter={() => setActive(i)}
            onMouseLeave={() => setActive(null)}
          >
            <span className="flex min-w-0 items-center gap-2">
              <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: c.fill }} />
              <span className="truncate">{c.name}</span>
            </span>
            <span className="tabular shrink-0 text-muted-foreground">
              <span className="font-medium text-foreground">{money(c.amount, { whole: c.amount >= 100 })}</span> · {c.percent.toFixed(0)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ------------------------------------------------------------------ Budget planned vs actual */
export function BudgetHistoryChart({ data, height = 240 }: { data: { label: string; planned: number; actual: number; has_budget: boolean }[]; height?: number }) {
  const BTooltip = ({ active, payload, label }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload as { planned: number; actual: number; has_budget: boolean };
    const diff = p.planned - p.actual;
    return (
      <TooltipBox
        title={label}
        rows={[{ name: "Budgeted", value: p.planned, color: COLORS.neutral }, { name: "Spent", value: p.actual, color: COLORS.income }]}
        footer={p.has_budget ? (diff >= 0 ? `${money(diff)} under budget` : `${money(-diff)} over budget`) : "No budget this month"}
      />
    );
  };
  return (
    <div>
      <Legend className="mb-3" items={[{ label: "Budgeted", color: COLORS.neutral }, { label: "Spent (budgeted categories)", color: COLORS.income }]} />
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} barGap={2} barCategoryGap="30%" margin={{ top: 4, right: 4, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLORS.grid} />
          <XAxis dataKey="label" {...axisProps} />
          <YAxis {...axisProps} width={56} tickFormatter={(v) => moneyCompact(v)} />
          <Tooltip content={<BTooltip />} cursor={{ fill: "rgba(15,27,61,0.04)" }} />
          <Bar dataKey="planned" fill={COLORS.neutral} radius={[4, 4, 0, 0]} maxBarSize={26} />
          <Bar dataKey="actual" fill={COLORS.income} radius={[4, 4, 0, 0]} maxBarSize={26} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------------ Debt payoff timelines */
export function DebtTimelineChart({ series, height = 260 }: {
  series: { key: string; label: string; color: string; dashed?: boolean; points: { month: number; label: string; balance: number }[] }[];
  height?: number;
}) {
  const byMonth = new Map<number, Record<string, number | string>>();
  series.forEach((s) =>
    s.points.forEach((p) => {
      const row = byMonth.get(p.month) ?? { month: p.month, label: p.label };
      row[s.key] = p.balance;
      byMonth.set(p.month, row);
    }),
  );
  const data = [...byMonth.values()].sort((a, b) => Number(a.month) - Number(b.month));
  const DTooltip = ({ active, payload }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const row = payload[0].payload as Record<string, number | string>;
    return (
      <TooltipBox
        title={String(row.label)}
        rows={series.filter((s) => row[s.key] !== undefined).map((s) => ({ name: s.label, value: Number(row[s.key]), color: s.color }))}
      />
    );
  };
  return (
    <div>
      <Legend className="mb-3" items={series.map((s) => ({ label: s.label, color: s.color, dashed: s.dashed }))} />
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 4, right: 8, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={COLORS.grid} />
          <XAxis dataKey="label" {...axisProps} minTickGap={24} />
          <YAxis {...axisProps} width={56} tickFormatter={(v) => moneyCompact(v)} />
          <Tooltip content={<DTooltip />} cursor={{ stroke: COLORS.axis, strokeDasharray: "3 3" }} />
          {series.map((s) => (
            <Line key={s.key} type="monotone" dataKey={s.key} stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? "5 4" : undefined} dot={false} activeDot={{ r: 4 }} connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
