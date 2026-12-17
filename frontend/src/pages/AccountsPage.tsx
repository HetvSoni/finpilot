import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftRight, Building2, CheckCircle2, Link2, MoreHorizontal, Pencil, PiggyBank, Plus, ShieldCheck, Trash2, Wallet } from "lucide-react";
import * as React from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";

import { ConfirmDialog, DemoNote, EmptyState, ErrorState, Field, LoadingGrid, PageHeader, StatCard } from "@/components/common";
import { TransferDialog } from "@/components/forms/TransactionDialogs";
import { PlaidConnectButton, PlaidItemsPanel } from "@/components/plaid/PlaidConnect";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DropdownMenu, DropdownMenuContent,
  DropdownMenuItem, DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Badge, Card, Input, NativeSelect, Textarea } from "@/components/ui/primitives";
import { useAccounts, useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { Account, Institution } from "@/types";
import { cn } from "@/utils/cn";
import { label, money } from "@/utils/format";

const accountSchema = z.object({
  name: z.string().trim().min(1, "Enter an account name.").max(120),
  account_type: z.enum(["checking", "savings"]),
  institution: z.string().trim().min(1, "Enter the bank or institution.").max(120),
  account_number_mask: z.string().trim().regex(/^(\d{4})?$/, "Enter exactly 4 digits, or leave blank.").optional(),
  opening_balance: z.coerce.number({ invalid_type_error: "Enter a balance." }).min(-100_000_000).max(100_000_000),
  notes: z.string().max(1000).optional(),
});
type AccountForm = z.infer<typeof accountSchema>;

export function AccountDialog({ open, onOpenChange, account }: { open: boolean; onOpenChange: (o: boolean) => void; account?: Account | null }) {
  const editing = !!account;
  const form = useForm<AccountForm>({ resolver: zodResolver(accountSchema) });
  React.useEffect(() => {
    if (open) {
      form.reset(account
        ? { name: account.name, account_type: account.account_type, institution: account.institution, account_number_mask: account.account_number_mask ?? "", opening_balance: account.opening_balance, notes: account.notes ?? "" }
        : { name: "", account_type: "checking", institution: "", account_number_mask: "", opening_balance: 0, notes: "" });
    }
  }, [open, account, form]);
  const mutation = useFinanceMutation(
    (body: Record<string, unknown>) => (editing ? api.accounts.update(account!.id, body) : api.accounts.create(body)),
    { success: editing ? "Account updated." : "Account added.", onSuccess: () => onOpenChange(false) },
  );
  const e = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{editing ? "Edit account" : "Add a bank account"}</DialogTitle>
          <DialogDescription>Enter details manually. FinPilot never asks for your banking password.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((v) => mutation.mutate({ ...v, account_number_mask: v.account_number_mask || null, notes: v.notes?.trim() || null }))}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Account name" htmlFor="acc-name" error={e.name?.message}>
              <Input id="acc-name" placeholder="e.g. Everyday Checking" aria-invalid={!!e.name} {...form.register("name")} />
            </Field>
            <Field label="Type" htmlFor="acc-type">
              <NativeSelect id="acc-type" {...form.register("account_type")}>
                <option value="checking">Checking</option>
                <option value="savings">Savings</option>
              </NativeSelect>
            </Field>
            <Field label="Bank / institution" htmlFor="acc-inst" error={e.institution?.message}>
              <Input id="acc-inst" placeholder="e.g. My Credit Union" aria-invalid={!!e.institution} {...form.register("institution")} />
            </Field>
            <Field label="Last 4 digits (optional)" htmlFor="acc-mask" error={e.account_number_mask?.message}>
              <Input id="acc-mask" inputMode="numeric" maxLength={4} placeholder="1234" aria-invalid={!!e.account_number_mask} {...form.register("account_number_mask")} />
            </Field>
          </div>
          <Field label={editing ? "Opening balance" : "Current balance"} htmlFor="acc-bal" error={e.opening_balance?.message}
            hint={editing ? "The balance before any transactions recorded in FinPilot. Changing it recalculates the current balance." : "Your balance today. Future transactions will adjust it automatically."}>
            <Input id="acc-bal" type="number" step="0.01" aria-invalid={!!e.opening_balance} {...form.register("opening_balance")} />
          </Field>
          <Field label="Notes (optional)" htmlFor="acc-notes">
            <Textarea id="acc-notes" rows={2} {...form.register("notes")} />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={mutation.isPending}>{editing ? "Save changes" : "Add account"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ConnectDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { data: institutions = [] } = useQuery({ queryKey: ["institutions"], queryFn: api.accounts.institutions, enabled: open, staleTime: Infinity });
  const [step, setStep] = React.useState(0);
  const [inst, setInst] = React.useState<Institution | null>(null);
  const [template, setTemplate] = React.useState<string | null>(null);
  const [consent, setConsent] = React.useState(false);
  React.useEffect(() => {
    if (open) { setStep(0); setInst(null); setTemplate(null); setConsent(false); }
  }, [open]);
  const mutation = useFinanceMutation((body: unknown) => api.accounts.connect(body), {
    success: (a) => `${(a as Account).name} connected (simulated) with sample transactions.`,
    onSuccess: () => setStep(3),
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Connect a bank (simulated)</DialogTitle>
          <DialogDescription>Choose a fictional demo institution. No real bank, login or credentials are involved.</DialogDescription>
        </DialogHeader>
        <ol className="flex items-center gap-2 text-xs font-medium text-muted-foreground" aria-label="Steps">
          {["Institution", "Account", "Confirm"].map((s, i) => (
            <li key={s} className={cn("flex items-center gap-1.5", step >= i && "text-primary")}>
              <span className={cn("grid h-5 w-5 place-items-center rounded-full border text-[10px]", step >= i ? "border-primary bg-primary text-white" : "")}>{i + 1}</span>
              {s}
              {i < 2 && <span className="mx-1 h-px w-6 bg-border" />}
            </li>
          ))}
        </ol>

        {step === 0 && (
          <div className="grid gap-2 sm:grid-cols-2">
            {institutions.map((i) => (
              <button key={i.id} type="button" onClick={() => { setInst(i); setStep(1); }}
                className="flex items-center gap-3 rounded-lg border p-3 text-left transition-colors hover:border-primary/40 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                <span className="grid h-9 w-9 place-items-center rounded-lg text-white" style={{ background: i.color }}><Building2 className="h-4 w-4" /></span>
                <span className="text-sm font-medium">{i.name}</span>
              </button>
            ))}
          </div>
        )}

        {step === 1 && inst && (
          <div className="space-y-2">
            <p className="text-sm text-muted-foreground">Sample accounts available at <span className="font-medium text-foreground">{inst.name}</span>:</p>
            {inst.accounts.map((a) => (
              <label key={a.id} className={cn("flex cursor-pointer items-center justify-between gap-3 rounded-lg border p-3 transition-colors", template === a.id ? "border-primary bg-primary/5" : "hover:bg-accent/50")}>
                <span className="flex items-center gap-3">
                  <input type="radio" name="tpl" className="accent-[hsl(var(--primary))]" checked={template === a.id} onChange={() => setTemplate(a.id)} />
                  <span><span className="block text-sm font-medium">{a.name}</span><span className="text-xs text-muted-foreground">{label(a.type)}</span></span>
                </span>
                <span className="tabular text-sm font-medium">{money(Number(a.balance))}</span>
              </label>
            ))}
            <DialogFooter>
              <Button variant="outline" onClick={() => setStep(0)}>Back</Button>
              <Button disabled={!template} onClick={() => setStep(2)}>Continue</Button>
            </DialogFooter>
          </div>
        )}

        {step === 2 && inst && template && (
          <div className="space-y-4">
            <div className="rounded-lg border bg-secondary/50 p-4 text-sm">
              <p className="flex items-center gap-2 font-medium"><ShieldCheck className="h-4 w-4 text-positive" /> This is a simulated connection</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">
                <li>{inst.name} is a fictional institution created for this demo.</li>
                <li>FinPilot will create the account with a sample balance and about two months of sample transactions.</li>
                <li>Transactions are categorized automatically using keyword rules.</li>
              </ul>
            </div>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-0.5 accent-[hsl(var(--primary))]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              I understand this uses fictional demo data and no real bank is connected.
            </label>
            <DialogFooter>
              <Button variant="outline" onClick={() => setStep(1)}>Back</Button>
              <Button disabled={!consent} loading={mutation.isPending}
                onClick={() => mutation.mutate({ institution_id: inst.id, account_template_id: template, consent })}>
                <Link2 /> Connect account
              </Button>
            </DialogFooter>
          </div>
        )}

        {step === 3 && (
          <div className="flex flex-col items-center py-4 text-center">
            <CheckCircle2 className="h-10 w-10 text-positive" />
            <p className="mt-3 font-medium">Account connected</p>
            <p className="mt-1 text-sm text-muted-foreground">Sample transactions were imported and categorized. Your dashboard and budgets have been updated.</p>
            <Button className="mt-5" onClick={() => onOpenChange(false)}>Done</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default function AccountsPage() {
  const { data: accounts, isLoading, error, refetch } = useAccounts();
  const [adding, setAdding] = React.useState(false);
  const [connecting, setConnecting] = React.useState(false);
  const [transfer, setTransfer] = React.useState(false);
  const [editing, setEditing] = React.useState<Account | null>(null);
  const [deleting, setDeleting] = React.useState<Account | null>(null);
  const remove = useFinanceMutation((id: number) => api.accounts.remove(id), {
    success: (r) => (r as { message: string }).message, onSuccess: () => setDeleting(null),
  });

  const total = accounts?.reduce((s, a) => s + a.current_balance, 0) ?? 0;
  const checking = accounts?.filter((a) => a.account_type === "checking").reduce((s, a) => s + a.current_balance, 0) ?? 0;
  const savings = accounts?.filter((a) => a.account_type === "savings").reduce((s, a) => s + a.current_balance, 0) ?? 0;

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Accounts"
        description="Your checking and savings accounts. Balances update from your transactions."
        actions={
          <>
            <Button variant="outline" onClick={() => setTransfer(true)} disabled={(accounts?.length ?? 0) < 2}><ArrowLeftRight /> Transfer</Button>
            <Button variant="outline" onClick={() => setConnecting(true)}><Link2 /> Connect bank (demo)</Button>
            <Button onClick={() => setAdding(true)}><Plus /> Add account</Button>
          </>
        }
      />
      {isLoading ? <LoadingGrid cards={3} rows={1} /> : error ? <ErrorState error={error} onRetry={refetch} /> : !accounts?.length ? (
        <EmptyState icon={Wallet} title="No accounts yet" description="Add a checking or savings account manually, or simulate connecting one from a fictional demo bank."
          action={<div className="flex flex-wrap justify-center gap-2"><Button onClick={() => setAdding(true)}><Plus /> Add account</Button><Button variant="outline" onClick={() => setConnecting(true)}>Connect bank (demo)</Button><PlaidConnectButton /></div>} />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard label="Total balance" value={money(total)} icon={Wallet} hint={`${accounts.length} account${accounts.length === 1 ? "" : "s"}`} />
            <StatCard label="Checking" value={money(checking)} icon={Building2} hint="For everyday spending" />
            <StatCard label="Savings" value={money(savings)} icon={PiggyBank} tone="positive" hint="Set aside for goals and emergencies" />
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {accounts.map((a) => (
              <Card key={a.id} className="group relative flex flex-col p-5 transition-shadow hover:shadow-lift">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span className={cn("grid h-10 w-10 place-items-center rounded-lg", a.account_type === "savings" ? "bg-positive-soft text-positive" : "bg-primary/10 text-primary")}>
                      {a.account_type === "savings" ? <PiggyBank className="h-5 w-5" /> : <Building2 className="h-5 w-5" />}
                    </span>
                    <div>
                      <Link to={`/accounts/${a.id}`} className="font-medium after:absolute after:inset-0 hover:underline">{a.name}</Link>
                      <p className="text-xs text-muted-foreground">{a.institution}{a.account_number_mask && ` ·••• ${a.account_number_mask}`}</p>
                    </div>
                  </div>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon-sm" className="relative z-10" aria-label={`Actions for ${a.name}`}><MoreHorizontal /></Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onSelect={() => setEditing(a)}><Pencil /> Edit</DropdownMenuItem>
                      <DropdownMenuItem destructive onSelect={() => setDeleting(a)}><Trash2 /> Delete</DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
                <p className="tabular mt-5 text-2xl font-semibold tracking-tight">{money(a.current_balance)}</p>
                <div className="mt-1 flex items-center justify-between text-xs text-muted-foreground">
                  <span>Available {money(a.available_balance)}</span>
                  <span>{a.transaction_count} transactions</span>
                </div>
                <div className="mt-4 flex flex-wrap gap-1.5">
                  <Badge variant="secondary">{label(a.account_type)}</Badge>
                  {a.plaid_account_id ? <Badge variant="default"><Link2 className="h-3 w-3" /> Plaid Sandbox</Badge>
                    : a.is_simulated_connection && <Badge variant="default"><Link2 className="h-3 w-3" /> Simulated connection</Badge>}
                </div>
              </Card>
            ))}
          </div>
          <PlaidItemsPanel />
          <DemoNote>Bank connections use fictional demo institutions or Plaid's Sandbox test banks. FinPilot never asks for or stores real banking passwords.</DemoNote>
        </div>
      )}
      <AccountDialog open={adding} onOpenChange={setAdding} />
      <AccountDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} account={editing} />
      <ConnectDialog open={connecting} onOpenChange={setConnecting} />
      <TransferDialog open={transfer} onOpenChange={setTransfer} />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={`Delete ${deleting?.name ?? "account"}?`}
        description={<>This permanently deletes the account and its {deleting?.transaction_count ?? 0} transactions. Transfers with your other accounts are removed on both sides so balances stay consistent.</>}
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </div>
  );
}
