import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck, Car, GraduationCap, HandCoins, Home, Info, Landmark, MoreHorizontal, Pencil, Plus, Receipt, Trash2, Wallet } from "lucide-react";
import * as React from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { COLORS, DebtTimelineChart, PALETTE } from "@/charts";
import { ConfirmDialog, EmptyState, ErrorState, Field, LoadingGrid, PageHeader, StatCard } from "@/components/common";
import { amountSchema } from "@/components/forms/TransactionDialogs";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DropdownMenu, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuTrigger, Progress, Switch,
} from "@/components/ui/overlays";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label, NativeSelect, Textarea } from "@/components/ui/primitives";
import { useAccounts, useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { LoanSummary } from "@/types";
import { cn } from "@/utils/cn";
import { formatDate, label, money, todayISO } from "@/utils/format";

const LOAN_ICONS = { student: GraduationCap, car: Car, home: Home, personal: Wallet, other: Landmark };

const loanSchema = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(120),
  loan_type: z.enum(["student", "personal", "car", "home", "other"]),
  lender: z.string().trim().max(120).optional(),
  original_amount: amountSchema,
  current_balance: z.coerce.number().min(0, "Can't be negative.").max(100_000_000),
  interest_rate: z.coerce.number().min(0, "0–100%").max(100, "0–100%"),
  monthly_payment: amountSchema,
  due_day: z.coerce.number().int().min(1, "1–31").max(31, "1–31"),
  start_date: z.string().min(1, "Choose a date."),
  expected_payoff_date: z.string().optional(),
  reminder_enabled: z.boolean(),
  notes: z.string().max(1000).optional(),
}).refine((v) => v.current_balance <= v.original_amount, { message: "Remaining balance can't exceed the original amount.", path: ["current_balance"] });
type LoanForm = z.infer<typeof loanSchema>;

function LoanDialog({ open, onOpenChange, loan }: { open: boolean; onOpenChange: (o: boolean) => void; loan?: LoanSummary | null }) {
  const editing = !!loan;
  const form = useForm<LoanForm>({ resolver: zodResolver(loanSchema) });
  React.useEffect(() => {
    if (open) form.reset(loan ? {
      name: loan.name, loan_type: loan.loan_type, lender: loan.lender ?? "", original_amount: loan.original_amount, current_balance: loan.current_balance,
      interest_rate: loan.interest_rate, monthly_payment: loan.monthly_payment, due_day: loan.due_day, start_date: loan.start_date,
      expected_payoff_date: loan.expected_payoff_date ?? "", reminder_enabled: loan.reminder_enabled, notes: loan.notes ?? "",
    } : {
      name: "", loan_type: "student", lender: "", original_amount: undefined as unknown as number, current_balance: undefined as unknown as number,
      interest_rate: undefined as unknown as number, monthly_payment: undefined as unknown as number, due_day: 1, start_date: todayISO(), expected_payoff_date: "", reminder_enabled: true, notes: "",
    });
  }, [open, loan, form]);
  const mutation = useFinanceMutation((body: Record<string, unknown>) => {
    if (editing) {
      const { current_balance: _cb, ...rest } = body;
      void _cb;
      return api.debts.update(loan!.id, rest);
    }
    return api.debts.create(body);
  }, { success: editing ? "Loan updated." : "Loan added.", onSuccess: () => onOpenChange(false) });
  const e = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit loan" : "Add a loan or debt"}</DialogTitle>
          <DialogDescription>Student, car, home and personal loans. Repayments reduce the balance automatically.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, lender: v.lender || null, expected_payoff_date: v.expected_payoff_date || null, notes: v.notes?.trim() || null }))}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Loan name" htmlFor="ln-name" error={e.name?.message}><Input id="ln-name" placeholder="e.g. Student Loan" aria-invalid={!!e.name} {...form.register("name")} /></Field>
            <Field label="Type" htmlFor="ln-type">
              <NativeSelect id="ln-type" {...form.register("loan_type")}>
                <option value="student">Student loan</option><option value="car">Car loan</option><option value="home">Home loan / mortgage</option>
                <option value="personal">Personal loan</option><option value="other">Other debt</option>
              </NativeSelect>
            </Field>
            <Field label="Original amount" htmlFor="ln-orig" error={e.original_amount?.message}><Input id="ln-orig" type="number" step="0.01" aria-invalid={!!e.original_amount} {...form.register("original_amount")} /></Field>
            <Field label="Remaining balance" htmlFor="ln-bal" error={e.current_balance?.message} hint={editing ? "Updated by recorded repayments." : undefined}>
              <Input id="ln-bal" type="number" step="0.01" disabled={editing} aria-invalid={!!e.current_balance} {...form.register("current_balance")} />
            </Field>
            <Field label="Interest rate (APR %)" htmlFor="ln-rate" error={e.interest_rate?.message}><Input id="ln-rate" type="number" step="0.01" aria-invalid={!!e.interest_rate} {...form.register("interest_rate")} /></Field>
            <Field label="Monthly payment" htmlFor="ln-pay" error={e.monthly_payment?.message}><Input id="ln-pay" type="number" step="0.01" aria-invalid={!!e.monthly_payment} {...form.register("monthly_payment")} /></Field>
            <Field label="Payment due day" htmlFor="ln-due" error={e.due_day?.message}><Input id="ln-due" type="number" min={1} max={31} {...form.register("due_day")} /></Field>
            <Field label="Lender (optional)" htmlFor="ln-lender"><Input id="ln-lender" {...form.register("lender")} /></Field>
            <Field label="Loan start date" htmlFor="ln-start" error={e.start_date?.message}><Input id="ln-start" type="date" {...form.register("start_date")} /></Field>
            <Field label="Expected payoff date (optional)" htmlFor="ln-end"><Input id="ln-end" type="date" {...form.register("expected_payoff_date")} /></Field>
          </div>
          <Field label="Notes (optional)" htmlFor="ln-notes"><Textarea id="ln-notes" rows={2} {...form.register("notes")} /></Field>
          <Controller control={form.control} name="reminder_enabled" render={({ field }) => (
            <div className="flex items-center gap-2"><Switch id="ln-rem" checked={field.value} onCheckedChange={field.onChange} /><Label htmlFor="ln-rem">Remind me before each payment</Label></div>
          )} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>{editing ? "Save changes" : "Add loan"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RepayDialog({ loan, onOpenChange }: { loan: LoanSummary | null; onOpenChange: (o: boolean) => void }) {
  const { data: accounts = [] } = useAccounts();
  const schema = z.object({ amount: amountSchema, date: z.string().min(1), account_id: z.string(), principal_only: z.boolean(), notes: z.string().max(1000).optional() });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  React.useEffect(() => {
    if (loan) form.reset({ amount: Math.min(loan.monthly_payment, loan.current_balance + loan.monthly_interest_now), date: todayISO(), account_id: accounts.find((a) => a.account_type === "checking")?.id.toString() ?? "", principal_only: false, notes: "" });
  }, [loan, accounts, form]);
  const mutation = useFinanceMutation((body: unknown) => api.debts.repay(loan!.id, body), { success: "Repayment recorded. Loan balance updated.", onSuccess: () => onOpenChange(false) });
  const amount = Number(form.watch("amount")) || 0;
  const principalOnly = form.watch("principal_only");
  const interest = loan && !principalOnly ? Math.min(amount, loan.monthly_interest_now) : 0;
  const e = form.formState.errors;
  return (
    <Dialog open={!!loan} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record a repayment · {loan?.name}</DialogTitle>
          <DialogDescription>Log a payment you made. FinPilot doesn't send money to lenders.</DialogDescription>
        </DialogHeader>
        {loan && (
          <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ amount: v.amount, date: v.date, account_id: v.account_id ? Number(v.account_id) : null, principal_only: v.principal_only, notes: v.notes?.trim() || null }))}>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Amount" htmlFor="rp-amt" error={e.amount?.message}><Input id="rp-amt" type="number" step="0.01" aria-invalid={!!e.amount} {...form.register("amount")} /></Field>
              <Field label="Date" htmlFor="rp-date"><Input id="rp-date" type="date" {...form.register("date")} /></Field>
            </div>
            <Field label="Paid from" htmlFor="rp-acct" hint="Choosing an account records a matching 'Debt Payments' expense and lowers that account's balance.">
              <NativeSelect id="rp-acct" {...form.register("account_id")}>
                <option value="">Paid outside FinPilot (no account)</option>
                {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.current_balance, { whole: true })})</option>)}
              </NativeSelect>
            </Field>
            <Controller control={form.control} name="principal_only" render={({ field }) => (
              <div className="flex items-center gap-2"><Switch id="rp-po" checked={field.value} onCheckedChange={field.onChange} /><Label htmlFor="rp-po">Extra payment applied to principal only</Label></div>
            )} />
            <div className="rounded-lg bg-secondary/60 p-3 text-sm">
              <div className="flex justify-between"><span className="text-muted-foreground">Interest this month (balance × {loan.interest_rate}% ÷ 12)</span><span className="tabular">{money(interest)}</span></div>
              <div className="mt-1 flex justify-between font-medium"><span>Reduces principal by</span><span className="tabular">{money(Math.max(0, amount - interest))}</span></div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
              <Button type="submit" loading={mutation.isPending}>Record repayment</Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function RepaymentHistory({ loan }: { loan: LoanSummary }) {
  const { data = [] } = useQuery({ queryKey: ["debts", "repayments", loan.id], queryFn: () => api.debts.repayments(loan.id) });
  const [del, setDel] = React.useState<number | null>(null);
  const remove = useFinanceMutation((id: number) => api.debts.removeRepayment(id), { success: "Repayment deleted. Balances restored.", onSuccess: () => setDel(null) });
  if (!data.length) return <p className="py-4 text-center text-sm text-muted-foreground">No repayments recorded yet.</p>;
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="border-b text-left text-xs uppercase tracking-wide text-muted-foreground"><th className="py-2 font-medium">Date</th><th className="py-2 text-right font-medium">Paid</th><th className="py-2 text-right font-medium">Interest</th><th className="py-2 text-right font-medium">Principal</th><th className="py-2 pl-4 font-medium">From</th><th /></tr></thead>
          <tbody className="divide-y">
            {data.map((r) => (
              <tr key={r.id}>
                <td className="py-2">{formatDate(r.date)}</td>
                <td className="tabular py-2 text-right font-medium">{money(r.amount)}</td>
                <td className="tabular py-2 text-right text-muted-foreground">{money(r.interest_amount)}</td>
                <td className="tabular py-2 text-right text-positive">{money(r.principal_amount)}</td>
                <td className="py-2 pl-4 text-muted-foreground">{r.account_name ?? "—"}</td>
                <td className="py-1 text-right"><Button variant="ghost" size="icon-sm" aria-label="Delete repayment" onClick={() => setDel(r.id)}><Trash2 /></Button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ConfirmDialog open={del !== null} onOpenChange={(o) => !o && setDel(null)} title="Delete this repayment?" description="The loan balance goes back up, and if it was paid from an account, the matching expense is removed." loading={remove.isPending} onConfirm={() => del !== null && remove.mutate(del)} />
    </>
  );
}

function Planner() {
  const [extra, setExtra] = React.useState(100);
  const [debounced, setDebounced] = React.useState(100);
  React.useEffect(() => { const t = setTimeout(() => setDebounced(extra), 300); return () => clearTimeout(t); }, [extra]);
  const { data: plan } = useQuery({ queryKey: ["debts", "plan", debounced], queryFn: () => api.debts.plan(debounced) });
  if (!plan || !plan.debts.length) return null;
  const { minimum, snowball, avalanche } = plan.plans;
  const fmtDate = (d: string | null) => (d ? new Date(d + "T00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" }) : "50+ years");
  const same = snowball.total_interest === avalanche.total_interest;
  const series = [
    { key: "minimum", label: "Minimum payments only", color: COLORS.neutral, dashed: true, points: minimum.timeline },
    { key: "snowball", label: "Snowball", color: PALETTE[1], points: snowball.timeline },
    { key: "avalanche", label: "Avalanche", color: PALETTE[0], points: avalanche.timeline },
  ];
  return (
    <Card>
      <CardHeader className="gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle>Debt repayment planner</CardTitle>
          <CardDescription>Compare the snowball and avalanche methods across your loans and credit cards</CardDescription>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Extra per month</span>
          <div className="relative w-32">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">$</span>
            <Input type="number" min={0} step={25} value={extra} onChange={(e) => setExtra(Math.max(0, Number(e.target.value) || 0))} className="pl-6" aria-label="Extra monthly payment" />
          </div>
        </label>
      </CardHeader>
      <CardContent className="space-y-6">
        <div className="grid gap-3 md:grid-cols-3">
          {([["minimum", minimum, "Minimum payments only"], ["snowball", snowball, "Snowball"], ["avalanche", avalanche, "Avalanche"]] as const).map(([k, p, name]) => (
            <div key={k} className={cn("rounded-lg border p-4", plan.recommendation === k && !same && "border-positive/40 bg-positive-soft/40")}>
              <div className="flex items-center justify-between gap-2">
                <p className="font-medium">{name}</p>
                {plan.recommendation === k && !same && <Badge variant="positive">Least interest</Badge>}
              </div>
              <p className="tabular mt-2 text-xl font-semibold">{fmtDate(p.debt_free_date)}</p>
              <p className="text-xs text-muted-foreground">Debt-free date · {p.months_to_debt_free ?? "—"} months</p>
              <div className="mt-3 space-y-1 text-sm">
                <div className="flex justify-between"><span className="text-muted-foreground">Monthly payment</span><span className="tabular">{money(k === "minimum" ? plan.debts.reduce((s, d) => s + d.minimum_payment, 0) : p.monthly_budget)}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Total interest</span><span className="tabular">{money(p.total_interest)}</span></div>
                {p.interest_saved_vs_minimum !== undefined && <div className="flex justify-between"><span className="text-muted-foreground">Saved vs. minimum</span><span className="tabular text-positive">{money(p.interest_saved_vs_minimum)}</span></div>}
              </div>
              {k !== "minimum" && p.payoff_order.length > 0 && (
                <ol className="mt-3 space-y-0.5 border-t pt-3 text-xs text-muted-foreground">
                  {p.payoff_order.map((o, i) => <li key={o.id}>{i + 1}. {o.name} — paid off {fmtDate(o.date)}</li>)}
                </ol>
              )}
            </div>
          ))}
        </div>
        {same && <p className="rounded-lg bg-secondary/60 px-3 py-2 text-sm text-muted-foreground">For your current debts, snowball and avalanche target the same debt first, so they produce the same plan.</p>}
        <DebtTimelineChart series={series} />
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-lg bg-secondary/50 p-4 text-sm">
            <p className="font-medium">How the methods work</p>
            <p className="mt-1 text-muted-foreground">{plan.explanations?.snowball}</p>
            <p className="mt-2 text-muted-foreground">{plan.explanations?.avalanche}</p>
          </div>
          <div className="rounded-lg bg-secondary/50 p-4 text-sm">
            <p className="flex items-center gap-1.5 font-medium"><Info className="h-4 w-4" /> Assumptions</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground">{plan.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export default function DebtPage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["debts"], queryFn: api.debts.list });
  const [adding, setAdding] = React.useState(false);
  const [editing, setEditing] = React.useState<LoanSummary | null>(null);
  const [repaying, setRepaying] = React.useState<LoanSummary | null>(null);
  const [deleting, setDeleting] = React.useState<LoanSummary | null>(null);
  const [expanded, setExpanded] = React.useState<number | null>(null);
  const remove = useFinanceMutation((id: number) => api.debts.remove(id), { success: "Loan deleted.", onSuccess: () => setDeleting(null) });

  return (
    <div className="animate-fade-in">
      <PageHeader title="Debt" description="Loans and other debts: balances, repayments and your path to being debt-free." actions={<Button onClick={() => setAdding(true)}><Plus /> Add loan</Button>} />
      {isLoading ? <LoadingGrid /> : error ? <ErrorState error={error} onRetry={refetch} /> : data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Total outstanding debt" value={money(data.totals.total_debt)} icon={Landmark} tone="warning" hint={`Loans ${money(data.totals.loan_balance, { whole: true })} · Cards ${money(data.totals.credit_card_balance, { whole: true })}`} />
            <StatCard label="Monthly loan payments" value={money(data.totals.monthly_payments)} icon={Receipt} hint="Required each month" />
            <StatCard label="Paid off so far" value={money(data.totals.paid_off_total)} icon={HandCoins} tone="positive" hint={`${data.totals.progress_percent.toFixed(1)}% of ${money(data.totals.original_total, { whole: true })} borrowed`}>
              <Progress className="mt-3 h-1.5" value={data.totals.progress_percent} label="Loans paid off" indicatorClassName="bg-positive" />
            </StatCard>
            <StatCard label="Loans debt-free by" value={data.totals.loans_debt_free_date ? new Date(data.totals.loans_debt_free_date + "T00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" }) : "—"} icon={CalendarCheck} hint="At current monthly payments" />
          </div>

          {!data.loans.length ? (
            <EmptyState icon={Landmark} title="No loans tracked" description="Add student, car, home or personal loans to track balances and plan repayment." action={<Button onClick={() => setAdding(true)}><Plus /> Add loan</Button>} />
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {data.loans.map((l) => {
                const Icon = LOAN_ICONS[l.loan_type] ?? Landmark;
                return (
                  <Card key={l.id} className="p-5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <span className="grid h-10 w-10 place-items-center rounded-lg bg-warning-soft text-warning"><Icon className="h-5 w-5" /></span>
                        <div><p className="font-medium">{l.name}</p><p className="text-xs text-muted-foreground">{label(l.loan_type)}{l.lender && ` · ${l.lender}`} · {l.interest_rate.toFixed(2)}% APR</p></div>
                      </div>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${l.name}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => setEditing(l)}><Pencil /> Edit loan</DropdownMenuItem>
                          <DropdownMenuItem destructive onSelect={() => setDeleting(l)}><Trash2 /> Delete loan</DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                    <div className="mt-4 flex items-end justify-between gap-3">
                      <div><p className="text-xs text-muted-foreground">Remaining balance</p><p className="tabular text-2xl font-semibold tracking-tight">{money(l.current_balance)}</p></div>
                      <p className="text-right text-xs text-muted-foreground">of {money(l.original_amount, { whole: true })}<br />{l.progress_percent.toFixed(1)}% repaid</p>
                    </div>
                    <Progress className="mt-2" value={l.progress_percent} label={`${l.name} repaid`} indicatorClassName="bg-positive" />
                    <div className="mt-4 grid grid-cols-3 gap-3 text-sm">
                      <div><p className="text-xs text-muted-foreground">Monthly</p><p className="tabular font-medium">{money(l.monthly_payment)}</p></div>
                      <div><p className="text-xs text-muted-foreground">Next due</p><p className="font-medium">{l.next_due_date ? formatDate(l.next_due_date, "short") : "—"}</p></div>
                      <div><p className="text-xs text-muted-foreground">Est. payoff</p><p className="font-medium">{l.estimated_payoff_date ? new Date(l.estimated_payoff_date + "T00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" }) : "—"}</p></div>
                    </div>
                    {!l.payment_covers_interest && <p className="mt-3 rounded-lg bg-negative-soft px-3 py-2 text-xs text-negative">The monthly payment doesn't cover the interest, so this balance won't go down.</p>}
                    <p className="mt-3 text-xs text-muted-foreground">
                      {l.months_remaining !== null && `${l.months_remaining} payments left · about ${money(l.projected_interest ?? 0, { whole: true })} more interest at the current rate. `}
                      This month's interest: {money(l.monthly_interest_now)}.
                    </p>
                    <div className="mt-4 flex gap-2">
                      <Button size="sm" onClick={() => setRepaying(l)} disabled={l.is_paid_off}>Record repayment</Button>
                      <Button size="sm" variant="ghost" onClick={() => setExpanded(expanded === l.id ? null : l.id)}>{expanded === l.id ? "Hide history" : "Repayment history"}</Button>
                    </div>
                    {expanded === l.id && <div className="mt-4 border-t pt-4"><RepaymentHistory loan={l} /></div>}
                  </Card>
                );
              })}
            </div>
          )}
          <Planner />
        </div>
      )}
      <LoanDialog open={adding} onOpenChange={setAdding} />
      <LoanDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} loan={editing} />
      <RepayDialog loan={repaying} onOpenChange={(o) => !o && setRepaying(null)} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name}?`}
        description="The loan and its repayment history are removed. Payments already recorded in your bank accounts stay there as regular transactions."
        loading={remove.isPending} onConfirm={() => deleting && remove.mutate(deleting.id)} />
    </div>
  );
}
