import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowLeftRight, Building2, ChevronLeft, ChevronRight, Pencil, Plus, ReceiptText } from "lucide-react";
import * as React from "react";
import { Link, useParams } from "react-router-dom";

import { EmptyState, ErrorState, LoadingGrid, StatCard } from "@/components/common";
import { TransactionDialog, TransferDialog } from "@/components/forms/TransactionDialogs";
import { TransactionTable } from "@/components/forms/TransactionTable";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { AccountDialog } from "@/pages/AccountsPage";
import { api } from "@/services/api";
import { formatDate, label, money } from "@/utils/format";

export default function AccountDetailPage() {
  const id = Number(useParams().id);
  const [page, setPage] = React.useState(1);
  const [adding, setAdding] = React.useState(false);
  const [editing, setEditing] = React.useState(false);
  const [transfer, setTransfer] = React.useState(false);
  const { data: acct, isLoading, error, refetch } = useQuery({ queryKey: ["accounts", id], queryFn: () => api.accounts.get(id), enabled: Number.isFinite(id) });
  const { data: txs } = useQuery({
    queryKey: ["transactions", { account_id: id, page }],
    queryFn: () => api.transactions.list({ account_id: id, page, page_size: 20 }),
    enabled: !!acct,
    placeholderData: keepPreviousData,
  });

  if (isLoading) return <LoadingGrid cards={3} rows={1} />;
  if (error || !acct) return <ErrorState error={error ?? new Error("Account not found.")} onRetry={refetch} />;

  const pending = acct.current_balance - acct.available_balance;
  return (
    <div className="animate-fade-in space-y-6">
      <div>
        <Link to="/accounts" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="h-4 w-4" /> All accounts</Link>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <span className="grid h-11 w-11 place-items-center rounded-lg bg-primary/10 text-primary"><Building2 className="h-5 w-5" /></span>
            <div>
              <h1 className="text-2xl font-semibold tracking-tight">{acct.name}</h1>
              <p className="text-sm text-muted-foreground">{acct.institution}{acct.account_number_mask && ` · ••• ${acct.account_number_mask}`} · {label(acct.account_type)}
                {acct.is_simulated_connection && <Badge className="ml-2">Simulated connection</Badge>}</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setEditing(true)}><Pencil /> Edit</Button>
            <Button variant="outline" onClick={() => setTransfer(true)}><ArrowLeftRight /> Transfer</Button>
            <Button onClick={() => setAdding(true)}><Plus /> Add transaction</Button>
          </div>
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Current balance" value={money(acct.current_balance)} hint="Posted transactions only" />
        <StatCard label="Available balance" value={money(acct.available_balance)} hint={pending > 0 ? `${money(pending)} held by pending transactions` : "No pending transactions"} />
        <StatCard label="Opening balance" value={money(acct.opening_balance)} hint={`Added ${formatDate(acct.created_at.slice(0, 10))} · ${acct.transaction_count} transactions`} />
      </div>
      {acct.notes && <p className="text-sm text-muted-foreground">{acct.notes}</p>}
      <Card>
        <CardHeader>
          <CardTitle>Transaction history</CardTitle>
          <CardDescription>Income, expenses and transfers for this account</CardDescription>
        </CardHeader>
        {!txs?.items.length ? (
          <div className="p-5 pt-0"><EmptyState icon={ReceiptText} title="No transactions yet" action={<Button onClick={() => setAdding(true)}><Plus /> Add transaction</Button>} /></div>
        ) : (
          <>
            <TransactionTable rows={txs.items} showAccount={false} />
            {txs.pages > 1 && (
              <div className="flex items-center justify-end gap-2 border-t px-4 py-3 text-sm text-muted-foreground">
                <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft /> Previous</Button>
                <span>Page {txs.page} of {txs.pages}</span>
                <Button variant="outline" size="sm" disabled={page >= txs.pages} onClick={() => setPage(page + 1)}>Next <ChevronRight /></Button>
              </div>
            )}
          </>
        )}
      </Card>
      <TransactionDialog open={adding} onOpenChange={setAdding} defaultAccountId={acct.id} />
      <AccountDialog open={editing} onOpenChange={setEditing} account={acct} />
      <TransferDialog open={transfer} onOpenChange={setTransfer} defaultFrom={acct.id} />
    </div>
  );
}
