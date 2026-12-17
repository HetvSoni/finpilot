const currency = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const currencyWhole = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const compact = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 });

export function money(value: number | null | undefined, opts: { whole?: boolean; sign?: boolean } = {}): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const f = opts.whole ? currencyWhole : currency;
  const s = f.format(Math.abs(value));
  if (value < 0) return `−${s}`;
  if (opts.sign && value > 0) return `+${s}`;
  return s;
}

export function moneyCompact(value: number): string {
  return Math.abs(value) < 1000 ? currencyWhole.format(value) : compact.format(value);
}

export function percent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(digits)}%`;
}

/** Parse an ISO date (YYYY-MM-DD) as a local date (avoids UTC off-by-one). */
export function parseDate(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function formatDate(iso: string | null | undefined, style: "short" | "medium" | "long" = "medium"): string {
  if (!iso) return "—";
  const d = parseDate(iso);
  if (style === "short") return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  if (style === "long") return d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function monthLabel(year: number, month: number): string {
  return new Date(year, month - 1, 1).toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

export function todayISO(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function relativeDays(days: number): string {
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  if (days < 0) return `${Math.abs(days)} day${days === -1 ? "" : "s"} overdue`;
  return `In ${days} days`;
}

export const LABELS: Record<string, string> = {
  checking: "Checking",
  savings: "Savings",
  debit_card: "Debit card",
  credit_card: "Credit card",
  cash: "Cash",
  bank_transfer: "Bank transfer",
  check: "Check",
  mobile_payment: "Mobile payment",
  other: "Other",
  student: "Student loan",
  personal: "Personal loan",
  car: "Car loan",
  home: "Home loan",
  emergency_fund: "Emergency fund",
  vacation: "Vacation",
  education: "Education",
  house: "House down payment",
};

export function label(key: string | null | undefined): string {
  if (!key) return "—";
  return LABELS[key] ?? key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}
