import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellOff, CreditCard, Gauge, MoreHorizontal, Pencil, Plus, ShoppingBag, Trash2, Wallet } from "lucide-react";
import * as React from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { ConfirmDialog, DemoNote, EmptyState, ErrorState, Field, LoadingGrid, PageHeader, StatCard, TxAmount } from "@/components/common";
import { amountSchema, TransactionDialog } from "@/components/forms/TransactionDialogs";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DropdownMenu, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuTrigger, Progress, Switch, Tabs, TabsContent, TabsList, TabsTrigger,
} from "@/components/ui/overlays";
import { Badge, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label, NativeSelect, Textarea } from "@/components/ui/primitives";
import { useAccounts, useCreditOverview, useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { CreditCardSummary } from "@/types";
import { cn } from "@/utils/cn";
import { formatDate, money, percent, relativeDays, todayISO } from "@/utils/format";

const utilColor = (u: number) => (u > 50 ? "bg-negative" : u > 30 ? "bg-warning" : "bg-positive");
const ratingBadge = { excellent: "positive", good: "positive", fair: "warning", high: "negative" } as const;

const cardSchema = z.object({
  name: z.string().trim().min(1, "Enter a card name.").max(120),
  issuer: z.string().trim().min(1, "Enter the issuer.").max(120),
  last4: z.string().trim().regex(/^(\d{4})?$/, "Enter exactly 4 digits, or leave blank."),
  credit_limit: amountSchema,
  current_balance: z.coerce.number().min(0, "Balance can't be negative.").max(100_000_000),
  apr: z.coerce.number().min(0, "0–100%").max(100, "0–100%"),
  statement_day: z.coerce.number().int().min(1, "1–31").max(31, "1–31"),
  due_day: z.coerce.number().int().min(1, "1–31").max(31, "1–31"),
  reminder_enabled: z.boolean(),
  notes: z.string().max(1000).optional(),
}).refine((v) => v.current_balance <= v.credit_limit, { message: "Balance can't exceed the credit limit.", path: ["current_balance"] });
type CardForm = z.infer<typeof cardSchema>;

function CardDialog({ open, onOpenChange, card }: { open: boolean; onOpenChange: (o: boolean) => void; card?: CreditCardSummary | null }) {
  const editing = !!card;
  const form = useForm<CardForm>({ resolver: zodResolver(cardSchema) });
  React.useEffect(() => {
    if (open) form.reset(card
      ? { name: card.name, issuer: card.issuer, last4: card.last4 ?? "", credit_limit: card.credit_limit, current_balance: card.current_balance, apr: card.apr, statement_day: card.statement_day, due_day: card.due_day, reminder_enabled: card.reminder_enabled, notes: card.notes ?? "" }
      : { name: "", issuer: "", last4: "", credit_limit: undefined as unknown as number, current_balance: 0, apr: 0, statement_day: 1, due_day: 25, reminder_enabled: true, notes: "" });
  }, [open, card, form]);
  const mutation = useFinanceMutation((body: Record<string, unknown>) => {
    if (editing) {
      const { current_balance: _ignored, ...rest } = body;
      void _ignored;
      return api.credit.update(card!.id, rest);
    }
    return api.credit.create(body);
  }, { success: editing ? "Card updated." : "Credit card added.", onSuccess: () => onOpenChange(false) });
  const e = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit credit card" : "Add a credit card"}</DialogTitle>
          <DialogDescription>Track your limit, balance and due dates. Never enter a full card number.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, last4: v.last4 || null, notes: v.notes?.trim() || null }))}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Card name" htmlFor="cc-name" error={e.name?.message}><Input id="cc-name" placeholder="e.g. Rewards Card" aria-invalid={!!e.name} {...form.register("name")} /></Field>
            <Field label="Issuer" htmlFor="cc-issuer" error={e.issuer?.message}><Input id="cc-issuer" placeholder="e.g. My Bank" aria-invalid={!!e.issuer} {...form.register("issuer")} /></Field>
            <Field label="Credit limit" htmlFor="cc-limit" error={e.credit_limit?.message}><Input id="cc-limit" type="number" step="0.01" aria-invalid={!!e.credit_limit} {...form.register("credit_limit")} /></Field>
            <Field label="Current balance owed" htmlFor="cc-bal" error={e.current_balance?.message} hint={editing ? "Balance changes come from purchases and payments." : undefined}>
              <Input id="cc-bal" type="number" step="0.01" disabled={editing} aria-invalid={!!e.current_balance} {...form.register("current_balance")} />
            </Field>
            <Field label="APR (%)" htmlFor="cc-apr" error={e.apr?.message}><Input id="cc-apr" type="number" step="0.01" aria-invalid={!!e.apr} {...form.register("apr")} /></Field>
            <Field label="Last 4 digits (optional)" htmlFor="cc-last4" error={e.last4?.message}><Input id="cc-last4" maxLength={4} inputMode="numeric" aria-invalid={!!e.last4} {...form.register("last4")} /></Field>
            <Field label="Statement day" htmlFor="cc-stmt" error={e.statement_day?.message}><Input id="cc-stmt" type="number" min={1} max={31} {...form.register("statement_day")} /></Field>
            <Field label="Payment due day" htmlFor="cc-due" error={e.due_day?.message}><Input id="cc-due" type="number" min={1} max={31} {...form.register("due_day")} /></Field>
          </div>
          <Field label="Notes (optional)" htmlFor="cc-notes"><Textarea id="cc-notes" rows={2} {...form.register("notes")} /></Field>
          <Controller control={form.control} name="reminder_enabled" render={({ field }) => (
            <div className="flex items-center gap-2"><Switch id="cc-rem" checked={field.value} onCheckedChange={field.onChange} /><Label htmlFor="cc-rem">Remind me before the payment is due</Label></div>
          )} />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>{editing ? "Save changes" : "Add card"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function PaymentDialog({ card, onOpenChange }: { card: CreditCardSummary | null; onOpenChange: (o: boolean) => void }) {
  const { data: accounts = [] } = useAccounts();
  const schema = z.object({ amount: amountSchema, date: z.string().min(1), account_id: z.string(), notes: z.string().max(1000).optional() });
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  React.useEffect(() => {
    if (card) form.reset({ amount: card.current_balance, date: todayISO(), account_id: accounts.find((a) => a.account_type === "checking")?.id.toString() ?? "", notes: "" });
  }, [card, accounts, form]);
  const mutation = useFinanceMutation((body: unknown) => api.credit.pay(card!.id, body), { success: "Payment recorded. Card and account balances updated.", onSuccess: () => onOpenChange(false) });
  const e = form.formState.errors;
  return (
    <Dialog open={!!card} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record a payment · {card?.name}</DialogTitle>
          <DialogDescription>Log a payment you made to this card. FinPilot records it — it does not send money.</DialogDescription>
        </DialogHeader>
        {card && (
          <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ amount: v.amount, date: v.date, account_id: v.account_id ? Number(v.account_id) : null, notes: v.notes?.trim() || null }))}>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => form.setValue("amount", card.minimum_payment)}>Minimum {money(card.minimum_payment)}</Button>
              <Button type="button" variant="outline" size="sm" onClick={() => form.setValue("amount", card.current_balance)}>Full balance {money(card.current_balance)}</Button>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Amount" htmlFor="pay-amt" error={e.amount?.message}><Input id="pay-amt" type="number" step="0.01" aria-invalid={!!e.amount} {...form.register("amount")} /></Field>
              <Field label="Date" htmlFor="pay-date"><Input id="pay-date" type="date" {...form.register("date")} /></Field>
            </div>
            <Field label="Paid from" htmlFor="pay-acct" hint="Choosing an account reduces its balance with a linked transfer (not counted as an expense).">
              <NativeSelect id="pay-acct" {...form.register("account_id")}>
                <option value="">Paid outside FinPilot (no account)</option>
                {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.current_balance, { whole: true })})</option>)}
              </NativeSelect>
            </Field>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
              <Button type="submit" loading={mutation.isPending}>Record payment</Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function CardDetails({ card }: { card: CreditCardSummary }) {
  const { data: payments = [] } = useQuery({ queryKey: ["credit", "payments", card.id], queryFn: () => api.credit.payments(card.id) });
  const { data: txs = [] } = useQuery({ queryKey: ["credit", "txs", card.id], queryFn: () => api.credit.transactions(card.id) });
  const [del, setDel] = React.useState<number | null>(null);
  const remove = useFinanceMutation((id: number) => api.credit.removePayment(id), { success: "Payment deleted.", onSuccess: () => setDel(null) });
  return (
    <Card>
      <CardHeader>
        <CardTitle>{card.name} activity</CardTitle>
        <CardDescription>Payment history and recent purchases</CardDescription>
      </CardHeader>
      <CardContent>
        <Tabs defaultValue="payments">
          <TabsList><TabsTrigger value="payments">Payments ({payments.length})</TabsTrigger><TabsTrigger value="purchases">Recent activity</TabsTrigger></TabsList>
          <TabsContent value="payments">
            {!payments.length ? <p className="py-6 text-center text-sm text-muted-foreground">No payments recorded yet.</p> : (
              <ul className="divide-y">
                {payments.map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <div><p className="font-medium">{formatDate(p.date)}</p><p className="text-xs text-muted-foreground">{p.account_name ? `From ${p.account_name}` : "Paid outside FinPilot"}</p></div>
                    <div className="flex items-center gap-2">
                      <span className="tabular font-medium text-positive">−{money(p.amount)}</span>
                      <Button variant="ghost" size="icon-sm" aria-label="Delete payment" onClick={() => setDel(p.id)}><Trash2 /></Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
          <TabsContent value="purchases">
            {!txs.length ? <p className="py-6 text-center text-sm text-muted-foreground">No activity yet.</p> : (
              <ul className="divide-y">
                {txs.slice(0, 15).map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                    <div className="min-w-0"><p className="truncate font-medium">{t.description}</p><p className="text-xs text-muted-foreground">{formatDate(t.date)} · {t.category_name ?? "Payment"}</p></div>
                    <TxAmount t={t} />
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
        </Tabs>
      </CardContent>
      <ConfirmDialog open={del !== null} onOpenChange={(o) => !o && setDel(null)} title="Delete this payment?" description="The card balance goes back up and the paying account's balance is restored." loading={remove.isPending} onConfirm={() => del !== null && remove.mutate(del)} />
    </Card>
  );
}

export default function CreditPage() {
  const { data, isLoading, error, refetch } = useCreditOverview();
  const [adding, setAdding] = React.useState(false);
  const [editing, setEditing] = React.useState<CreditCardSummary | null>(null);
  const [paying, setPaying] = React.useState<CreditCardSummary | null>(null);
  const [purchaseCard, setPurchaseCard] = React.useState<number | null>(null);
  const [deleting, setDeleting] = React.useState<CreditCardSummary | null>(null);
  const [selected, setSelected] = React.useState<number | null>(null);
  const toggleReminder = useFinanceMutation((c: CreditCardSummary) => api.credit.update(c.id, { reminder_enabled: !c.reminder_enabled }), { success: "Reminder preference saved." });
  const remove = useFinanceMutation((id: number) => api.credit.remove(id), { success: "Card deleted.", onSuccess: () => setDeleting(null) });

  const cards = data?.cards ?? [];
  const selectedCard = cards.find((c) => c.id === selected) ?? cards[0];
  const score = data?.simulated_score;

  return (
    <div className="animate-fade-in">
      <PageHeader title="Credit" description="Credit cards, limits, utilization and payment due dates." actions={<Button onClick={() => setAdding(true)}><Plus /> Add credit card</Button>} />
      {isLoading ? <LoadingGrid /> : error ? <ErrorState error={error} onRetry={refetch} /> : !cards.length ? (
        <EmptyState icon={CreditCard} title="No credit cards yet" description="Add a card to track its balance, available credit, utilization and payment reminders." action={<Button onClick={() => setAdding(true)}><Plus /> Add credit card</Button>} />
      ) : data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Total balance owed" value={money(data.totals.balance)} icon={CreditCard} tone="warning" hint={`Minimum due ${money(data.totals.minimum_due)}`} />
            <StatCard label="Available credit" value={money(data.totals.available)} icon={Wallet} tone="positive" hint={`Of ${money(data.totals.credit_limit, { whole: true })} total limit`} />
            <StatCard label="Credit utilization" value={percent(data.totals.utilization, 1)} icon={Gauge}
              tone={data.totals.utilization > 50 ? "negative" : data.totals.utilization > 30 ? "warning" : "positive"} hint={data.totals.utilization_note}>
              <Progress className="mt-3 h-1.5" value={data.totals.utilization} label="Utilization" indicatorClassName={utilColor(data.totals.utilization)} />
            </StatCard>
            <Card className="p-5">
              <div className="flex items-center justify-between">
                <p className="text-[13px] font-medium text-muted-foreground">Credit score</p>
                <Badge variant="warning">Simulated</Badge>
              </div>
              {score?.available ? (
                <>
                  <p className="tabular mt-1.5 text-2xl font-semibold tracking-tight">{score.score} <span className="text-sm font-medium text-muted-foreground">{score.band}</span></p>
                  <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{score.disclaimer}</p>
                </>
              ) : <p className="mt-2 text-sm text-muted-foreground">{score?.message}</p>}
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            {cards.map((c) => (
              <Card key={c.id} className={cn("p-5 transition-shadow", selectedCard?.id === c.id && "ring-2 ring-primary/30")}>
                <div className="flex items-start justify-between gap-3">
                  <button className="flex items-center gap-3 text-left" onClick={() => setSelected(c.id)}>
                    <span className="grid h-10 w-14 place-items-center rounded-md bg-gradient-to-br from-navy-800 to-navy-600 text-[10px] font-semibold text-white shadow-sm">
                      {c.last4 ? `•${c.last4}` : <CreditCard className="h-4 w-4" />}
                    </span>
                    <span><span className="block font-medium">{c.name}</span><span className="text-xs text-muted-foreground">{c.issuer} · {c.apr.toFixed(2)}% APR</span></span>
                  </button>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${c.name}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onSelect={() => setPurchaseCard(c.id)}><ShoppingBag /> Add purchase</DropdownMenuItem>
                      <DropdownMenuItem onSelect={() => setEditing(c)}><Pencil /> Edit card</DropdownMenuItem>
                      <DropdownMenuItem onSelect={() => toggleReminder.mutate(c)}>{c.reminder_enabled ? <><BellOff /> Turn off reminder</> : <><Bell /> Turn on reminder</>}</DropdownMenuItem>
                      <DropdownMenuItem destructive onSelect={() => setDeleting(c)}><Trash2 /> Delete card</DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
                <div className="mt-5 grid grid-cols-3 gap-3 text-sm">
                  <div><p className="text-xs text-muted-foreground">Balance</p><p className="tabular font-semibold">{money(c.current_balance)}</p></div>
                  <div><p className="text-xs text-muted-foreground">Available</p><p className="tabular font-semibold">{money(c.available_credit)}</p></div>
                  <div><p className="text-xs text-muted-foreground">Limit</p><p className="tabular font-semibold">{money(c.credit_limit, { whole: true })}</p></div>
                </div>
                <div className="mt-4">
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="text-muted-foreground">Utilization</span>
                    <Badge variant={ratingBadge[c.utilization_rating]}>{percent(c.utilization, 1)} · {c.utilization_rating}</Badge>
                  </div>
                  <Progress value={c.utilization} label={`${c.name} utilization`} indicatorClassName={utilColor(c.utilization)} />
                </div>
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-secondary/60 px-3 py-2.5 text-sm">
                  <div>
                    <p className="font-medium">{c.is_paid_this_cycle ? "Paid this cycle" : `Minimum ${money(c.minimum_payment)} due ${formatDate(c.next_due_date, "short")}`}</p>
                    <p className="text-xs text-muted-foreground">{c.is_paid_this_cycle ? `${money(c.paid_this_cycle)} paid · next due ${formatDate(c.next_due_date, "short")}` : relativeDays(c.days_until_due)} · ~{money(c.monthly_interest_estimate)}/mo interest if unpaid {c.reminder_enabled && "· reminder on"}</p>
                  </div>
                  <Button size="sm" onClick={() => setPaying(c)} disabled={c.current_balance <= 0}>Record payment</Button>
                </div>
              </Card>
            ))}
          </div>

          <div className="grid gap-6 xl:grid-cols-3">
            <div className="xl:col-span-2">{selectedCard && <CardDetails card={selectedCard} />}</div>
            {score?.available && (
              <Card>
                <CardHeader><CardTitle>What shapes this simulated score</CardTitle><CardDescription>Illustrative formula based on your FinPilot data</CardDescription></CardHeader>
                <CardContent className="space-y-3">
                  {score.factors?.map((f) => (
                    <div key={f.name} className="flex items-start justify-between gap-3 text-sm">
                      <div><p className="font-medium">{f.name}</p><p className="text-xs text-muted-foreground">{f.detail}</p></div>
                      <span className={cn("tabular font-medium", f.impact >= 0 ? "text-positive" : "text-negative")}>{f.impact >= 0 ? "+" : ""}{f.impact}</span>
                    </div>
                  ))}
                  <p className="rounded-lg bg-secondary/60 p-3 text-xs leading-relaxed text-muted-foreground">{score.formula}</p>
                </CardContent>
              </Card>
            )}
          </div>
          <DemoNote>Credit scores shown in FinPilot are simulated demo estimates and are not retrieved from any credit bureau.</DemoNote>
        </div>
      )}
      <CardDialog open={adding} onOpenChange={setAdding} />
      <CardDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} card={editing} />
      <PaymentDialog card={paying} onOpenChange={(o) => !o && setPaying(null)} />
      <TransactionDialog open={purchaseCard !== null} onOpenChange={(o) => !o && setPurchaseCard(null)} defaultCardId={purchaseCard ?? undefined} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name}?`}
        description="The card, its purchases and its payment records are deleted. Money already paid from your bank accounts stays recorded there."
        loading={remove.isPending} onConfirm={() => deleting && remove.mutate(deleting.id)} />
    </div>
  );
}
