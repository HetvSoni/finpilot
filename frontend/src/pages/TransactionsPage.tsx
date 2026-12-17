import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeftRight, ChevronLeft, ChevronRight, FilterX, Plus, ReceiptText, Search } from "lucide-react";
import * as React from "react";
import { useSearchParams } from "react-router-dom";

import { EmptyState, ErrorState, PageHeader } from "@/components/common";
import { TransactionDialog, TransferDialog } from "@/components/forms/TransactionDialogs";
import { TransactionTable } from "@/components/forms/TransactionTable";
import { Button } from "@/components/ui/button";
import { Card, Input, NativeSelect, Skeleton } from "@/components/ui/primitives";
import { useAccounts, useCategories, useCreditOverview } from "@/hooks/useFinance";
import { api } from "@/services/api";
import { money } from "@/utils/format";

const FILTER_KEYS = ["q", "type", "category_id", "source", "start_date", "end_date", "min_amount", "max_amount"] as const;

export default function TransactionsPage() {
  const [params, setParams] = useSearchParams();
  const [addOpen, setAddOpen] = React.useState(false);
  const [transferOpen, setTransferOpen] = React.useState(false);
  const [search, setSearch] = React.useState(params.get("q") ?? "");
  const { data: accounts = [] } = useAccounts();
  const { data: categories = [] } = useCategories();
  const { data: credit } = useCreditOverview();

  React.useEffect(() => {
    setSearch(params.get("q") ?? "");
  }, [params]);

  const get = (k: string) => params.get(k) ?? "";
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };

  React.useEffect(() => {
    const t = setTimeout(() => {
      if (search !== (params.get("q") ?? "")) set({ q: search });
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const page = Number(get("page") || 1);
  const sort = get("sort") || "date";
  const order = get("order") || "desc";
  const sourceVal = get("source");
  const query = {
    q: get("q"), type: get("type"), category_id: get("category_id"),
    account_id: sourceVal.startsWith("a:") ? sourceVal.slice(2) : "", credit_card_id: sourceVal.startsWith("c:") ? sourceVal.slice(2) : "",
    start_date: get("start_date"), end_date: get("end_date"), min_amount: get("min_amount"), max_amount: get("max_amount"),
    sort, order, page, page_size: 25,
  };
  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["transactions", query],
    queryFn: () => api.transactions.list(query),
    placeholderData: keepPreviousData,
  });
  const hasFilters = FILTER_KEYS.some((k) => params.get(k));

  return (
    <div className="animate-fade-in">
      <PageHeader
        title="Transactions"
        description="Every income and expense across your accounts and cards."
        actions={
          <>
            <Button variant="outline" onClick={() => setTransferOpen(true)}><ArrowLeftRight /> Transfer</Button>
            <Button onClick={() => setAddOpen(true)}><Plus /> Add transaction</Button>
          </>
        }
      />

      <Card className="mb-4 p-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.4fr_repeat(4,1fr)]">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search description or notes" className="pl-9" aria-label="Search transactions" />
          </div>
          <NativeSelect aria-label="Type" value={get("type")} onChange={(e) => set({ type: e.target.value })}>
            <option value="">All types</option>
            <option value="income">Income</option>
            <option value="expense">Expenses</option>
            <option value="transfer">Transfers & payments</option>
          </NativeSelect>
          <NativeSelect aria-label="Category" value={get("category_id")} onChange={(e) => set({ category_id: e.target.value })}>
            <option value="">All categories</option>
            <optgroup label="Expenses">{categories.filter((c) => c.type === "expense").map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</optgroup>
            <optgroup label="Income">{categories.filter((c) => c.type === "income").map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</optgroup>
          </NativeSelect>
          <NativeSelect aria-label="Account or card" value={sourceVal} onChange={(e) => set({ source: e.target.value })}>
            <option value="">All accounts & cards</option>
            {accounts.map((a) => <option key={a.id} value={`a:${a.id}`}>{a.name}</option>)}
            {credit?.cards.map((c) => <option key={c.id} value={`c:${c.id}`}>{c.name}</option>)}
          </NativeSelect>
          <NativeSelect aria-label="Sort by" value={`${sort}:${order}`} onChange={(e) => { const [s, o] = e.target.value.split(":"); set({ sort: s, order: o }); }}>
            <option value="date:desc">Newest first</option>
            <option value="date:asc">Oldest first</option>
            <option value="amount:desc">Amount: high to low</option>
            <option value="amount:asc">Amount: low to high</option>
            <option value="description:asc">Description A–Z</option>
            <option value="category:asc">Category A–Z</option>
          </NativeSelect>
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="text-xs text-muted-foreground">From<Input type="date" className="mt-1 h-8 w-40" value={get("start_date")} onChange={(e) => set({ start_date: e.target.value })} /></label>
          <label className="text-xs text-muted-foreground">To<Input type="date" className="mt-1 h-8 w-40" value={get("end_date")} onChange={(e) => set({ end_date: e.target.value })} /></label>
          <label className="text-xs text-muted-foreground">Min $<Input type="number" min="0" className="mt-1 h-8 w-28" value={get("min_amount")} onChange={(e) => set({ min_amount: e.target.value })} /></label>
          <label className="text-xs text-muted-foreground">Max $<Input type="number" min="0" className="mt-1 h-8 w-28" value={get("max_amount")} onChange={(e) => set({ max_amount: e.target.value })} /></label>
          {hasFilters && (
            <Button variant="ghost" size="sm" onClick={() => { setSearch(""); setParams({}, { replace: true }); }}><FilterX /> Clear filters</Button>
          )}
          {data && (
            <div className="ml-auto flex flex-wrap gap-4 text-sm">
              <span className="text-muted-foreground">Income <span className="tabular font-medium text-positive">{money(data.totals.income)}</span></span>
              <span className="text-muted-foreground">Expenses <span className="tabular font-medium text-foreground">{money(data.totals.expenses)}</span></span>
              <span className="text-muted-foreground">Net <span className="tabular font-medium text-foreground">{money(data.totals.net, { sign: true })}</span></span>
            </div>
          )}
        </div>
      </Card>

      <Card className={isFetching && !isLoading ? "opacity-70 transition-opacity" : ""}>
        {isLoading ? (
          <div className="space-y-2 p-4">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-11" />)}</div>
        ) : error ? (
          <div className="p-4"><ErrorState error={error} onRetry={refetch} /></div>
        ) : !data?.items.length ? (
          <div className="p-4">
            <EmptyState icon={ReceiptText} title={hasFilters ? "No transactions match your filters" : "No transactions yet"}
              description={hasFilters ? "Try clearing or adjusting the filters." : accounts.length ? "Add your first income or expense to start tracking." : "Add a bank account first, then record transactions."}
              action={hasFilters ? <Button variant="outline" onClick={() => setParams({}, { replace: true })}>Clear filters</Button> : <Button onClick={() => setAddOpen(true)}><Plus /> Add transaction</Button>} />
          </div>
        ) : (
          <>
            <TransactionTable rows={data.items} />
            <div className="flex items-center justify-between border-t px-4 py-3 text-sm text-muted-foreground">
              <span>{(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} of {data.total}</span>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => set({ page: String(page - 1) })}><ChevronLeft /> Previous</Button>
                <span>Page {data.page} of {data.pages}</span>
                <Button variant="outline" size="sm" disabled={page >= data.pages} onClick={() => set({ page: String(page + 1) })}>Next <ChevronRight /></Button>
              </div>
            </div>
          </>
        )}
      </Card>

      <TransactionDialog open={addOpen} onOpenChange={setAddOpen} />
      <TransferDialog open={transferOpen} onOpenChange={setTransferOpen} />
    </div>
  );
}
