import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { BellRing, CheckCircle2, FileArchive, FileSpreadsheet, KeyRound, Plus, RotateCcw, ShieldCheck, Trash2, UserRound } from "lucide-react";
import * as React from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { ConfirmDialog, Field, PageHeader } from "@/components/common";
import { amountSchema } from "@/components/forms/TransactionDialogs";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, Switch } from "@/components/ui/overlays";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label, NativeSelect } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { useCategories, useFinanceMutation } from "@/hooks/useFinance";
import { api, ApiError } from "@/services/api";
import { formatDate, money } from "@/utils/format";

function ProfileCard() {
  const { user, setUser } = useAuth();
  const schema = z.object({ full_name: z.string().trim().min(2, "Enter your name.").max(120), occupation: z.string().trim().max(120).optional() });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), values: { full_name: user?.full_name ?? "", occupation: user?.profile?.occupation ?? "" } });
  const onSubmit = form.handleSubmit(async (v) => {
    try {
      setUser(await api.users.update({ full_name: v.full_name, occupation: v.occupation || null }));
      toast.success("Profile updated.");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not update profile.");
    }
  });
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><UserRound className="h-4 w-4" /> Profile</CardTitle><CardDescription>{user?.email}{user?.is_demo && <Badge variant="warning" className="ml-2">Demo account</Badge>}</CardDescription></CardHeader>
      <CardContent>
        <form className="grid gap-4 sm:grid-cols-2" onSubmit={onSubmit} noValidate>
          <Field label="Full name" htmlFor="p-name" error={form.formState.errors.full_name?.message}><Input id="p-name" {...form.register("full_name")} /></Field>
          <Field label="Occupation (optional)" htmlFor="p-occ"><Input id="p-occ" {...form.register("occupation")} /></Field>
          <div className="sm:col-span-2"><Button type="submit" loading={form.formState.isSubmitting}>Save profile</Button></div>
        </form>
      </CardContent>
    </Card>
  );
}

function PreferencesCard() {
  const { user, setUser } = useAuth();
  const p = user?.profile;
  const invalidate = useFinanceMutation(async (body: Record<string, unknown>) => {
    const u = await api.users.update(body);
    setUser(u);
    return u;
  }, { success: "Preferences saved." });
  if (!p) return null;
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><BellRing className="h-4 w-4" /> Alerts & notifications</CardTitle><CardDescription>Control which insights appear in your notification center.</CardDescription></CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between gap-4">
          <div><Label htmlFor="n-budget">Budget alerts</Label><p className="text-xs text-muted-foreground">Warn when a category nears or exceeds its limit.</p></div>
          <Switch id="n-budget" checked={p.notify_budget_alerts} onCheckedChange={(v) => invalidate.mutate({ notify_budget_alerts: v })} />
        </div>
        <div className="flex items-center justify-between gap-4">
          <div><Label htmlFor="n-pay">Payment reminders</Label><p className="text-xs text-muted-foreground">Bills, card and loan payments coming due.</p></div>
          <Switch id="n-pay" checked={p.notify_payment_reminders} onCheckedChange={(v) => invalidate.mutate({ notify_payment_reminders: v })} />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Budget warning threshold" htmlFor="n-thr" hint="Categories turn amber at this % of their limit.">
            <NativeSelect id="n-thr" value={p.budget_warning_threshold} onChange={(e) => invalidate.mutate({ budget_warning_threshold: Number(e.target.value) })}>
              {[70, 75, 80, 85, 90, 95].map((v) => <option key={v} value={v}>{v}%</option>)}
            </NativeSelect>
          </Field>
          <Field label="Remind me before payments" htmlFor="n-days">
            <NativeSelect id="n-days" value={p.reminder_days_before} onChange={(e) => invalidate.mutate({ reminder_days_before: Number(e.target.value) })}>
              {[1, 3, 5, 7, 10, 14].map((v) => <option key={v} value={v}>{v} day{v > 1 ? "s" : ""} ahead</option>)}
            </NativeSelect>
          </Field>
        </div>
      </CardContent>
    </Card>
  );
}

function RemindersCard() {
  const { data: reminders = [] } = useQuery({ queryKey: ["reminders"], queryFn: api.reminders.list });
  const { data: categories = [] } = useCategories();
  const [open, setOpen] = React.useState(false);
  const [del, setDel] = React.useState<number | null>(null);
  const schema = z.object({
    title: z.string().trim().min(1, "Enter a title.").max(120),
    amount: z.union([z.literal(""), amountSchema]).optional(),
    frequency: z.enum(["monthly", "once"]),
    due_day: z.string().optional(),
    due_date: z.string().optional(),
    category_id: z.string().optional(),
  }).superRefine((v, ctx) => {
    if (v.frequency === "monthly" && !(Number(v.due_day) >= 1 && Number(v.due_day) <= 31)) ctx.addIssue({ code: "custom", path: ["due_day"], message: "Enter a day between 1 and 31." });
    if (v.frequency === "once" && !v.due_date) ctx.addIssue({ code: "custom", path: ["due_date"], message: "Choose a due date." });
  });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { title: "", amount: "", frequency: "monthly", due_day: "1", due_date: "", category_id: "" } });
  const freq = form.watch("frequency");
  const create = useFinanceMutation((body: unknown) => api.reminders.create(body), { success: "Reminder added.", onSuccess: () => { setOpen(false); form.reset(); } });
  const paid = useFinanceMutation((id: number) => api.reminders.paid(id), { success: "Marked as paid for this cycle." });
  const toggle = useFinanceMutation(({ id, active }: { id: number; active: boolean }) => api.reminders.update(id, { is_active: active }), {});
  const remove = useFinanceMutation((id: number) => api.reminders.remove(id), { success: "Reminder deleted.", onSuccess: () => setDel(null) });
  const e = form.formState.errors;
  return (
    <Card id="reminders">
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div><CardTitle>Bill reminders</CardTitle><CardDescription>Rent, utilities and other bills. Card and loan due dates are added automatically.</CardDescription></div>
        <Button size="sm" onClick={() => setOpen(true)}><Plus /> Add reminder</Button>
      </CardHeader>
      <CardContent>
        {!reminders.length ? <p className="py-4 text-center text-sm text-muted-foreground">No bill reminders yet.</p> : (
          <ul className="divide-y">
            {reminders.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium">{r.title} {r.amount !== null && <span className="tabular font-normal text-muted-foreground">· {money(r.amount)}</span>}</p>
                  <p className="text-xs text-muted-foreground">
                    {r.frequency === "monthly" ? `Monthly on day ${r.due_day}` : `Once on ${formatDate(r.due_date)}`}
                    {r.is_active && r.next_due_date ? ` · next due ${formatDate(r.next_due_date, "short")}` : r.is_active ? " · paid" : " · paused"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {r.is_active && r.next_due_date && <Button variant="outline" size="sm" onClick={() => paid.mutate(r.id)}><CheckCircle2 /> Mark paid</Button>}
                  <Switch checked={r.is_active} onCheckedChange={(v) => toggle.mutate({ id: r.id, active: v })} aria-label={`${r.title} active`} />
                  <Button variant="ghost" size="icon-sm" aria-label={`Delete ${r.title}`} onClick={() => setDel(r.id)}><Trash2 /></Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-2 text-xs text-muted-foreground">Marking a bill as paid only updates the reminder — record the actual payment as a transaction.</p>
      </CardContent>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Add a bill reminder</DialogTitle><DialogDescription>FinPilot will show this in upcoming payments and notifications.</DialogDescription></DialogHeader>
          <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => create.mutate({
            title: v.title, amount: v.amount === "" || v.amount === undefined ? null : v.amount, frequency: v.frequency,
            due_day: v.frequency === "monthly" ? Number(v.due_day) : null, due_date: v.frequency === "once" ? v.due_date : null,
            category_id: v.category_id ? Number(v.category_id) : null,
          }))}>
            <Field label="Title" htmlFor="r-title" error={e.title?.message}><Input id="r-title" placeholder="e.g. Electricity bill" {...form.register("title")} /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Amount (optional)" htmlFor="r-amt" error={e.amount?.message}><Input id="r-amt" type="number" step="0.01" {...form.register("amount")} /></Field>
              <Field label="Repeats" htmlFor="r-freq"><NativeSelect id="r-freq" {...form.register("frequency")}><option value="monthly">Every month</option><option value="once">One time</option></NativeSelect></Field>
              {freq === "monthly"
                ? <Field label="Due day of month" htmlFor="r-day" error={e.due_day?.message}><Input id="r-day" type="number" min={1} max={31} {...form.register("due_day")} /></Field>
                : <Field label="Due date" htmlFor="r-date" error={e.due_date?.message}><Input id="r-date" type="date" {...form.register("due_date")} /></Field>}
              <Field label="Category (optional)" htmlFor="r-cat">
                <NativeSelect id="r-cat" {...form.register("category_id")}><option value="">None</option>{categories.filter((c) => c.type === "expense").map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</NativeSelect>
              </Field>
            </div>
            <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" loading={create.isPending}>Add reminder</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      <ConfirmDialog open={del !== null} onOpenChange={(o) => !o && setDel(null)} title="Delete this reminder?" description="It will no longer appear in upcoming payments." loading={remove.isPending} onConfirm={() => del !== null && remove.mutate(del)} />
    </Card>
  );
}

function PasswordCard() {
  const { user } = useAuth();
  const schema = z.object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z.string().min(8, "Use at least 8 characters.").max(128).regex(/[A-Za-z]/, "Include a letter.").regex(/\d/, "Include a number."),
    confirm: z.string(),
  }).refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords don't match." });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { current_password: "", new_password: "", confirm: "" } });
  const e = form.formState.errors;
  const onSubmit = form.handleSubmit(async (v) => {
    try {
      const r = await api.users.changePassword(v.current_password, v.new_password);
      toast.success(r.message);
      form.reset();
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) form.setError("current_password", { message: err.message });
      else toast.error(err instanceof ApiError ? err.message : "Could not change password.");
    }
  });
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><KeyRound className="h-4 w-4" /> Change password</CardTitle><CardDescription>Changing your password signs out your other sessions.</CardDescription></CardHeader>
      <CardContent>
        {user?.is_demo ? <p className="text-sm text-muted-foreground">The shared demo account's password can't be changed. Register your own account to try this feature.</p> : (
          <form className="grid gap-4 sm:grid-cols-3" onSubmit={onSubmit} noValidate>
            <Field label="Current password" htmlFor="pw-cur" error={e.current_password?.message}><Input id="pw-cur" type="password" autoComplete="current-password" {...form.register("current_password")} /></Field>
            <Field label="New password" htmlFor="pw-new" error={e.new_password?.message}><Input id="pw-new" type="password" autoComplete="new-password" {...form.register("new_password")} /></Field>
            <Field label="Confirm new password" htmlFor="pw-conf" error={e.confirm?.message}><Input id="pw-conf" type="password" autoComplete="new-password" {...form.register("confirm")} /></Field>
            <div className="sm:col-span-3"><Button type="submit" loading={form.formState.isSubmitting}>Update password</Button></div>
          </form>
        )}
      </CardContent>
    </Card>
  );
}

function DemoCard() {
  const { user } = useAuth();
  const [confirm, setConfirm] = React.useState(false);
  const reset = useFinanceMutation(() => api.users.resetDemo(), { success: "Demo data restored to the original sample.", onSuccess: () => setConfirm(false) });
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" /> Data & privacy</CardTitle><CardDescription>How FinPilot handles your information in this local demo.</CardDescription></CardHeader>
      <CardContent className="space-y-3 text-sm text-muted-foreground">
        <ul className="list-disc space-y-1 pl-5">
          <li>Everything is stored in a local SQLite database on this computer.</li>
          <li>No real bank, card network, credit bureau or paid AI service is connected.</li>
          <li>Passwords are hashed with Argon2id; sessions use an httpOnly cookie.</li>
          <li>The AI assistant only reads your own records and can't move money.</li>
        </ul>
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3">
          <p>Download a copy of all your FinPilot data.</p>
          <div className="flex gap-2">
            <Button asChild variant="outline" size="sm"><a href={api.exportUrls.me("xlsx")} download><FileSpreadsheet /> Excel</a></Button>
            <Button asChild variant="outline" size="sm"><a href={api.exportUrls.me("csv")} download><FileArchive /> CSV</a></Button>
          </div>
        </div>
        {user?.is_demo && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-secondary/40 p-3">
            <p>Experimented with the demo? Restore the original sample data.</p>
            <Button variant="outline" size="sm" onClick={() => setConfirm(true)}><RotateCcw /> Reset demo data</Button>
          </div>
        )}
      </CardContent>
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title="Reset demo data?" description="All changes made in the demo account are replaced with the original sample data." confirmLabel="Reset data" loading={reset.isPending} onConfirm={() => reset.mutate(undefined)} />
    </Card>
  );
}

export default function SettingsPage() {
  return (
    <div className="animate-fade-in">
      <PageHeader title="Settings" description="Your profile, alerts, bill reminders and security." />
      <div className="grid gap-6 xl:grid-cols-2">
        <div className="space-y-6"><ProfileCard /><PreferencesCard /><PasswordCard /></div>
        <div className="space-y-6"><RemindersCard /><DemoCard /></div>
      </div>
    </div>
  );
}
