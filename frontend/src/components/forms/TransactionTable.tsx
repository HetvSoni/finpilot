import { Lock, MoreHorizontal, Pencil, Repeat, Trash2 } from "lucide-react";
import * as React from "react";

import { CategoryIcon, ConfirmDialog, TxAmount } from "@/components/common";
import { TransactionDialog } from "@/components/forms/TransactionDialogs";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, Tooltip } from "@/components/ui/overlays";
import { Badge } from "@/components/ui/primitives";
import { useFinanceMutation } from "@/hooks/useFinance";
import { api } from "@/services/api";
import type { Transaction } from "@/types";
import { formatDate, label } from "@/utils/format";

export function TransactionTable({ rows, showAccount = true }: { rows: Transaction[]; showAccount?: boolean }) {
  const [editing, setEditing] = React.useState<Transaction | null>(null);
  const [deleting, setDeleting] = React.useState<Transaction | null>(null);
  const remove = useFinanceMutation((id: number) => api.transactions.remove(id), {
    success: (r) => (r as { message: string }).message,
    onSuccess: () => setDeleting(null),
  });

  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="border-b text-left text-xs font-medium uppercase tracking-wide text-muted-foreground">
              <th className="px-4 py-2.5 font-medium">Date</th>
              <th className="px-4 py-2.5 font-medium">Description</th>
              <th className="px-4 py-2.5 font-medium">Category</th>
              {showAccount && <th className="px-4 py-2.5 font-medium">Account</th>}
              <th className="px-4 py-2.5 text-right font-medium">Amount</th>
              <th className="w-12 px-2 py-2.5"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map((t) => {
              const transfer = t.type === "transfer_in" || t.type === "transfer_out";
              return (
                <tr key={t.id} className="group transition-colors hover:bg-accent/40">
                  <td className="whitespace-nowrap px-4 py-3 text-muted-foreground">{formatDate(t.date)}</td>
                  <td className="max-w-[280px] px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-medium">{t.description}</span>
                      {t.is_pending && <Badge variant="warning">Pending</Badge>}
                      {t.is_recurring && <Tooltip content={`Recurring · ${label(t.recurrence)}`}><Repeat className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-label="Recurring" /></Tooltip>}
                    </div>
                    {t.notes && <p className="truncate text-xs text-muted-foreground">{t.notes}</p>}
                  </td>
                  <td className="px-4 py-3">
                    <span className="flex items-center gap-2">
                      <CategoryIcon size="sm" icon={t.category_icon ?? (transfer ? "transfer" : null)} color={t.category_color ?? "#64748b"} />
                      <span className="truncate">{t.category_name ?? "Transfer"}</span>
                    </span>
                  </td>
                  {showAccount && (
                    <td className="px-4 py-3 text-muted-foreground">
                      <span className="block truncate">{t.account_name ?? t.credit_card_name}</span>
                      <span className="text-xs">{label(t.payment_method)}</span>
                    </td>
                  )}
                  <td className="px-4 py-3 text-right"><TxAmount t={t} /></td>
                  <td className="px-2 py-3 text-right">
                    {t.is_locked ? (
                      <Tooltip content={`Created by a ${t.source === "credit_payment" ? "card payment — manage it on the Credit page" : "loan repayment — manage it on the Debt page"}.`}>
                        <span className="inline-grid h-8 w-8 place-items-center text-muted-foreground"><Lock className="h-3.5 w-3.5" aria-label="Managed elsewhere" /></span>
                      </Tooltip>
                    ) : (
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${t.description}`}><MoreHorizontal /></Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          {!transfer && <DropdownMenuItem onSelect={() => setEditing(t)}><Pencil /> Edit</DropdownMenuItem>}
                          <DropdownMenuItem destructive onSelect={() => setDeleting(t)}><Trash2 /> Delete</DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <TransactionDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} transaction={editing} />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={deleting?.transfer_group ? "Delete this transfer?" : "Delete this transaction?"}
        description={deleting?.transfer_group
          ? "Both sides of the transfer will be removed and both account balances restored."
          : "The account balance, budget and dashboard will be recalculated. This can't be undone."}
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </>
  );
}
