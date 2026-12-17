import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, CalendarClock, CheckCircle2, CreditCard, Info, Landmark,
  Lightbulb, PiggyBank, Plus, Wallet, XCircle,
} from "lucide-react";
import * as React from "react";
import { Link } from "react-router-dom";

import { CategoryDonut, IncomeExpenseChart, SpendingTrendChart } from "@/charts";
import { CategoryIcon, Change, DemoNote, EmptyState, ErrorState, LoadingGrid, PageHeader, StatCard, StatusBadge, TxAmount } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Progress, Tabs, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/services/api";
import type { Dashboard, Insight } from "@/types";
import { cn } from "@/utils/cn";
import { formatDate, money, percent, relativeDays } from "@/utils/format";

type Period = "month" | "quarter" | "year";

function SectionLink({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <Link to={to} className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
      {children} <ArrowRight className="h-3.5 w-3.5" />
    </Link>
  );
}

export function InsightRow({ i }: { i: Pick<Insight, "title" | "message" | "severity" | "link"> }) {
  const map = {
    critical: { I: XCircle, cls: "text-negative bg-negative-soft" },
    warning: { I: AlertTriangle, cls: "text-warning bg-warning-soft" },
    info: { I: Info, cls: "text-primary bg-primary/10" },
    success: { I: CheckCircle2, cls: "text-positive bg-positive-soft" },
  }[i.severity];
  const body = (
    <div className="flex gap-3 rounded-lg p-2 transition-colors hover:bg-accent/60">
      <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-lg", map.cls)}>
        <map.I className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <p className="text-sm font-medium leading-snug">{i.title}</p>
        <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{i.message}</p>
      </div>
    </div>
  );
  return i.link ? <Link to={i.link.split("#")[0]}>{body}</Link> : body;
}

function Summary({ d }: { d: Dashboard }) {
  const s = d.summary;
  const periodWord = { month: "this month", quarter: "this quarter", year: "this year" }[d.period.kind];
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard label="Total balance" value={money(s.total_balance)} icon={Wallet}
        hint={<>Checking {money(s.checking, { whole: true })} · Savings {money(s.savings_balance, { whole: true })}</>} />
      <StatCard label={`Income ${periodWord}`} value={money(s.income)} icon={ArrowUpRight} tone="positive"
        hint={<Change value={s.income_change} suffix={d.period.compare_label} />} />
      <StatCard label={`Expenses ${periodWord}`} value={money(s.expenses)} icon={ArrowDownRight} tone="negative"
        hint={<Change value={s.expenses_change} invert suffix={d.period.compare_label} />} />
      <StatCard label={`Net savings ${periodWord}`} value={money(s.net_savings, { sign: true })} icon={PiggyBank}
        tone={s.net_savings >= 0 ? "positive" : "negative"}
        hint={s.savings_rate !== null ? <>Savings rate <span className="font-medium text-foreground">{percent(s.savings_rate, 1)}</span> of income</> : "No income recorded yet"} />
      <StatCard label="Outstanding debt" value={money(s.total_debt)} icon={Landmark} tone="warning"
        hint={<>Loans {money(s.loan_debt, { whole: true })} · Cards {money(s.credit_card_balance, { whole: true })}</>} />
      <StatCard label="Credit card balances" value={money(s.credit_card_balance)} icon={CreditCard}
        hint={s.credit_utilization !== null ? <>Utilization <span className="font-medium text-foreground">{percent(s.credit_utilization, 1)}</span> of {money(s.credit_limit, { whole: true })} limit</> : "No credit cards added"} />
      <StatCard label="Monthly budget used" value={d.budget ? percent(d.budget.totals.percent_used) : "—"} icon={PiggyBank}
        tone={!d.budget ? "neutral" : d.budget.totals.status === "exceeded" ? "negative" : d.budget.totals.status === "warning" ? "warning" : "positive"}
        hint={d.budget ? <>{money(d.budget.totals.spent, { whole: true })} of {money(d.budget.totals.limit, { whole: true })} · {d.budget.month_progress_percent.toFixed(0)}% of month gone</> : <Link className="text-primary hover:underline" to="/budgets">Create a budget</Link>}>
        {d.budget && <Progress className="mt-3 h-1.5" value={d.budget.totals.percent_used} label="Budget used"
          indicatorClassName={d.budget.totals.status === "exceeded" ? "bg-negative" : d.budget.totals.status === "warning" ? "bg-warning" : "bg-positive"} />}
      </StatCard>
      <StatCard label="Savings goal progress" value={d.goals.count ? percent(d.goals.progress_percent) : "—"} icon={PiggyBank} tone="positive"
        hint={d.goals.count ? <>{money(d.goals.saved, { whole: true })} saved of {money(d.goals.target, { whole: true })}</> : <Link className="text-primary hover:underline" to="/goals">Set a savings goal</Link>}>
        {d.goals.count > 0 && <Progress className="mt-3 h-1.5" value={d.goals.progress_percent} label="Goal progress" indicatorClassName="bg-positive" />}
      </StatCard>
    </div>
  );
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [period, setPeriod] = React.useState<Period>("month");
  const { data: d, isLoading, error, refetch } = useQuery({ queryKey: ["dashboard", period], queryFn: () => api.dashboard(period) });

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <div className="animate-fade-in">
      <PageHeader
        title={`${greeting}, ${user?.full_name.split(" ")[0] ?? ""}`}
        description={d ? <>Here's your financial overview for <span className="font-medium text-foreground">{d.period.label}</span>.</> : "Your financial overview."}
        actions={
          <Tabs value={period} onValueChange={(v) => setPeriod(v as Period)}>
            <TabsList>
              <TabsTrigger value="month">Month</TabsTrigger>
              <TabsTrigger value="quarter">Quarter</TabsTrigger>
              <TabsTrigger value="year">Year</TabsTrigger>
            </TabsList>
          </Tabs>
        }
      />

      {isLoading ? <LoadingGrid /> : error ? <ErrorState error={error} onRetry={refetch} /> : d && d.is_empty ? (
        <EmptyState
          icon={Wallet}
          title="Let's set up your finances"
          description="Add a bank account (or simulate connecting one), then record income and expenses. Your dashboard fills in automatically."
          action={<div className="flex gap-2"><Button asChild><Link to="/accounts"><Plus /> Add an account</Link></Button><Button variant="outline" asChild><Link to="/transactions">Add a transaction</Link></Button></div>}
        />
      ) : d ? (
        <div className="space-y-6">
          <Summary d={d} />

          <div className="grid gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Income vs. expenses</CardTitle>
                  <CardDescription>{period === "quarter" ? "Last 4 quarters" : period === "year" ? `Each month of ${new Date().getFullYear()}` : "Last 6 months"} · transfers excluded</CardDescription>
                </div>
              </CardHeader>
              <CardContent><IncomeExpenseChart data={d.series} /></CardContent>
            </Card>
            <Card>
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Financial insights</CardTitle>
                  <CardDescription>Generated from your records</CardDescription>
                </div>
                <Lightbulb className="h-4 w-4 text-warning" />
              </CardHeader>
              <CardContent className="space-y-1">
                {d.insights.length ? d.insights.map((i) => <InsightRow key={i.id} i={i} />) : (
                  <p className="py-6 text-center text-sm text-muted-foreground">No alerts right now — everything looks on track.</p>
                )}
                <div className="pt-2"><SectionLink to="/assistant">Ask the assistant</SectionLink></div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Spending breakdown</CardTitle>
                  <CardDescription>By category · {d.period.label}</CardDescription>
                </div>
                <SectionLink to="/budgets">Budgets</SectionLink>
              </CardHeader>
              <CardContent>
                {d.spending_breakdown.length ? <CategoryDonut data={d.spending_breakdown} /> : <p className="py-10 text-center text-sm text-muted-foreground">No expenses recorded in this period.</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Monthly spending trend</CardTitle>
                <CardDescription>Cumulative spending this month vs. last month</CardDescription>
              </CardHeader>
              <CardContent><SpendingTrendChart data={d.spending_trend} /></CardContent>
            </Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Recent transactions</CardTitle>
                  <CardDescription>Latest activity across accounts and cards</CardDescription>
                </div>
                <SectionLink to="/transactions">View all</SectionLink>
              </CardHeader>
              <CardContent className="px-2">
                {d.recent_transactions.length ? (
                  <ul className="divide-y">
                    {d.recent_transactions.map((t) => (
                      <li key={t.id} className="flex items-center gap-3 px-3 py-2.5">
                        <CategoryIcon icon={t.category_icon ?? (t.transfer_group ? "transfer" : null)} color={t.category_color ?? "#64748b"} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium">{t.description}{t.is_pending && <span className="ml-2 text-xs font-normal text-warning">Pending</span>}</p>
                          <p className="truncate text-xs text-muted-foreground">{t.category_name ?? "Transfer"} · {t.account_name ?? t.credit_card_name}</p>
                        </div>
                        <div className="text-right">
                          <TxAmount t={t} className="text-sm" />
                          <p className="text-xs text-muted-foreground">{formatDate(t.date, "short")}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : <p className="py-8 text-center text-sm text-muted-foreground">No transactions yet.</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Upcoming payments</CardTitle>
                  <CardDescription>Next 30 days</CardDescription>
                </div>
                <CalendarClock className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent className="px-2">
                {d.upcoming_payments.length ? (
                  <ul className="divide-y">
                    {d.upcoming_payments.map((p) => (
                      <li key={p.key}>
                        <Link to={p.link.split("#")[0]} className="flex items-center justify-between gap-3 rounded-md px-3 py-2.5 hover:bg-accent/60">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{p.title}</p>
                            <p className={cn("text-xs", p.status === "paid" ? "text-positive" : p.days_until <= 3 ? "text-warning" : "text-muted-foreground")}>
                              {p.status === "paid" ? "Paid this cycle" : `${relativeDays(p.days_until)} · ${formatDate(p.due_date, "short")}`}
                            </p>
                          </div>
                          <span className="tabular text-sm font-medium">{p.amount !== null ? money(p.amount) : "—"}</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : <p className="py-8 text-center text-sm text-muted-foreground">Nothing due in the next 30 days.</p>}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Budget progress</CardTitle>
                  <CardDescription>{d.budget ? `${d.budget.label} · most-used categories` : "No budget for this month"}</CardDescription>
                </div>
                <SectionLink to="/budgets">Manage</SectionLink>
              </CardHeader>
              <CardContent className="space-y-4">
                {d.budget ? d.budget.items.map((b) => (
                  <div key={b.id}>
                    <div className="mb-1.5 flex items-center justify-between gap-2 text-sm">
                      <span className="flex items-center gap-2 font-medium">{b.category} <StatusBadge status={b.status} /></span>
                      <span className="tabular text-muted-foreground"><span className="font-medium text-foreground">{money(b.spent, { whole: true })}</span> / {money(b.limit, { whole: true })}</span>
                    </div>
                    <Progress value={b.percent_used} label={`${b.category} budget`}
                      indicatorClassName={b.status === "exceeded" ? "bg-negative" : b.status === "warning" ? "bg-warning" : "bg-positive"} />
                  </div>
                )) : (
                  <EmptyState icon={PiggyBank} title="No budget yet" description="Set monthly limits per category to track your spending." action={<Button size="sm" asChild><Link to="/budgets">Create budget</Link></Button>} />
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="flex-row items-start justify-between">
                <div>
                  <CardTitle>Savings goals</CardTitle>
                  <CardDescription>{d.goals.count ? `${money(d.goals.saved, { whole: true })} saved toward ${money(d.goals.target, { whole: true })}` : "No goals yet"}</CardDescription>
                </div>
                <SectionLink to="/goals">All goals</SectionLink>
              </CardHeader>
              <CardContent className="space-y-4">
                {d.goals.items.length ? d.goals.items.map((g) => (
                  <div key={g.id}>
                    <div className="mb-1.5 flex items-center justify-between gap-2 text-sm">
                      <span className="flex items-center gap-2 font-medium">{g.name} <StatusBadge status={g.status} /></span>
                      <span className="tabular text-muted-foreground">{percent(g.progress_percent)}</span>
                    </div>
                    <Progress value={g.progress_percent} label={`${g.name} progress`} indicatorClassName="bg-positive" />
                    <p className="mt-1 text-xs text-muted-foreground">{money(g.current_amount, { whole: true })} of {money(g.target_amount, { whole: true })} · needs {money(g.required_monthly, { whole: true })}/mo until {formatDate(g.target_date)}</p>
                  </div>
                )) : (
                  <EmptyState icon={PiggyBank} title="No savings goals" description="Plan for an emergency fund, a car or a vacation." action={<Button size="sm" asChild><Link to="/goals">Add a goal</Link></Button>} />
                )}
              </CardContent>
            </Card>
          </div>
          <DemoNote>All figures are calculated live from the records in your FinPilot database. Demo data is fictional.</DemoNote>
        </div>
      ) : null}
    </div>
  );
}
