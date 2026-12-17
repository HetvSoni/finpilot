export interface Profile {
  currency: string;
  occupation: string | null;
  budget_warning_threshold: number;
  notify_budget_alerts: boolean;
  notify_payment_reminders: boolean;
  reminder_days_before: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  is_demo: boolean;
  is_admin: boolean;
  created_at: string;
  profile: Profile | null;
}

export interface Account {
  id: number;
  name: string;
  account_type: "checking" | "savings";
  institution: string;
  account_number_mask: string | null;
  opening_balance: number;
  current_balance: number;
  available_balance: number;
  is_simulated_connection: boolean;
  plaid_account_id: string | null;
  notes: string | null;
  created_at: string;
  transaction_count: number;
}

export interface Category {
  id: number;
  name: string;
  type: "income" | "expense";
  icon: string;
  color: string;
  is_system: boolean;
  is_discretionary: boolean;
}

export type TxType = "income" | "expense" | "transfer_in" | "transfer_out";

export interface Transaction {
  id: number;
  description: string;
  amount: number;
  type: TxType;
  category_id: number | null;
  category_name: string | null;
  category_color: string | null;
  category_icon: string | null;
  date: string;
  account_id: number | null;
  account_name: string | null;
  credit_card_id: number | null;
  credit_card_name: string | null;
  notes: string | null;
  payment_method: string;
  is_recurring: boolean;
  recurrence: string | null;
  is_pending: boolean;
  transfer_group: string | null;
  source: string;
  is_locked: boolean;
  created_at: string;
}

export interface TransactionPage {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
  totals: { income: number; expenses: number; net: number };
}

export interface CategoryAmount {
  category_id: number | null;
  name: string;
  color: string;
  icon: string;
  amount: number;
  count: number;
  percent: number;
}

export interface SeriesPoint {
  key: string;
  label: string;
  income: number;
  expenses: number;
  net: number;
}

export type BudgetStatus = "healthy" | "warning" | "exceeded";

export interface BudgetItem {
  id: number;
  category_id: number;
  category: string;
  color: string;
  icon: string;
  limit: number;
  spent: number;
  remaining: number;
  percent_used: number;
  status: BudgetStatus;
}

export interface BudgetDetail {
  id: number;
  year: number;
  month: number;
  label: string;
  name: string;
  notes: string | null;
  items: BudgetItem[];
  unbudgeted: { category_id: number | null; category: string; color: string; spent: number }[];
  totals: {
    limit: number;
    spent: number;
    remaining: number;
    percent_used: number;
    status: BudgetStatus;
    income: number;
    all_expenses: number;
    unallocated_income: number;
  };
  month_progress_percent: number;
  warning_threshold: number;
  counts: Record<BudgetStatus, number>;
}

export interface SavingsSuggestion {
  category: string;
  average_monthly: number;
  suggested_reduction: number;
  monthly_savings: number;
  annual_savings: number;
  message: string;
}

export interface BudgetMonth {
  budget: BudgetDetail | null;
  history: { key: string; label: string; planned: number; actual: number; has_budget: boolean }[];
  spending_by_category: CategoryAmount[];
  suggestions: SavingsSuggestion[];
  previous_exists: boolean;
}

export interface UpcomingPayment {
  key: string;
  source: "reminder" | "credit_card" | "loan";
  source_id: number;
  title: string;
  amount: number | null;
  full_balance?: number;
  due_date: string;
  days_until: number;
  status: "upcoming" | "paid" | "overdue";
  link: string;
}

export interface Insight {
  id: number;
  title: string;
  message: string;
  severity: "info" | "success" | "warning" | "critical";
  link: string | null;
  kind: string;
}

export interface GoalSummary {
  id: number;
  name: string;
  goal_type: string;
  description: string | null;
  target_amount: number;
  initial_amount: number;
  current_amount: number;
  remaining_amount: number;
  progress_percent: number;
  target_date: string;
  months_remaining: number;
  monthly_contribution: number;
  required_monthly: number;
  monthly_gap: number;
  estimated_completion_date: string | null;
  status: "completed" | "on_track" | "behind" | "no_plan";
  is_past_due: boolean;
  last_contribution_date: string | null;
  contributed_this_month: number;
}

export interface Dashboard {
  period: { kind: "month" | "quarter" | "year"; label: string; start: string; end: string; compare_label: string };
  summary: {
    total_balance: number;
    checking: number;
    savings_balance: number;
    income: number;
    expenses: number;
    net_savings: number;
    savings_rate: number | null;
    income_change: number | null;
    expenses_change: number | null;
    total_debt: number;
    loan_debt: number;
    credit_card_balance: number;
    credit_limit: number;
    credit_utilization: number | null;
    net_worth: number;
  };
  series: SeriesPoint[];
  spending_trend: { day: number; current?: number; previous?: number }[];
  spending_breakdown: CategoryAmount[];
  budget: {
    totals: BudgetDetail["totals"];
    items: BudgetItem[];
    counts: Record<BudgetStatus, number>;
    label: string;
    month_progress_percent: number;
  } | null;
  goals: { items: GoalSummary[]; saved: number; target: number; progress_percent: number; count: number };
  recent_transactions: Transaction[];
  upcoming_payments: UpcomingPayment[];
  insights: Insight[];
  is_empty: boolean;
}

export interface CreditCardSummary {
  id: number;
  name: string;
  issuer: string;
  last4: string | null;
  credit_limit: number;
  current_balance: number;
  available_credit: number;
  utilization: number;
  utilization_rating: "excellent" | "good" | "fair" | "high";
  utilization_note: string;
  apr: number;
  statement_day: number;
  due_day: number;
  next_due_date: string;
  days_until_due: number;
  minimum_payment: number;
  paid_this_cycle: number;
  is_paid_this_cycle: boolean;
  monthly_interest_estimate: number;
  reminder_enabled: boolean;
  notes: string | null;
}

export interface SimulatedScore {
  available: boolean;
  message?: string;
  score?: number;
  band?: string;
  disclaimer?: string;
  formula?: string;
  factors?: { name: string; impact: number; detail: string }[];
}

export interface CreditOverview {
  cards: CreditCardSummary[];
  totals: {
    credit_limit: number;
    balance: number;
    available: number;
    utilization: number;
    utilization_rating: string;
    utilization_note: string;
    minimum_due: number;
  };
  simulated_score: SimulatedScore;
}

export interface CreditPayment {
  id: number;
  credit_card_id: number;
  account_id: number | null;
  account_name: string | null;
  amount: number;
  date: string;
  notes: string | null;
}

export interface LoanSummary {
  id: number;
  name: string;
  loan_type: "student" | "personal" | "car" | "home" | "other";
  lender: string | null;
  original_amount: number;
  opening_balance: number;
  current_balance: number;
  interest_rate: number;
  monthly_payment: number;
  due_day: number;
  next_due_date: string | null;
  start_date: string;
  expected_payoff_date: string | null;
  estimated_payoff_date: string | null;
  months_remaining: number | null;
  projected_interest: number | null;
  payment_covers_interest: boolean;
  monthly_interest_now: number;
  progress_percent: number;
  amount_paid_off: number;
  last_payment_date: string | null;
  reminder_enabled: boolean;
  notes: string | null;
  is_paid_off: boolean;
}

export interface DebtOverview {
  loans: LoanSummary[];
  totals: {
    loan_balance: number;
    credit_card_balance: number;
    total_debt: number;
    monthly_payments: number;
    original_total: number;
    paid_off_total: number;
    progress_percent: number;
    loans_debt_free_date: string | null;
  };
}

export interface Repayment {
  id: number;
  loan_id: number;
  account_id: number | null;
  account_name: string | null;
  amount: number;
  principal_amount: number;
  interest_amount: number;
  date: string;
  notes: string | null;
}

export interface PlanResult {
  strategy: string;
  monthly_budget: number;
  months_to_debt_free: number | null;
  debt_free_date: string | null;
  total_interest: number;
  payoff_order: { id: string; name: string; month: number; date: string }[];
  timeline: { month: number; label: string; balance: number }[];
  completed: boolean;
  interest_saved_vs_minimum?: number;
  months_saved_vs_minimum?: number;
}

export interface RepaymentPlan {
  extra_payment: number;
  debts: { id: string; name: string; kind: string; balance: number; apr: number; minimum_payment: number }[];
  plans: Record<"minimum" | "snowball" | "avalanche", PlanResult>;
  recommendation?: "snowball" | "avalanche";
  explanations?: Record<string, string>;
  assumptions: string[];
}

export interface GoalsOverview {
  goals: GoalSummary[];
  totals: { saved: number; target: number; progress_percent: number; on_track: number; count: number };
  affordability: {
    average_income: number;
    average_expenses: number;
    average_surplus: number;
    required_monthly_total: number;
    planned_monthly_total: number;
    verdict: "affordable" | "stretch" | "shortfall" | "unknown";
    message: string;
    months_analyzed: number;
  };
}

export interface Contribution {
  id: number;
  goal_id: number;
  amount: number;
  date: string;
  note: string | null;
}

export interface HealthMetric {
  key: string;
  label: string;
  value: number | null;
  display: string;
  status: "good" | "fair" | "poor" | "unknown";
  detail: string;
  explanation: string;
}

export interface HealthOverview {
  score: number | null;
  band: string | null;
  is_illustrative: boolean;
  disclaimer: string;
  components: { component: string; max_points: number; points: number | null; available: boolean }[];
  formula: { component: string; points: number; rule: string }[];
  metrics: HealthMetric[];
  tips: string[];
  basis: {
    months_analyzed: number;
    average_income: number;
    average_expenses: number;
    net_worth: number;
    total_debt: number;
    cash: number;
    monthly_debt_payments: number;
  };
}

export interface Notification {
  id: number;
  kind: string;
  severity: Insight["severity"];
  title: string;
  message: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface Reminder {
  id: number;
  title: string;
  amount: number | null;
  frequency: "once" | "monthly";
  due_day: number | null;
  due_date: string | null;
  paid_through: string | null;
  category_id: number | null;
  is_active: boolean;
  notes: string | null;
  next_due_date: string | null;
}

export interface Institution {
  id: string;
  name: string;
  color: string;
  accounts: { id: string; name: string; type: "checking" | "savings"; balance: string }[];
}

export interface ChatCard {
  label: string;
  value: string;
  tone: "positive" | "negative" | "neutral";
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  intent?: string | null;
  created_at: string;
  kind?: "personal" | "educational" | "mixed" | "general";
  cards?: ChatCard[];
  sources?: string[];
  suggestions?: string[];
  disclaimer?: string | null;
}

export interface Conversation {
  id: number;
  title: string;
  updated_at: string;
  message_count: number;
}

export interface AdminOverview {
  database: { engine: string; path: string | null; size_bytes: number | null };
  tables: { table: string; rows: number }[];
  users: {
    id: number; email: string; full_name: string; is_demo: boolean; is_admin: boolean;
    created_at: string; last_login_at: string | null; accounts: number; transactions: number;
  }[];
}

export interface PlaidStatus {
  enabled: boolean;
  environment: "sandbox";
  test_credentials: { username: string; password: string } | null;
}

export interface PlaidItem {
  id: number;
  institution_name: string;
  last_synced_at: string | null;
  created_at: string;
  accounts: number;
  credit_cards: number;
  loans: number;
  transactions: number;
}

export interface PlaidImportResult {
  item: PlaidItem;
  imported: {
    accounts: number; credit_cards: number; loans: number; skipped: number;
    transactions_added: number; transactions_modified: number; transactions_removed: number;
  };
}
