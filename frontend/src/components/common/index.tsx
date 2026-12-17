import * as AlertDialogPrimitive from "@radix-ui/react-alert-dialog";
import {
  AlertCircle, AlertTriangle, Briefcase, Car, CheckCircle2, Circle, CircleEllipsis, Film, GraduationCap, HeartPulse,
  Home, Info, Landmark, Laptop, Plane, PlusCircle, Repeat, ShoppingBag, ShoppingBasket, Store, Tag, Utensils, XCircle, Zap,
  type LucideIcon,
} from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle,
} from "@/components/ui/overlays";
import { Badge, Card, Label, Skeleton } from "@/components/ui/primitives";
import type { Transaction } from "@/types";
import { cn } from "@/utils/cn";
import { money } from "@/utils/format";

/* ------------------------------------------------------------------ Page header */
export function PageHeader({ title, description, actions }: { title: string; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ Stat card */
export function StatCard({
  label, value, hint, icon: Icon, tone = "neutral", className, children,
}: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  icon?: LucideIcon;
  tone?: "neutral" | "positive" | "negative" | "warning";
  className?: string;
  children?: React.ReactNode;
}) {
  const toneCls = {
    neutral: "bg-primary/10 text-primary",
    positive: "bg-positive-soft text-positive",
    negative: "bg-negative-soft text-negative",
    warning: "bg-warning-soft text-warning",
  }[tone];
  return (
    <Card className={cn("p-5", className)}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[13px] font-medium text-muted-foreground">{label}</p>
          <p className="tabular mt-1.5 truncate text-2xl font-semibold tracking-tight">{value}</p>
        </div>
        {Icon && (
          <span className={cn("grid h-9 w-9 shrink-0 place-items-center rounded-lg", toneCls)}>
            <Icon className="h-[18px] w-[18px]" />
          </span>
        )}
      </div>
      {hint && <div className="mt-2 text-xs text-muted-foreground">{hint}</div>}
      {children}
    </Card>
  );
}

/* ------------------------------------------------------------------ Change indicator */
export function Change({ value, invert = false, suffix }: { value: number | null | undefined; invert?: boolean; suffix?: string }) {
  if (value === null || value === undefined) return <span>{suffix ?? ""}</span>;
  const good = invert ? value <= 0 : value >= 0;
  return (
    <span>
      <span className={cn("font-medium", good ? "text-positive" : "text-negative")}>
        {value > 0 ? "▲" : value < 0 ? "▼" : "■"} {Math.abs(value).toFixed(0)}%
      </span>{" "}
      {suffix}
    </span>
  );
}

/* ------------------------------------------------------------------ States */
export function EmptyState({ icon: Icon = Info, title, description, action, className }: {
  icon?: LucideIcon;
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border border-dashed bg-card/60 px-6 py-12 text-center", className)}>
      <span className="mb-3 grid h-11 w-11 place-items-center rounded-full bg-primary/10 text-primary">
        <Icon className="h-5 w-5" />
      </span>
      <p className="font-medium">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : "Something went wrong while loading this page.";
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-negative/20 bg-negative-soft/40 px-6 py-10 text-center">
      <AlertCircle className="mb-2 h-6 w-6 text-negative" />
      <p className="font-medium">We couldn't load this data</p>
      <p className="mt-1 max-w-md text-sm text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function LoadingGrid({ cards = 4, rows = 2 }: { cards?: number; rows?: number }) {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: cards }).map((_, i) => (
          <Skeleton key={i} className="h-[116px] rounded-xl" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-72 rounded-xl" />
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ Confirm dialog */
export function ConfirmDialog({
  open, onOpenChange, title, description, confirmLabel = "Delete", onConfirm, loading, destructive = true,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: React.ReactNode;
  confirmLabel?: string;
  onConfirm: () => void;
  loading?: boolean;
  destructive?: boolean;
}) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <div className="flex gap-3">
          <span className={cn("grid h-10 w-10 shrink-0 place-items-center rounded-full", destructive ? "bg-negative-soft text-negative" : "bg-primary/10 text-primary")}>
            <AlertTriangle className="h-5 w-5" />
          </span>
          <div className="space-y-1.5">
            <AlertDialogTitle className="text-base font-semibold">{title}</AlertDialogTitle>
            <AlertDialogDescription className="text-sm text-muted-foreground">{description}</AlertDialogDescription>
          </div>
        </div>
        <div className="flex justify-end gap-2">
          <AlertDialogCancel disabled={loading}>Cancel</AlertDialogCancel>
          <AlertDialogPrimitive.Action asChild>
            <Button
              variant={destructive ? "destructive" : "default"}
              loading={loading}
              onClick={(e) => {
                e.preventDefault();
                onConfirm();
              }}
            >
              {confirmLabel}
            </Button>
          </AlertDialogPrimitive.Action>
        </div>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/* ------------------------------------------------------------------ Form field */
export function Field({ label, htmlFor, error, hint, children, className }: {
  label: string;
  htmlFor?: string;
  error?: string;
  hint?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {error ? (
        <p className="text-xs font-medium text-destructive" role="alert">{error}</p>
      ) : hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------------ Category icon */
const ICONS: Record<string, LucideIcon> = {
  briefcase: Briefcase, laptop: Laptop, store: Store, "plus-circle": PlusCircle, home: Home,
  "shopping-basket": ShoppingBasket, car: Car, "shopping-bag": ShoppingBag, film: Film, "heart-pulse": HeartPulse,
  zap: Zap, "graduation-cap": GraduationCap, repeat: Repeat, utensils: Utensils, plane: Plane, landmark: Landmark,
  "circle-ellipsis": CircleEllipsis, tag: Tag, transfer: Repeat,
};

export function CategoryIcon({ icon, color, size = "md" }: { icon?: string | null; color?: string | null; size?: "sm" | "md" }) {
  const Icon = (icon && ICONS[icon]) || Circle;
  const c = color ?? "#8a8f98";
  return (
    <span
      className={cn("grid shrink-0 place-items-center rounded-lg", size === "sm" ? "h-7 w-7" : "h-9 w-9")}
      style={{ backgroundColor: `${c}1a`, color: c }}
    >
      <Icon className={size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4"} />
    </span>
  );
}

/* ------------------------------------------------------------------ Status badges (icon + label, never color alone) */
export function StatusBadge({ status, children }: { status: "healthy" | "warning" | "exceeded" | "good" | "fair" | "poor" | "unknown" | "on_track" | "behind" | "completed" | "no_plan"; children?: React.ReactNode }) {
  const map = {
    healthy: { v: "positive", I: CheckCircle2, t: "On track" },
    good: { v: "positive", I: CheckCircle2, t: "Good" },
    on_track: { v: "positive", I: CheckCircle2, t: "On track" },
    completed: { v: "positive", I: CheckCircle2, t: "Completed" },
    warning: { v: "warning", I: AlertTriangle, t: "Near limit" },
    fair: { v: "warning", I: AlertTriangle, t: "Fair" },
    behind: { v: "warning", I: AlertTriangle, t: "Behind" },
    exceeded: { v: "negative", I: XCircle, t: "Over budget" },
    poor: { v: "negative", I: XCircle, t: "Needs attention" },
    unknown: { v: "secondary", I: Info, t: "Not enough data" },
    no_plan: { v: "secondary", I: Info, t: "No plan" },
  } as const;
  const { v, I, t } = map[status];
  return (
    <Badge variant={v}>
      <I className="h-3 w-3" />
      {children ?? t}
    </Badge>
  );
}

export function DemoNote({ className, children }: { className?: string; children?: React.ReactNode }) {
  return (
    <p className={cn("flex items-center gap-1.5 text-xs text-muted-foreground", className)}>
      <Info className="h-3.5 w-3.5" />
      {children ?? "Simulated demo data — no real financial institution is connected."}
    </p>
  );
}

export function TxAmount({ t, className }: { t: Transaction; className?: string }) {
  const inflow = t.type === "income" || t.type === "transfer_in";
  const transfer = t.type === "transfer_in" || t.type === "transfer_out";
  return (
    <span className={cn("tabular whitespace-nowrap font-medium", transfer ? "text-muted-foreground" : inflow ? "text-positive" : "text-foreground", className)}>
      {inflow ? "+" : "−"}
      {money(t.amount)}
    </span>
  );
}

