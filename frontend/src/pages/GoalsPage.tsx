import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Car, Flag, GraduationCap, Home, MoreHorizontal, Pencil, PiggyBank, Plane, Plus, Shield, Target, Trash2, TrendingUp, Wallet } from "lucide-react";
import * as React from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { ConfirmDialog, EmptyState, ErrorState, Field, LoadingGrid, PageHeader, StatCard, StatusBadge } from "@/components/common";
import { amountSchema } from "@/components/forms/TransactionDialogs";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DropdownMenu, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuTrigger, Progress,
} from "@/components/ui/overlays";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Input, NativeSelect, Textarea } from "@/components/ui/primitives";
import { useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { GoalSummary } from "@/types";
import { cn } from "@/utils/cn";
import { formatDate, money, percent, todayISO } from "@/utils/format";

const GOAL_ICONS: Record<string, typeof Flag> = { emergency_fund: Shield, car: Car, vacation: Plane, education: GraduationCap, house: Home, personal: Wallet, other: Target };
const monthYear = (iso: string | null) => (iso ? new Date(iso + "T00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" }) : "—");

const goalSchema = z.object({
  name: z.string().trim().min(1, "Enter a goal name.").max(120),
  goal_type: z.enum(["emergency_fund", "car", "vacation", "education", "house", "personal", "other"]),
  target_amount: amountSchema,
  current_amount: z.coerce.number().min(0, "Can't be negative.").max(100_000_000),
  target_date: z.string().min(1, "Choose a target date.").refine((d) => d > todayISO(), "Choose a date in the future."),
  monthly_contribution: z.coerce.number().min(0, "Can't be negative.").max(100_000_000),
  description: z.string().max(1000).optional(),
});
const editGoalSchema = goalSchema.extend({ target_date: z.string().min(1, "Choose a target date.") });
type GoalForm = z.infer<typeof goalSchema>;

function GoalDialog({ open, onOpenChange, goal }: { open: boolean; onOpenChange: (o: boolean) => void; goal?: GoalSummary | null }) {
  const editing = !!goal;
  const form = useForm<GoalForm>({ resolver: zodResolver(editing ? editGoalSchema : goalSchema) });
  React.useEffect(() => {
    if (open) {
      const inYear = new Date(); inYear.setFullYear(inYear.getFullYear() + 1);
      form.reset(goal
        ? { name: goal.name, goal_type: goal.goal_type as GoalForm["goal_type"], target_amount: goal.target_amount, current_amount: goal.current_amount, target_date: goal.target_date, monthly_contribution: goal.monthly_contribution, description: goal.description ?? "" }
        : { name: "", goal_type: "emergency_fund", target_amount: undefined as unknown as number, current_amount: 0, target_date: inYear.toISOString().slice(0, 10), monthly_contribution: 0, description: "" });
    }
  }, [open, goal, form]);
  const [target, current, date] = form.watch(["target_amount", "current_amount", "target_date"]);
  const preview = React.useMemo(() => {
    const t = Number(target), c = Number(current);
    if (!t || !date) return null;
    const now = new Date(), d = new Date(date + "T00:00");
    let months = (d.getFullYear() - now.getFullYear()) * 12 + (d.getMonth() - now.getMonth());
    if (d.getDate() < now.getDate()) months -= 1;
    months = Math.max(1, months);
    return { months, monthly: Math.max(0, t - c) / months };
  }, [target, current, date]);
  const mutation = useFinanceMutation((body: Record<string, unknown>) => {
    if (editing) {
      const { current_amount: _c, ...rest } = body;
      void _c;
      return api.goals.update(goal!.id, rest);
    }
    return api.goals.create(body);
  }, { success: editing ? "Goal updated." : "Goal created.", onSuccess: () => onOpenChange(false) });
  const e = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{editing ? "Edit goal" : "Create a savings goal"}</DialogTitle>
          <DialogDescription>FinPilot calculates how much you need to save each month. It never moves money for you.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, description: v.description?.trim() || null }))}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Goal name" htmlFor="g-name" error={e.name?.message}><Input id="g-name" placeholder="e.g. Buy a car" aria-invalid={!!e.name} {...form.register("name")} /></Field>
            <Field label="Type" htmlFor="g-type">
              <NativeSelect id="g-type" {...form.register("goal_type")}>
                <option value="emergency_fund">Emergency fund</option><option value="car">Buy a car</option><option value="vacation">Vacation</option>
                <option value="education">Education</option><option value="house">House down payment</option><option value="personal">Personal savings</option><option value="other">Other</option>
              </NativeSelect>
            </Field>
            <Field label="Target amount" htmlFor="g-target" error={e.target_amount?.message}><Input id="g-target" type="number" step="0.01" aria-invalid={!!e.target_amount} {...form.register("target_amount")} /></Field>
            <Field label="Already saved" htmlFor="g-current" error={e.current_amount?.message} hint={editing ? "Add contributions to update this." : undefined}>
              <Input id="g-current" type="number" step="0.01" disabled={editing} aria-invalid={!!e.current_amount} {...form.register("current_amount")} />
            </Field>
            <Field label="Target date" htmlFor="g-date" error={e.target_date?.message}><Input id="g-date" type="date" aria-invalid={!!e.target_date} {...form.register("target_date")} /></Field>
            <Field label="Planned monthly contribution" htmlFor="g-monthly" error={e.monthly_contribution?.message}><Input id="g-monthly" type="number" step="0.01" aria-invalid={!!e.monthly_contribution} {...form.register("monthly_contribution")} /></Field>
          </div>
          <Field label="Description (optional)" htmlFor="g-desc"><Textarea id="g-desc" rows={2} {...form.register("description")} /></Field>
          {preview && (
            <div className="rounded-lg bg-secondary/60 p-3 text-sm">
              <span className="text-muted-foreground">Required saving: </span>
              <span className="font-medium">{money(preview.monthly)}/month</span>
              <span className="text-muted-foreground"> for {preview.months} months (remaining ÷ months left)</span>
            </div>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>{editing ? "Save changes" : "Create goal"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ContributeDialog({ goal, onOpenChange }: { goal: GoalSummary | null; onOpenChange: (o: boolean) => void }) {
  const schema = z.object({ amount: amountSchema, date: z.string().min(1), note: z.string().max(200).optional() });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  React.useEffect(() => { if (goal) form.reset({ amount: goal.monthly_contribution || (undefined as unknown as number), date: todayISO(), note: "" }); }, [goal, form]);
  const { data: history = [] } = useQuery({ queryKey: ["goals", "contrib", goal?.id], queryFn: () => api.goals.contributions(goal!.id), enabled: !!goal });
  const mutation = useFinanceMutation((body: unknown) => api.goals.contribute(goal!.id, body), { success: "Contribution added. Goal progress updated.", onSuccess: () => onOpenChange(false) });
  const remove = useFinanceMutation((id: number) => api.goals.removeContribution(id), { success: "Contribution removed." });
  const e = form.formState.errors;
  return (
    <Dialog open={!!goal} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add contribution · {goal?.name}</DialogTitle>
          <DialogDescription>Record money you've set aside for this goal (e.g. moved to savings). No money is moved automatically.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, note: v.note?.trim() || null }))}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Amount" htmlFor="gc-amt" error={e.amount?.message}><Input id="gc-amt" type="number" step="0.01" aria-invalid={!!e.amount} {...form.register("amount")} /></Field>
            <Field label="Date" htmlFor="gc-date"><Input id="gc-date" type="date" {...form.register("date")} /></Field>
          </div>
          <Field label="Note (optional)" htmlFor="gc-note"><Input id="gc-note" {...form.register("note")} /></Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>Add contribution</Button>
          </DialogFooter>
        </form>
        {history.length > 0 && (
          <div className="border-t pt-3">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">Recent contributions</p>
            <ul className="max-h-40 divide-y overflow-y-auto text-sm scrollbar-thin">
              {history.map((c) => (
                <li key={c.id} className="flex items-center justify-between py-1.5">
                  <span>{formatDate(c.date)} <span className="text-muted-foreground">{c.note && `· ${c.note}`}</span></span>
                  <span className="flex items-center gap-1"><span className="tabular font-medium text-positive">+{money(c.amount)}</span>
                    <Button variant="ghost" size="icon-sm" aria-label="Remove contribution" onClick={() => remove.mutate(c.id)}><Trash2 /></Button></span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default function GoalsPage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["goals"], queryFn: api.goals.list });
  const [adding, setAdding] = React.useState(false);
  const [editing, setEditing] = React.useState<GoalSummary | null>(null);
  const [contributing, setContributing] = React.useState<GoalSummary | null>(null);
  const [deleting, setDeleting] = React.useState<GoalSummary | null>(null);
  const remove = useFinanceMutation((id: number) => api.goals.remove(id), { success: "Goal deleted.", onSuccess: () => setDeleting(null) });
  const aff = data?.affordability;
  const verdictTone = { affordable: "border-positive/30 bg-positive-soft/50", stretch: "border-warning/30 bg-warning-soft/60", shortfall: "border-negative/30 bg-negative-soft/60", unknown: "bg-secondary/60" } as const;

  return (
    <div className="animate-fade-in">
      <PageHeader title="Financial Goals" description="Plan savings targets and track your progress toward them." actions={<Button onClick={() => setAdding(true)}><Plus /> New goal</Button>} />
      {isLoading ? <LoadingGrid /> : error ? <ErrorState error={error} onRetry={refetch} /> : data && (
        !data.goals.length ? (
          <EmptyState icon={Flag} title="No savings goals yet" description="Create goals like an emergency fund, a car or a vacation. FinPilot shows how much to save each month." action={<Button onClick={() => setAdding(true)}><Plus /> Create your first goal</Button>} />
        ) : (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard label="Total saved" value={money(data.totals.saved)} icon={PiggyBank} tone="positive" hint={`Toward ${money(data.totals.target, { whole: true })}`}>
                <Progress className="mt-3 h-1.5" value={data.totals.progress_percent} label="Overall goal progress" indicatorClassName="bg-positive" />
              </StatCard>
              <StatCard label="Goals on track" value={`${data.totals.on_track} of ${data.totals.count}`} icon={Target} />
              <StatCard label="Needed per month" value={money(aff?.required_monthly_total)} icon={TrendingUp} hint={`You plan ${money(aff?.planned_monthly_total, { whole: true })}/month`} />
              <StatCard label="Average monthly surplus" value={money(aff?.average_surplus)} icon={Wallet} tone={(aff?.average_surplus ?? 0) >= 0 ? "positive" : "negative"} hint={`Income − expenses, last ${aff?.months_analyzed ?? 0} complete months`} />
            </div>
            {aff && (
              <div className={cn("rounded-xl border p-4 text-sm", verdictTone[aff.verdict])}>
                <p className="font-medium">Can you afford your goals?</p>
                <p className="mt-1 text-muted-foreground">{aff.message}</p>
              </div>
            )}
            <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
              {data.goals.map((g) => {
                const Icon = GOAL_ICONS[g.goal_type] ?? Target;
                return (
                  <Card key={g.id} className="flex flex-col p-5">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <span className="grid h-10 w-10 place-items-center rounded-lg bg-positive-soft text-positive"><Icon className="h-5 w-5" /></span>
                        <div><p className="font-medium">{g.name}</p><p className="text-xs text-muted-foreground">Target {formatDate(g.target_date)}</p></div>
                      </div>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${g.name}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => setEditing(g)}><Pencil /> Edit goal</DropdownMenuItem>
                          <DropdownMenuItem destructive onSelect={() => setDeleting(g)}><Trash2 /> Delete goal</DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                    <div className="mt-4 flex items-end justify-between">
                      <p className="tabular text-2xl font-semibold tracking-tight">{money(g.current_amount, { whole: g.current_amount % 1 === 0 })}</p>
                      <StatusBadge status={g.status} />
                    </div>
                    <p className="text-xs text-muted-foreground">of {money(g.target_amount, { whole: true })} · {percent(g.progress_percent)} complete</p>
                    <Progress className="mt-3" value={g.progress_percent} label={`${g.name} progress`} indicatorClassName={g.status === "behind" ? "bg-warning" : "bg-positive"} />
                    <dl className="mt-4 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                      <div><dt className="text-xs text-muted-foreground">Remaining</dt><dd className="tabular font-medium">{money(g.remaining_amount)}</dd></div>
                      <div><dt className="text-xs text-muted-foreground">Months left</dt><dd className="font-medium">{g.is_past_due ? "Past due" : g.months_remaining}</dd></div>
                      <div><dt className="text-xs text-muted-foreground">Needed / month</dt><dd className="tabular font-medium">{money(g.required_monthly)}</dd></div>
                      <div><dt className="text-xs text-muted-foreground">Your plan / month</dt><dd className="tabular font-medium">{money(g.monthly_contribution)}</dd></div>
                      <div className="col-span-2"><dt className="text-xs text-muted-foreground">Estimated completion</dt><dd className="font-medium">{g.status === "completed" ? "Reached!" : g.estimated_completion_date ? `${monthYear(g.estimated_completion_date)} at your planned pace` : "Set a monthly contribution to estimate"}</dd></div>
                    </dl>
                    {g.status === "behind" && g.monthly_gap > 0 && (
                      <p className="mt-3 rounded-lg bg-warning-soft px-3 py-2 text-xs text-warning">Save {money(g.monthly_gap)} more per month, or move the target date to {monthYear(g.estimated_completion_date)}, to stay on track.</p>
                    )}
                    {g.description && <p className="mt-3 text-xs text-muted-foreground">{g.description}</p>}
                    <div className="mt-auto pt-4">
                      <Button size="sm" className="w-full" variant="outline" onClick={() => setContributing(g)} disabled={g.status === "completed"}><Plus /> Add contribution</Button>
                    </div>
                  </Card>
                );
              })}
            </div>
            <Card>
              <CardHeader><CardTitle>How goal calculations work</CardTitle><CardDescription>Transparent formulas, no hidden assumptions</CardDescription></CardHeader>
              <CardContent className="grid gap-3 text-sm text-muted-foreground md:grid-cols-3">
                <p><span className="font-medium text-foreground">Remaining</span> = target amount − amount saved.</p>
                <p><span className="font-medium text-foreground">Required monthly</span> = remaining ÷ whole months until the target date.</p>
                <p><span className="font-medium text-foreground">Estimated completion</span> = today + remaining ÷ your planned monthly contribution. Interest isn't included.</p>
              </CardContent>
            </Card>
          </div>
        )
      )}
      <GoalDialog open={adding} onOpenChange={setAdding} />
      <GoalDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} goal={editing} />
      <ContributeDialog goal={contributing} onOpenChange={(o) => !o && setContributing(null)} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name}?`} description="The goal and its contribution history are removed. Your accounts and transactions are not affected."
        loading={remove.isPending} onConfirm={() => deleting && remove.mutate(deleting.id)} />
    </div>
  );
}
