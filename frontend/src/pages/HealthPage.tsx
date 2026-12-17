import { useQuery } from "@tanstack/react-query";
import { HeartPulse, Info, Lightbulb } from "lucide-react";

import { ErrorState, LoadingGrid, PageHeader, StatusBadge } from "@/components/common";
import { Progress } from "@/components/ui/overlays";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";
import { money } from "@/utils/format";

function ScoreRing({ score }: { score: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const color = score >= 80 ? "hsl(var(--positive))" : score >= 65 ? "#257de0" : score >= 45 ? "hsl(var(--warning))" : "hsl(var(--negative))";
  return (
    <svg viewBox="0 0 120 120" className="h-36 w-36" role="img" aria-label={`Score ${score} out of 100`}>
      <circle cx="60" cy="60" r={r} fill="none" stroke="hsl(var(--secondary))" strokeWidth="10" />
      <circle cx="60" cy="60" r={r} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
        strokeDasharray={`${(score / 100) * c} ${c}`} transform="rotate(-90 60 60)" style={{ transition: "stroke-dasharray .6s ease" }} />
      <text x="60" y="58" textAnchor="middle" className="fill-foreground" style={{ fontSize: 30, fontWeight: 600 }}>{score}</text>
      <text x="60" y="78" textAnchor="middle" className="fill-muted-foreground" style={{ fontSize: 11 }}>out of 100</text>
    </svg>
  );
}

export default function HealthPage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["health"], queryFn: api.health });
  return (
    <div className="animate-fade-in">
      <PageHeader title="Financial Health" description="A plain-language check-up built from your accounts, spending, debts, budgets and goals." />
      {isLoading ? <LoadingGrid cards={4} rows={1} /> : error ? <ErrorState error={error} onRetry={refetch} /> : data && (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="flex flex-col items-center p-6 text-center">
              <div className="flex items-center gap-2">
                <p className="font-semibold">FinPilot health score</p>
                <Badge variant="warning">Illustrative</Badge>
              </div>
              {data.score !== null ? (
                <>
                  <ScoreRing score={data.score} />
                  <p className="text-lg font-semibold">{data.band}</p>
                </>
              ) : (
                <div className="py-8">
                  <HeartPulse className="mx-auto h-10 w-10 text-muted-foreground" />
                  <p className="mt-3 text-sm text-muted-foreground">Record at least one complete month of income and expenses to calculate a score.</p>
                </div>
              )}
              <p className="mt-3 text-xs leading-relaxed text-muted-foreground">{data.disclaimer}</p>
            </Card>
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Score breakdown</CardTitle>
                <CardDescription>Based on your last {data.basis.months_analyzed} complete month(s). Components without data are left out.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.components.map((c) => {
                  const rule = data.formula.find((f) => f.component === c.component)?.rule;
                  return (
                    <div key={c.component}>
                      <div className="mb-1 flex items-center justify-between text-sm">
                        <span className="font-medium">{c.component}</span>
                        <span className="tabular text-muted-foreground">{c.available ? `${c.points} / ${c.max_points}` : "No data"}</span>
                      </div>
                      <Progress value={c.available && c.points !== null ? (c.points / c.max_points) * 100 : 0} label={c.component} className="h-1.5" indicatorClassName="bg-[#257de0]" />
                      <p className="mt-1 text-xs text-muted-foreground">{rule}</p>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.metrics.map((m) => (
              <Card key={m.key} className="p-5">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-[13px] font-medium text-muted-foreground">{m.label}</p>
                  <StatusBadge status={m.status} />
                </div>
                <p className="tabular mt-1.5 text-2xl font-semibold tracking-tight">{m.display}</p>
                <p className="mt-1 text-xs text-muted-foreground">{m.detail}</p>
                <p className="mt-3 flex gap-1.5 border-t pt-3 text-xs leading-relaxed text-muted-foreground">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {m.explanation}
                </p>
              </Card>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle className="flex items-center gap-2"><Lightbulb className="h-4 w-4 text-warning" /> Suggestions</CardTitle><CardDescription>Ideas based on your numbers — the decisions are yours</CardDescription></CardHeader>
              <CardContent>
                {data.tips.length ? (
                  <ul className="space-y-2 text-sm">{data.tips.map((t) => <li key={t} className="rounded-lg bg-secondary/60 px-3 py-2">{t}</li>)}</ul>
                ) : <p className="text-sm text-muted-foreground">Everything looks healthy. Keep it up!</p>}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>The numbers behind it</CardTitle><CardDescription>Monthly averages exclude the current, unfinished month</CardDescription></CardHeader>
              <CardContent>
                <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
                  {[
                    ["Average monthly income", data.basis.average_income],
                    ["Average monthly expenses", data.basis.average_expenses],
                    ["Cash in bank accounts", data.basis.cash],
                    ["Total debt", data.basis.total_debt],
                    ["Monthly debt payments", data.basis.monthly_debt_payments],
                    ["Net worth (cash − debt)", data.basis.net_worth],
                  ].map(([k, v]) => (
                    <div key={k as string}><dt className="text-xs text-muted-foreground">{k}</dt><dd className={cn("tabular font-medium", Number(v) < 0 && "text-negative")}>{money(Number(v))}</dd></div>
                  ))}
                </dl>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
