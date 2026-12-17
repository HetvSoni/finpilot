import { useQuery } from "@tanstack/react-query";
import {
  Bell, Bot, CalendarDays, CreditCard, Flag, HeartPulse, Landmark, LayoutDashboard, LogOut, Menu, PiggyBank,
  ReceiptText, Search, Settings, ShieldCheck, Wallet, X,
} from "lucide-react";
import * as React from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { PageErrorBoundary } from "@/components/common/ErrorBoundary";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Input } from "@/components/ui/primitives";
import { useAuth } from "@/context/AuthContext";
import { useInvalidateAll } from "@/hooks/useFinance";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/health", label: "Financial Health", icon: HeartPulse },
  { to: "/accounts", label: "Accounts", icon: Wallet },
  { to: "/transactions", label: "Transactions", icon: ReceiptText },
  { to: "/budgets", label: "Budgets", icon: PiggyBank },
  { to: "/credit", label: "Credit", icon: CreditCard },
  { to: "/debt", label: "Debt", icon: Landmark },
  { to: "/goals", label: "Financial Goals", icon: Flag },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/settings", label: "Settings", icon: Settings },
];
const ADMIN_NAV = { to: "/admin", label: "Admin · Database", icon: ShieldCheck };

function Logo() {
  return (
    <Link to="/dashboard" className="flex items-center gap-2.5 px-2">
      <img src="/favicon.svg" alt="" className="h-8 w-8" />
      <span className="text-[17px] font-semibold tracking-tight text-white">FinPilot</span>
    </Link>
  );
}

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useAuth();
  const items = user?.is_admin ? [...NAV, ADMIN_NAV] : NAV;
  return (
    <nav className="flex flex-1 flex-col gap-0.5" aria-label="Main">
      {items.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              isActive ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5 hover:text-white",
            )
          }
        >
          {({ isActive }) => (
            <>
              <Icon className={cn("h-[18px] w-[18px]", isActive ? "text-emerald-300" : "text-slate-400 group-hover:text-slate-200")} />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useAuth();
  return (
    <div className="flex h-full flex-col gap-6 bg-navy-900 px-3 py-5">
      <Logo />
      <SidebarNav onNavigate={onNavigate} />
      <div className="rounded-lg border border-white/10 bg-white/5 p-3 text-xs text-slate-300">
        <p className="font-medium text-white">{user?.is_demo ? "Demo account" : "Local demo"}</p>
        <p className="mt-1 leading-relaxed text-slate-400">All financial data is simulated or entered by you. No real banks are connected.</p>
      </div>
    </div>
  );
}

function NotificationsMenu() {
  const navigate = useNavigate();
  const invalidate = useInvalidateAll();
  const { data, refetch } = useQuery({ queryKey: ["notifications"], queryFn: api.notifications.list, refetchInterval: 120_000 });
  const unread = data?.unread ?? 0;
  const tone = { critical: "bg-negative", warning: "bg-warning", info: "bg-primary", success: "bg-positive" } as const;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}>
          <Bell className="h-[18px] w-[18px]" />
          {unread > 0 && (
            <span className="absolute right-1 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-negative px-1 text-[10px] font-semibold text-white">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-[340px] p-0">
        <div className="flex items-center justify-between border-b px-3 py-2.5">
          <p className="text-sm font-semibold">Notifications</p>
          {unread > 0 && (
            <button
              className="text-xs font-medium text-primary hover:underline"
              onClick={async (e) => {
                e.preventDefault();
                await api.notifications.readAll();
                refetch();
                invalidate();
              }}
            >
              Mark all as read
            </button>
          )}
        </div>
        <div className="max-h-[380px] overflow-y-auto scrollbar-thin">
          {!data?.items.length ? (
            <p className="px-3 py-8 text-center text-sm text-muted-foreground">You're all caught up.</p>
          ) : (
            data.items.map((n) => (
              <DropdownMenuItem
                key={n.id}
                className={cn("items-start gap-3 rounded-none border-b px-3 py-2.5 last:border-0", !n.is_read && "bg-primary/[0.03]")}
                onSelect={async () => {
                  if (!n.is_read) await api.notifications.read(n.id).catch(() => undefined);
                  refetch();
                  if (n.link) navigate(n.link.split("#")[0]);
                }}
              >
                <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.is_read ? "bg-border" : tone[n.severity])} />
                <span className="min-w-0">
                  <span className="block text-sm font-medium leading-snug text-foreground">{n.title}</span>
                  <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">{n.message}</span>
                </span>
              </DropdownMenuItem>
            ))
          )}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const initials = (user?.full_name ?? "?").split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex items-center gap-2 rounded-full p-0.5 pr-2 transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label="Account menu">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-navy-800 text-xs font-semibold text-white">{initials}</span>
          <span className="hidden text-sm font-medium lg:block">{user?.full_name.split(" ")[0]}</span>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel>
          <span className="block text-sm font-medium text-foreground">{user?.full_name}</span>
          <span className="block truncate">{user?.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/settings")}>
          <Settings /> Settings
        </DropdownMenuItem>
        <DropdownMenuItem
          destructive
          onSelect={async () => {
            await logout();
            navigate("/login");
          }}
        >
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function GlobalSearch() {
  const navigate = useNavigate();
  const [q, setQ] = React.useState("");
  return (
    <form
      role="search"
      className="relative hidden w-full max-w-xs md:block"
      onSubmit={(e) => {
        e.preventDefault();
        navigate(`/transactions${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`);
      }}
    >
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search transactions…" className="h-9 bg-secondary/60 pl-9 shadow-none" aria-label="Search transactions" />
    </form>
  );
}

export default function AppLayout() {
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const location = useLocation();
  const current = [...NAV, ADMIN_NAV].find((n) => location.pathname.startsWith(n.to));
  const today = new Date().toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });

  React.useEffect(() => {
    document.title = `${current?.label ?? "FinPilot"} · FinPilot`;
  }, [current]);

  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        <Sidebar />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-navy-950/50" onClick={() => setMobileOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 animate-in slide-in-from-left">
            <Sidebar onNavigate={() => setMobileOpen(false)} />
            <button className="absolute right-3 top-5 rounded-md p-1 text-slate-300 hover:text-white" onClick={() => setMobileOpen(false)} aria-label="Close menu">
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>
      )}

      <header className="sticky top-0 z-20 border-b bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1400px] items-center gap-3 px-4 sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </Button>
          <p className="truncate text-[15px] font-semibold">{current?.label ?? "FinPilot"}</p>
          <div className="ml-auto flex flex-1 items-center justify-end gap-2">
            <GlobalSearch />
            <span className="hidden items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-xs text-muted-foreground xl:flex">
              <CalendarDays className="h-4 w-4" /> {today}
            </span>
            <NotificationsMenu />
            <UserMenu />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:py-8">
        <PageErrorBoundary key={location.pathname}>
          <Outlet />
        </PageErrorBoundary>
      </main>
    </div>
  );
}
