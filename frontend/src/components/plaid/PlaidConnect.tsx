import { useQuery } from "@tanstack/react-query";
import { FlaskConical, Landmark, RefreshCw, Unlink } from "lucide-react";
import * as React from "react";
import { usePlaidLink } from "react-plaid-link";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Badge, Card } from "@/components/ui/primitives";
import { useFinanceMutation, useInvalidateAll } from "@/hooks/useFinance";
import { api, ApiError } from "@/services/api";
import type { PlaidImportResult } from "@/types";
import { formatDate } from "@/utils/format";

export function usePlaidStatus() {
  return useQuery({ queryKey: ["plaid", "status"], queryFn: api.plaid.status, staleTime: 5 * 60_000 });
}

function summary(r: PlaidImportResult) {
  const i = r.imported;
  const parts = [
    i.accounts && `${i.accounts} account${i.accounts > 1 ? "s" : ""}`,
    i.credit_cards && `${i.credit_cards} credit card${i.credit_cards > 1 ? "s" : ""}`,
    i.loans && `${i.loans} loan${i.loans > 1 ? "s" : ""}`,
    `${i.transactions_added} transaction${i.transactions_added === 1 ? "" : "s"}`,
  ].filter(Boolean);
  return parts.join(", ");
}

/** Opens Plaid Link (Sandbox). Renders nothing when the server has no Plaid keys configured. */
export function PlaidConnectButton() {
  const { data: status } = usePlaidStatus();
  const invalidateAll = useInvalidateAll();
  const [token, setToken] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const { open, ready } = usePlaidLink({
    token,
    onSuccess: async (public_token, metadata) => {
      setToken(null);
      const t = toast.loading(`Importing from ${metadata.institution?.name ?? "the bank"}…`);
      try {
        const r = await api.plaid.exchange({
          public_token,
          institution_id: metadata.institution?.institution_id ?? null,
          institution_name: metadata.institution?.name ?? null,
        });
        toast.success(`Linked ${r.item.institution_name}: imported ${summary(r)}.`, { id: t });
        invalidateAll();
      } catch (e) {
        toast.error(e instanceof ApiError ? e.message : "Couldn't import from Plaid.", { id: t });
      } finally {
        setBusy(false);
      }
    },
    onExit: () => { setToken(null); setBusy(false); },
  });

  React.useEffect(() => {
    if (token && ready) open();
  }, [token, ready, open]);

  if (!status?.enabled) return null;

  const start = async () => {
    setBusy(true);
    try {
      const { link_token } = await api.plaid.linkToken();
      toast.info(`Plaid Sandbox: pick any bank, then sign in with ${status.test_credentials?.username} / ${status.test_credentials?.password}`, { duration: 12000 });
      setToken(link_token);
    } catch (e) {
      setBusy(false);
      toast.error(e instanceof ApiError ? e.message : "Couldn't start Plaid Link.");
    }
  };

  return (
    <Button variant="outline" onClick={start} loading={busy}>
      {!busy && <Landmark />} Connect with Plaid (Sandbox)
    </Button>
  );
}

/** Linked Plaid institutions with sync / unlink actions. */
export function PlaidItemsPanel() {
  const { data: status } = usePlaidStatus();
  const { data: items = [] } = useQuery({ queryKey: ["plaid", "items"], queryFn: api.plaid.items, enabled: !!status?.enabled });
  const [unlinking, setUnlinking] = React.useState<number | null>(null);
  const sync = useFinanceMutation((id: number) => api.plaid.sync(id), {
    success: (r) => `Synced: ${summary(r as PlaidImportResult)} new.`,
  });
  const remove = useFinanceMutation((id: number) => api.plaid.remove(id), {
    success: "Plaid connection removed. Imported data was kept.", onSuccess: () => setUnlinking(null),
  });

  if (!status?.enabled) return null;
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="flex items-center gap-2 font-medium"><FlaskConical className="h-4 w-4 text-primary" /> Plaid Sandbox connections</p>
          <p className="text-xs text-muted-foreground">
            Fake banks from Plaid's free test environment. Test login: <span className="font-medium text-foreground">{status.test_credentials?.username}</span> / <span className="font-medium text-foreground">{status.test_credentials?.password}</span>.
            One link fills Accounts, Credit, Debt and Transactions.
          </p>
        </div>
        <PlaidConnectButton />
      </div>
      {items.length > 0 && (
        <ul className="mt-4 divide-y">
          {items.map((i) => (
            <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <p className="text-sm font-medium">{i.institution_name} <Badge variant="secondary" className="ml-1">Sandbox</Badge></p>
                <p className="text-xs text-muted-foreground">
                  {i.accounts} accounts · {i.credit_cards} cards · {i.loans} loans · {i.transactions} transactions
                  {i.last_synced_at && ` · synced ${formatDate(i.last_synced_at.slice(0, 10), "short")}`}
                </p>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" loading={sync.isPending && sync.variables === i.id} onClick={() => sync.mutate(i.id)}><RefreshCw /> Sync now</Button>
                <Button variant="ghost" size="sm" onClick={() => setUnlinking(i.id)}><Unlink /> Unlink</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={unlinking !== null} onOpenChange={(o) => !o && setUnlinking(null)} title="Unlink this bank?"
        description="FinPilot stops syncing it. Accounts, cards, loans and transactions already imported are kept."
        confirmLabel="Unlink" loading={remove.isPending} onConfirm={() => unlinking !== null && remove.mutate(unlinking)} />
    </Card>
  );
}
