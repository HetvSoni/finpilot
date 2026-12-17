/**
 * Thin typed client for the FinPilot API. Authentication uses an httpOnly session
 * cookie set by the backend, so no token is ever stored in JavaScript.
 */
import type {
  Account, AdminOverview, PlaidImportResult, PlaidItem, PlaidStatus, BudgetDetail, BudgetMonth, Category, ChatMessage, Contribution, Conversation, CreditOverview,
  CreditPayment, Dashboard, DebtOverview, GoalSummary, GoalsOverview, HealthOverview, Institution, LoanSummary,
  Notification, Reminder, Repayment, RepaymentPlan, Transaction, TransactionPage, UpcomingPayment, User,
} from "@/types";

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string>;

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

type Query = Record<string, string | number | boolean | null | undefined>;

function qs(params?: Query): string {
  if (!params) return "";
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

async function request<T>(method: string, path: string, body?: unknown, params?: Query): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}${qs(params)}`, {
      method,
      credentials: "same-origin",
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Can't reach the FinPilot server. Is the backend running on port 8000?");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/")) onUnauthorized?.();
    let message = "Something went wrong. Please try again.";
    const fieldErrors: Record<string, string> = {};
    if (data?.detail) {
      if (typeof data.detail === "string") message = data.detail;
      else if (Array.isArray(data.detail)) {
        for (const err of data.detail) {
          const field = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : "form";
          const msg = String(err.msg ?? "Invalid value").replace(/^Value error, /, "");
          fieldErrors[String(field)] = msg;
        }
        message = Object.values(fieldErrors)[0] ?? "Please check the form for errors.";
      }
    }
    if (res.status === 429) message = "Too many attempts. Please wait a minute and try again.";
    throw new ApiError(res.status, message, fieldErrors);
  }
  return data as T;
}

const get = <T>(p: string, q?: Query) => request<T>("GET", p, undefined, q);
const post = <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {});
const patch = <T>(p: string, b: unknown) => request<T>("PATCH", p, b);
const del = <T = { message: string }>(p: string) => request<T>("DELETE", p);

type Msg = { message: string };

export const api = {
  auth: {
    me: () => get<User>("/auth/me"),
    login: (email: string, password: string) => post<User>("/auth/login", { email, password }),
    demo: () => post<User>("/auth/demo-login"),
    register: (body: { email: string; full_name: string; password: string }) => post<User>("/auth/register", body),
    logout: () => post<Msg>("/auth/logout"),
  },
  users: {
    update: (body: Partial<User["profile"]> & { full_name?: string }) => patch<User>("/users/me", body),
    changePassword: (current_password: string, new_password: string) =>
      post<Msg>("/users/me/password", { current_password, new_password }),
    resetDemo: () => post<Msg>("/users/me/reset-demo"),
  },
  plaid: {
    status: () => get<PlaidStatus>("/plaid/status"),
    linkToken: () => post<{ link_token: string }>("/plaid/link-token"),
    exchange: (body: { public_token: string; institution_id?: string | null; institution_name?: string | null }) =>
      post<PlaidImportResult>("/plaid/exchange", body),
    items: () => get<PlaidItem[]>("/plaid/items"),
    sync: (id: number) => post<PlaidImportResult>(`/plaid/items/${id}/sync`),
    remove: (id: number) => del(`/plaid/items/${id}`),
  },
  admin: {
    overview: () => get<AdminOverview>("/admin/overview"),
  },
  /** Plain links: the browser downloads the file using the same-origin session cookie. */
  exportUrls: {
    me: (format: "xlsx" | "csv") => `/api/export/me?format=${format}`,
    admin: (format: "xlsx" | "csv") => `/api/admin/export?format=${format}`,
  },
  dashboard: (period: string) => get<Dashboard>("/dashboard", { period }),
  health: () => get<HealthOverview>("/financial-health"),
  accounts: {
    list: () => get<Account[]>("/accounts"),
    get: (id: number) => get<Account>(`/accounts/${id}`),
    create: (body: unknown) => post<Account>("/accounts", body),
    update: (id: number, body: unknown) => patch<Account>(`/accounts/${id}`, body),
    remove: (id: number) => del(`/accounts/${id}`),
    institutions: () => get<Institution[]>("/accounts/institutions"),
    connect: (body: unknown) => post<Account>("/accounts/connect-simulated", body),
  },
  transactions: {
    list: (params: Query) => get<TransactionPage>("/transactions", params),
    create: (body: unknown) => post<Transaction>("/transactions", body),
    update: (id: number, body: unknown) => patch<Transaction>(`/transactions/${id}`, body),
    remove: (id: number) => del(`/transactions/${id}`),
    transfer: (body: unknown) => post<Transaction[]>("/transactions/transfer", body),
    categories: () => get<Category[]>("/transactions/categories"),
    createCategory: (body: unknown) => post<Category>("/transactions/categories", body),
    suggest: (description: string, type?: string) =>
      get<{ category_id: number | null; category_name: string | null }>("/transactions/suggest-category", { description, type }),
  },
  budgets: {
    month: (year: number, month: number) => get<BudgetMonth>("/budgets/month", { year, month }),
    create: (body: unknown) => post<BudgetDetail>("/budgets", body),
    update: (id: number, body: unknown) => patch<BudgetDetail>(`/budgets/${id}`, body),
    remove: (id: number) => del(`/budgets/${id}`),
    copy: (body: unknown) => post<BudgetDetail>("/budgets/copy", body),
  },
  credit: {
    overview: () => get<CreditOverview>("/credit/overview"),
    create: (body: unknown) => post("/credit/cards", body),
    update: (id: number, body: unknown) => patch(`/credit/cards/${id}`, body),
    remove: (id: number) => del(`/credit/cards/${id}`),
    payments: (id: number) => get<CreditPayment[]>(`/credit/cards/${id}/payments`),
    pay: (id: number, body: unknown) => post(`/credit/cards/${id}/payments`, body),
    removePayment: (id: number) => del(`/credit/payments/${id}`),
    transactions: (id: number) => get<Transaction[]>(`/credit/cards/${id}/transactions`),
  },
  debts: {
    list: () => get<DebtOverview>("/debts"),
    plan: (extra: number) => get<RepaymentPlan>("/debts/plan", { extra_payment: extra }),
    create: (body: unknown) => post<LoanSummary>("/debts", body),
    update: (id: number, body: unknown) => patch<LoanSummary>(`/debts/${id}`, body),
    remove: (id: number) => del(`/debts/${id}`),
    repayments: (id: number) => get<Repayment[]>(`/debts/${id}/repayments`),
    repay: (id: number, body: unknown) => post<LoanSummary>(`/debts/${id}/repayments`, body),
    removeRepayment: (id: number) => del(`/debts/repayments/${id}`),
  },
  goals: {
    list: () => get<GoalsOverview>("/goals"),
    create: (body: unknown) => post<GoalSummary>("/goals", body),
    update: (id: number, body: unknown) => patch<GoalSummary>(`/goals/${id}`, body),
    remove: (id: number) => del(`/goals/${id}`),
    contributions: (id: number) => get<Contribution[]>(`/goals/${id}/contributions`),
    contribute: (id: number, body: unknown) => post<GoalSummary>(`/goals/${id}/contributions`, body),
    removeContribution: (id: number) => del(`/goals/contributions/${id}`),
  },
  notifications: {
    list: () => get<{ unread: number; items: Notification[] }>("/notifications"),
    read: (id: number) => post<Msg>(`/notifications/${id}/read`),
    readAll: () => post<Msg>("/notifications/read-all"),
  },
  reminders: {
    list: () => get<Reminder[]>("/reminders"),
    upcoming: (days = 30) => get<UpcomingPayment[]>("/reminders/upcoming", { days }),
    create: (body: unknown) => post<Reminder>("/reminders", body),
    update: (id: number, body: unknown) => patch<Reminder>(`/reminders/${id}`, body),
    paid: (id: number) => post<Reminder>(`/reminders/${id}/paid`),
    remove: (id: number) => del(`/reminders/${id}`),
  },
  assistant: {
    suggestions: () => get<{ suggestions: string[]; starter: string[] }>("/ai-assistant/suggestions"),
    chat: (message: string, conversation_id?: number | null) =>
      post<{ conversation_id: number; user_message: ChatMessage; reply: ChatMessage }>("/ai-assistant/chat", {
        message,
        conversation_id: conversation_id ?? null,
      }),
    conversations: () => get<Conversation[]>("/ai-assistant/conversations"),
    conversation: (id: number) => get<{ id: number; title: string; messages: ChatMessage[] }>(`/ai-assistant/conversations/${id}`),
    remove: (id: number) => del(`/ai-assistant/conversations/${id}`),
  },
};
