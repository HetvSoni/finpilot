import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Copy, Lightbulb, Pencil, PiggyBank, Plus, Trash2 } from "lucide-react";
import * as React from "react";

import { BudgetHistoryChart } from "@/charts";
import { CategoryIcon, ConfirmDialog, EmptyState, ErrorState, LoadingGrid, PageHeader, StatCard, StatusBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, Progress } from "@/components/ui/overlays";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { useCategories, useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { BudgetDetail } from "@/types";
import { cn } from "@/utils/cn";
import { money, monthLabel, percent } from "@/utils/format";

const SUGGESTED: Record<string, number> = {
  Housing: 1500, Groceries: 450, Transportation: 250, Shopping: 200, Entertainment: 150, Utilities: 200, Subscriptions: 50, Dining: 150, Other: 100,
};

function BudgetEditor({ open, onOpenChange, year, month, budget }: {
  open: boolean; onOpenChange: (o: boolean) => void; year: number; month: number; budget: BudgetDetail | null;
}) {
  const { data: categories = [] } = useCategories();
  const expenseCats = categories.filter((c) => c.type === "expense");
  const [limits, setLimits] = React.useState<Record<number, string>>({});
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!open) return;
    setError(null);
    const init: Record<number, string> = {};
    if (budget) budget.items.forEach((i) => (init[i.category_id] = String(i.limit)));
    else expenseCats.forEach((c) => { if (SUGGESTED[c.name]) init[c.id] = String(SUGGESTED[c.name]); });
    setLimits(init);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, budget, categories.length]);

  const total = Object.values(limits).reduce((s, v) => s + (Number(v) > 0 ? Number(v) : 0), 0);
  const mutation = useFinanceMutation(
    (items: { category_id: number; limit_amount: number }[]) =>
      budget ? api.budgets.update(budget.id, { items }) : api.budgets.create({ year, month, items }),
    { success: budget ? "Budget updated." : "Budget created.", onSuccess: () => onOpenChange(false) },
  );

  const save = () => {
    const items: { category_id: number; limit_amount: number }[] = [];
    for (const [cid, v] of Object.entries(limits)) {
      if (v === "" || v === undefined) continue;
      const n = Number(v);
      if (!Number.isFinite(n) || n < 0) return setError("Limits must be positive numbers.");
      if (Math.round(n * 100) !== n * 100) return setError("Use at most 2 decimal places.");
      if (n > 0) items.push({ category_id: Number(cid), limit_amount: n });
    }
    if (!items.length) return setError("Set a limit for at least one category.");
    setError(null);
    mutation.mutate(items);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{budget ? "Edit" : "Create"} budget · {monthLabel(year, month)}</DialogTitle>
          <DialogDescription>Set a monthly spending limit for each category. Leave a field empty to exclude that category.</DialogDescription>
        </DialogHeader>
        <div className="max-h-[50vh] space-y-2 overflow-y-auto pr-1 scrollbar-thin">
          {expenseCats.map((c) => (
            <div key={c.id} className="flex items-center gap-3">
              <CategoryIcon size="sm" icon={c.icon} color={c.color} />
              <label htmlFor={`lim-${c.id}`} className="flex-1 text-sm">{c.name}</label>
              <div className="relative w-36">
                <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">$</span>
                <Input id={`lim-${c.id}`} type="number" min="0" step="0.01" className="pl-6 text-right" placeholder="—"
                  value={limits[c.id] ?? ""} onChange={(e) => setLimits({ ...limits, [c.id]: e.target.value })} />
              </div>
            </div>
          ))}
        </div>
        <div className="flex items-center justify-between rounded-lg bg-secondary px-3 py-2 text-sm">
          <span className="text-muted-foreground">Total monthly budget</span>
          <span className="tabular font-semibold">{money(total)}</span>
        </div>
        {error && <p className="text-sm font-medium text-destructive" role="alert">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button onClick={save} loading={mutation.isPending}>{budget ? "Save budget" : "Create budget"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function BudgetsPage() {
  const now = new Date();
  const [ym, setYm] = React.useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const [editorOpen, setEditorOpen] = React.useState(false);
  const [deleting, setDeleting] = React.useState(false);
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["budgets", ym], queryFn: () => api.budgets.month(ym.year, ym.month) });
  const budget = data?.budget ?? null;

  const shift = (delta: number) => {
    const d = new Date(ym.year, ym.month - 1 + delta, 1);
    setYm({ year: d.getFullYear(), month: d.getMonth() + 1 });
  };
  const prev = new Date(ym.year, ym.month - 2, 1);
  const copy = useFinanceMutation(() => api.budgets.copy({ from_year: prev.getFullYear(), from_month: prev.getMonth() + 1, to_year: ym.year, to_month: ym.month }), {
    success: `Copied the budget from ${monthLabel(prev.getFullYear(), prev.getMonth() + 1)}.`,
  });
  const remove = useFinanceMutation(() => api.budgets.remove(budget!.id), { success: "Budget deleted.", onSuccess: () => setDeleting(false) });
  const isCurrent = ym.year === now.getFullYear() && ym.month === now.getMonth() + 1;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Budgets"
        description="Plan how much to spend in each category. Spending is tracked automatically from your expenses."
        actions={
          <div className="flex items-center gap-1 rounded-lg border bg-card p-1 shadow-sm">
            <Button variant="ghost" size="icon-sm" onClick={() => shift(-1)} aria-label="Previous month"><ChevronLeft /></Button>
            <span className="min-w-[132px] text-center text-sm font-medium">{monthLabel(ym.year, ym.month)}</span>
            <Button variant="ghost" size="icon-sm" onClick={() => shift(1)} aria-label="Next month"><ChevronRight /></Button>
          </div>
        }
      />
      {isLoading ? <LoadingGrid cards={4} rows={1} /> : error ? <ErrorState error={error} onRetry={refetch} /> : data && (
        <div className="space-y-6">
          {!budget ? (
            <EmptyState icon={PiggyBank} title={`No budget for ${monthLabel(ym.year, ym.month)}`}
              description="Create a budget with limits per category. FinPilot then compares it with your actual spending and warns you before you overspend."
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Button onClick={() => setEditorOpen(true)}><Plus /> Create budget</Button>
                  {data.previous_exists && <Button variant="outline" loading={copy.isPending} onClick={() => copy.mutate(undefined)}><Copy /> Copy last month's budget</Button>}
                </div>
              } />
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <StatCard label="Total budget" value={money(budget.totals.limit)} hint={`${budget.items.length} categories`} />
                <StatCard label="Spent so far" value={money(budget.totals.spent)}
                  tone={budget.totals.status === "exceeded" ? "negative" : budget.totals.status === "warning" ? "warning" : "positive"}
                  hint={<>{percent(budget.totals.percent_used)} used{isCurrent && ` · ${budget.month_progress_percent.toFixed(0)}% of month gone`}</>}>
                  <Progress className="mt-3 h-1.5" value={budget.totals.percent_used} label="Total budget used"
                    indicatorClassName={budget.totals.status === "exceeded" ? "bg-negative" : budget.totals.status === "warning" ? "bg-warning" : "bg-positive"} />
                </StatCard>
                <StatCard label={budget.totals.remaining >= 0 ? "Remaining" : "Over budget"} value={money(Math.abs(budget.totals.remaining))}
                  tone={budget.totals.remaining >= 0 ? "positive" : "negative"} hint={`${budget.counts.healthy} on track · ${budget.counts.warning} near limit · ${budget.counts.exceeded} over`} />
                <StatCard label="Income this month" value={money(budget.totals.income)}
                  hint={budget.totals.income > 0 ? <>{money(budget.totals.unallocated_income, { sign: true })} after budgeted spending</> : "No income recorded for this month"} />
              </div>

              <div className="grid gap-6 xl:grid-cols-3">
                <Card className="xl:col-span-2">
                  <CardHeader className="flex-row items-start justify-between gap-3">
                    <div>
                      <CardTitle>Category budgets</CardTitle>
                      <CardDescription>Green: under {budget.warning_threshold}% · Amber: {budget.warning_threshold}–100% · Red: over budget</CardDescription>
                    </div>
                    <div className="flex gap-1">
                      <Button variant="outline" size="sm" onClick={() => setEditorOpen(true)}><Pencil /> Edit</Button>
                      <Button variant="ghost" size="icon-sm" onClick={() => setDeleting(true)} aria-label="Delete budget"><Trash2 /></Button>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-1">
                    {budget.items.map((i) => (
                      <div key={i.id} className="flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-accent/40">
                        <CategoryIcon icon={i.icon} color={i.color} />
                        <div className="min-w-0 flex-1">
                          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                            <span className="flex items-center gap-2 text-sm font-medium">{i.category} <StatusBadge status={i.status} /></span>
                            <span className="tabular text-sm text-muted-foreground"><span className="font-medium text-foreground">{money(i.spent)}</span> of {money(i.limit)}</span>
                          </div>
                          <Progress value={i.percent_used} label={`${i.category} budget used`}
                            indicatorClassName={i.status === "exceeded" ? "bg-negative" : i.status === "warning" ? "bg-warning" : "bg-positive"} />
                          <p className={cn("mt-1 text-xs", i.remaining < 0 ? "text-negative" : "text-muted-foreground")}>
                            {i.remaining >= 0 ? `${money(i.remaining)} remaining · ${percent(i.percent_used)} used` : `${money(-i.remaining)} over budget · ${percent(i.percent_used)} used`}
                          </p>
                        </div>
                      </div>
                    ))}
                    {budget.unbudgeted.length > 0 && (
                      <div className="mt-3 rounded-lg border border-dashed p-3">
                        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Spending outside your budget</p>
                        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
                          {budget.unbudgeted.map((u) => <span key={u.category}>{u.category} <span className="tabular font-medium">{money(u.spent)}</span></span>)}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
                <div className="space-y-6">
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2"><Lightbulb className="h-4 w-4 text-warning" /> Savings suggestions</CardTitle>
                      <CardDescription>Based on your last 3 complete months</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {data.suggestions.length ? data.suggestions.slice(0, 4).map((s) => (
                        <div key={s.category} className="rounded-lg bg-secondary/60 p-3">
                          <p className="text-sm font-medium">{s.category}: save ~{money(s.annual_savings, { whole: true })}/year</p>
                          <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{s.message}</p>
                        </div>
                      )) : <p className="text-sm text-muted-foreground">Not enough discretionary spending history for suggestions yet.</p>}
                      <p className="text-xs text-muted-foreground">Estimates only — the choice of where to cut back is yours.</p>
                    </CardContent>
                  </Card>
                </div>
              </div>
            </>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Monthly comparison</CardTitle>
              <CardDescription>Budgeted vs. actual spending over the last 6 months</CardDescription>
            </CardHeader>
            <CardContent><BudgetHistoryChart data={data.history} /></CardContent>
          </Card>
        </div>
      )}
      <BudgetEditor open={editorOpen} onOpenChange={setEditorOpen} year={ym.year} month={ym.month} budget={budget} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title="Delete this budget?" description="Your transactions are not affected — only the limits for this month are removed."
        loading={remove.isPending} onConfirm={() => remove.mutate(undefined)} />
    </div>
  );
}
