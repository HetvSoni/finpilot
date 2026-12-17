import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, ApiError } from "@/services/api";

/**
 * All financial data is interconnected (a new expense changes balances, budgets,
 * the dashboard, health metrics and notifications), so after any successful
 * write we simply refetch every financial query. Calculations stay in the backend.
 */
export function useInvalidateAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
}

export function useFinanceMutation<TVars, TResult = unknown>(
  fn: (vars: TVars) => Promise<TResult>,
  opts: { success?: string | ((r: TResult) => string); onSuccess?: (r: TResult) => void; silent?: boolean } = {},
) {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => {
      invalidate();
      const msg = typeof opts.success === "function" ? opts.success(result) : opts.success;
      if (msg) toast.success(msg);
      opts.onSuccess?.(result);
    },
    onError: (err) => {
      if (!opts.silent) toast.error(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    },
  });
}

export const keys = {
  accounts: ["accounts"] as QueryKey,
  categories: ["categories"] as QueryKey,
  cards: ["credit"] as QueryKey,
  loans: ["debts"] as QueryKey,
  goals: ["goals"] as QueryKey,
};

export function useAccounts() {
  return useQuery({ queryKey: keys.accounts, queryFn: api.accounts.list });
}

export function useCategories() {
  return useQuery({ queryKey: keys.categories, queryFn: api.transactions.categories, staleTime: 5 * 60_000 });
}

export function useCreditOverview() {
  return useQuery({ queryKey: keys.cards, queryFn: api.credit.overview });
}
