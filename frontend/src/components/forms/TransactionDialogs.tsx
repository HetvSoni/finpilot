import { zodResolver } from "@hookform/resolvers/zod";
import { Sparkles } from "lucide-react";
import * as React from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { Field } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, Switch } from "@/components/ui/overlays";
import { Input, Label, NativeSelect, Textarea } from "@/components/ui/primitives";
import { useAccounts, useCategories, useCreditOverview, useFinanceMutation } from "@/hooks/useFinance";
import { api, ApiError } from "@/services/api";
import type { Transaction } from "@/types";
import { cn } from "@/utils/cn";
import { money, todayISO } from "@/utils/format";

export const amountSchema = z.coerce
  .number({ invalid_type_error: "Enter an amount." })
  .positive("Amount must be greater than zero.")
  .max(100_000_000, "That amount is too large.")
  .refine((v) => Math.round(v * 100) === v * 100 || Math.abs(Math.round(v * 100) - v * 100) < 1e-6, "Use at most 2 decimal places.");

const txSchema = z.object({
  type: z.enum(["income", "expense"]),
  description: z.string().trim().min(1, "Enter a description.").max(200),
  amount: amountSchema,
  date: z.string().min(1, "Choose a date."),
  category_id: z.coerce.number({ invalid_type_error: "Choose a category." }).int().positive("Choose a category."),
  source: z.string().min(1, "Choose an account or card."),
  payment_method: z.string(),
  notes: z.string().max(1000).optional(),
  is_recurring: z.boolean(),
  recurrence: z.string().optional(),
  is_pending: z.boolean(),
});
type TxForm = z.infer<typeof txSchema>;

export function TransactionDialog({ open, onOpenChange, transaction, defaultAccountId, defaultCardId }: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  transaction?: Transaction | null;
  defaultAccountId?: number;
  defaultCardId?: number;
}) {
  const editing = !!transaction;
  const { data: accounts = [] } = useAccounts();
  const { data: categories = [] } = useCategories();
  const { data: credit } = useCreditOverview();
  const cards = credit?.cards ?? [];

  const defaults = React.useMemo<TxForm>(() => {
    if (transaction) {
      return {
        type: transaction.type === "income" ? "income" : "expense",
        description: transaction.description,
        amount: transaction.amount,
        date: transaction.date,
        category_id: transaction.category_id ?? 0,
        source: transaction.account_id ? `a:${transaction.account_id}` : `c:${transaction.credit_card_id}`,
        payment_method: transaction.payment_method,
        notes: transaction.notes ?? "",
        is_recurring: transaction.is_recurring,
        recurrence: transaction.recurrence ?? "monthly",
        is_pending: transaction.is_pending,
      };
    }
    const src = defaultCardId ? `c:${defaultCardId}` : defaultAccountId ? `a:${defaultAccountId}` : accounts[0] ? `a:${accounts[0].id}` : "";
    return {
      type: "expense", description: "", amount: undefined as unknown as number, date: todayISO(), category_id: 0, source: src,
      payment_method: defaultCardId ? "credit_card" : "debit_card", notes: "", is_recurring: false, recurrence: "monthly", is_pending: false,
    };
  }, [transaction, defaultAccountId, defaultCardId, accounts]);

  const form = useForm<TxForm>({ resolver: zodResolver(txSchema), defaultValues: defaults });
  React.useEffect(() => {
    if (open) form.reset(defaults);
  }, [open, defaults, form]);

  const type = form.watch("type");
  const source = form.watch("source");
  const isCard = source.startsWith("c:");
  const recurring = form.watch("is_recurring");
  const [suggestion, setSuggestion] = React.useState<{ id: number; name: string } | null>(null);
  const e = form.formState.errors;

  const mutation = useFinanceMutation(
    (body: Record<string, unknown>) => (editing ? api.transactions.update(transaction!.id, body) : api.transactions.create(body)),
    { success: editing ? "Transaction updated." : "Transaction added. Balances and budgets updated.", onSuccess: () => onOpenChange(false), silent: true },
  );

  const onSubmit = form.handleSubmit(async (v) => {
    const [kind, id] = v.source.split(":");
    const body = {
      type: v.type, description: v.description, amount: v.amount, date: v.date, category_id: v.category_id,
      account_id: kind === "a" ? Number(id) : null, credit_card_id: kind === "c" ? Number(id) : null,
      payment_method: kind === "c" ? "credit_card" : v.payment_method === "credit_card" ? "debit_card" : v.payment_method,
      notes: v.notes?.trim() || null, is_recurring: v.is_recurring, recurrence: v.is_recurring ? v.recurrence : null, is_pending: v.is_pending,
    };
    try {
      await mutation.mutateAsync(body);
    } catch (err) {
      if (err instanceof ApiError) {
        const fieldMap: Record<string, keyof TxForm> = { account_id: "source", credit_card_id: "source" };
        const entries = Object.entries(err.fieldErrors);
        if (entries.length) entries.forEach(([f, m]) => form.setError((fieldMap[f] ?? f) as keyof TxForm, { message: m }));
        else form.setError("root", { message: err.message });
      }
    }
  });

  const descReg = form.register("description");
  const suggest = async (desc: string) => {
    if (desc.trim().length < 3 || form.getValues("category_id")) return;
    try {
      const r = await api.transactions.suggest(desc, form.getValues("type"));
      if (r.category_id && r.category_name) setSuggestion({ id: r.category_id, name: r.category_name });
    } catch { /* suggestions are optional */ }
  };

  const visibleCats = categories.filter((c) => c.type === type);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit transaction" : "Add transaction"}</DialogTitle>
          <DialogDescription>Account balances, budgets and your dashboard update automatically.</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-secondary p-1" role="radiogroup" aria-label="Transaction type">
            {(["expense", "income"] as const).map((t) => (
              <button
                key={t}
                type="button"
                role="radio"
                aria-checked={type === t}
                onClick={() => {
                  form.setValue("type", t);
                  form.setValue("category_id", 0);
                  setSuggestion(null);
                }}
                className={cn("rounded-md py-1.5 text-sm font-medium transition-colors", type === t ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground")}
              >
                {t === "expense" ? "Expense" : "Income"}
              </button>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-[1fr_160px]">
            <Field label="Description" htmlFor="tx-desc" error={e.description?.message}>
              <Input id="tx-desc" placeholder={type === "income" ? "e.g. Monthly salary" : "e.g. Grocery shopping"} aria-invalid={!!e.description}
                {...descReg} onBlur={(ev) => { descReg.onBlur(ev); suggest(ev.target.value); }} />
            </Field>
            <Field label="Amount (USD)" htmlFor="tx-amount" error={e.amount?.message}>
              <Input id="tx-amount" type="number" inputMode="decimal" step="0.01" min="0" placeholder="0.00" aria-invalid={!!e.amount} {...form.register("amount")} />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Category" htmlFor="tx-cat" error={e.category_id?.message}
              hint={suggestion ? (
                <button type="button" className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                  onClick={() => { form.setValue("category_id", suggestion.id, { shouldValidate: true }); setSuggestion(null); }}>
                  <Sparkles className="h-3 w-3" /> Suggested: {suggestion.name}
                </button>
              ) : undefined}>
              <NativeSelect id="tx-cat" aria-invalid={!!e.category_id} {...form.register("category_id")}>
                <option value={0}>Select a category</option>
                {visibleCats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </NativeSelect>
            </Field>
            <Field label="Date" htmlFor="tx-date" error={e.date?.message}>
              <Input id="tx-date" type="date" aria-invalid={!!e.date} {...form.register("date")} />
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={type === "income" ? "Deposited to" : "Paid from"} htmlFor="tx-src" error={e.source?.message}>
              <NativeSelect id="tx-src" aria-invalid={!!e.source} {...form.register("source")}>
                {!accounts.length && !cards.length && <option value="">Add an account first</option>}
                {accounts.length > 0 && (
                  <optgroup label="Bank accounts">
                    {accounts.map((a) => <option key={a.id} value={`a:${a.id}`}>{a.name} ({money(a.current_balance, { whole: true })})</option>)}
                  </optgroup>
                )}
                {cards.length > 0 && type === "expense" && (
                  <optgroup label="Credit cards">
                    {cards.map((c) => <option key={c.id} value={`c:${c.id}`}>{c.name} ({money(c.available_credit, { whole: true })} available)</option>)}
                  </optgroup>
                )}
              </NativeSelect>
            </Field>
            <Field label="Payment method" htmlFor="tx-method">
              <NativeSelect id="tx-method" disabled={isCard} {...form.register("payment_method")}>
                {isCard ? <option value="credit_card">Credit card</option> : (
                  <>
                    <option value="debit_card">Debit card</option>
                    <option value="bank_transfer">Bank transfer</option>
                    <option value="cash">Cash</option>
                    <option value="check">Check</option>
                    <option value="mobile_payment">Mobile payment</option>
                    <option value="other">Other</option>
                  </>
                )}
              </NativeSelect>
            </Field>
          </div>

          <Field label="Notes (optional)" htmlFor="tx-notes" error={e.notes?.message}>
            <Textarea id="tx-notes" rows={2} {...form.register("notes")} />
          </Field>

          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <Controller control={form.control} name="is_recurring" render={({ field }) => (
              <div className="flex items-center gap-2">
                <Switch id="tx-rec" checked={field.value} onCheckedChange={field.onChange} />
                <Label htmlFor="tx-rec">Recurring</Label>
              </div>
            )} />
            {recurring && (
              <NativeSelect aria-label="Recurrence" className="h-8 w-36" {...form.register("recurrence")}>
                <option value="weekly">Weekly</option>
                <option value="biweekly">Every 2 weeks</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </NativeSelect>
            )}
            {!isCard && (
              <Controller control={form.control} name="is_pending" render={({ field }) => (
                <div className="flex items-center gap-2">
                  <Switch id="tx-pending" checked={field.value} onCheckedChange={field.onChange} />
                  <Label htmlFor="tx-pending">Pending</Label>
                </div>
              )} />
            )}
          </div>

          {form.formState.errors.root && <p className="rounded-lg bg-negative-soft px-3 py-2 text-sm text-negative" role="alert">{form.formState.errors.root.message}</p>}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>{editing ? "Save changes" : "Add transaction"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

const transferSchema = z
  .object({
    from_account_id: z.coerce.number().int().positive("Choose an account."),
    to_account_id: z.coerce.number().int().positive("Choose an account."),
    amount: amountSchema,
    date: z.string().min(1, "Choose a date."),
    description: z.string().max(200).optional(),
    notes: z.string().max(1000).optional(),
  })
  .refine((v) => v.from_account_id !== v.to_account_id, { message: "Choose two different accounts.", path: ["to_account_id"] });
type TransferForm = z.infer<typeof transferSchema>;

export function TransferDialog({ open, onOpenChange, defaultFrom }: { open: boolean; onOpenChange: (o: boolean) => void; defaultFrom?: number }) {
  const { data: accounts = [] } = useAccounts();
  const form = useForm<TransferForm>({ resolver: zodResolver(transferSchema) });
  React.useEffect(() => {
    if (open) {
      const from = defaultFrom ?? accounts.find((a) => a.account_type === "checking")?.id ?? accounts[0]?.id ?? 0;
      const to = accounts.find((a) => a.id !== from && a.account_type === "savings")?.id ?? accounts.find((a) => a.id !== from)?.id ?? 0;
      form.reset({ from_account_id: from, to_account_id: to, amount: undefined as unknown as number, date: todayISO(), description: "", notes: "" });
    }
  }, [open, accounts, defaultFrom, form]);
  const e = form.formState.errors;
  const mutation = useFinanceMutation((body: unknown) => api.transactions.transfer(body), {
    success: "Transfer recorded. Both account balances were updated.",
    onSuccess: () => onOpenChange(false),
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record a transfer</DialogTitle>
          <DialogDescription>Move money between your own accounts. Transfers aren't counted as income or expenses. FinPilot records the transfer — it doesn't move real money.</DialogDescription>
        </DialogHeader>
        {accounts.length < 2 ? (
          <p className="rounded-lg bg-secondary px-3 py-3 text-sm text-muted-foreground">You need at least two bank accounts to record a transfer.</p>
        ) : (
          <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, description: v.description?.trim() || null, notes: v.notes?.trim() || null }))}>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="From" htmlFor="tr-from" error={e.from_account_id?.message}>
                <NativeSelect id="tr-from" {...form.register("from_account_id")}>
                  {accounts.map((a) => <option key={a.id} value={a.id}>{a.name} ({money(a.current_balance, { whole: true })})</option>)}
                </NativeSelect>
              </Field>
              <Field label="To" htmlFor="tr-to" error={e.to_account_id?.message}>
                <NativeSelect id="tr-to" aria-invalid={!!e.to_account_id} {...form.register("to_account_id")}>
                  {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </NativeSelect>
              </Field>
              <Field label="Amount (USD)" htmlFor="tr-amount" error={e.amount?.message}>
                <Input id="tr-amount" type="number" step="0.01" min="0" placeholder="0.00" aria-invalid={!!e.amount} {...form.register("amount")} />
              </Field>
              <Field label="Date" htmlFor="tr-date" error={e.date?.message}>
                <Input id="tr-date" type="date" {...form.register("date")} />
              </Field>
            </div>
            <Field label="Description (optional)" htmlFor="tr-desc">
              <Input id="tr-desc" placeholder="e.g. Monthly savings" {...form.register("description")} />
            </Field>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
              <Button type="submit" loading={mutation.isPending}>Record transfer</Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
