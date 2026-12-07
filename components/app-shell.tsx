"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Building2,
  CalendarDays,
  CheckSquare,
  Contact,
  Cpu,
  GitBranch,
  LogOut,
  Menu,
  Moon,
  Network,
  Package,
  Plug,
  Plus,
  Receipt,
  Search,
  Settings,
  ShieldAlert,
  ShoppingCart,
  Sparkles,
  Sun,
  Terminal,
  Truck,
  Users,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import { useAuthUser } from "@/hooks/use-auth-user";
import { useRealtimeEvents } from "@/hooks/use-realtime-events";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

const NAV_ITEMS = [
  { label: "Command Center", href: "/", icon: Terminal },
  { label: "AI Agent Studio", href: "/agents", icon: Bot },
  { label: "Orchestration Center", href: "/orchestration", icon: Network },
  { label: "Workflow Automation", href: "/workflows/studio", icon: GitBranch },
  { label: "Procurement Management", href: "/procurement", icon: ShoppingCart },
  { label: "Inventory Management", href: "/inventory", icon: Cpu },
  { label: "Logistics & Transport", href: "/logistics", icon: Truck },
  { label: "Finance & Receipts", href: "/finance", icon: Receipt },
  { label: "Workforce Management", href: "/workforce", icon: Users },
  { label: "Client & CRM", href: "/customers", icon: Contact },
  { label: "Schedule Management", href: "/scheduling", icon: CalendarDays },
  { label: "Knowledge Center", href: "/knowledge", icon: BookOpen },
  { label: "Analytics & Intelligence", href: "/reports", icon: BarChart3 },
  { label: "Approval Center", href: "/approvals", icon: CheckSquare },
  { label: "Audit & Security", href: "/audit", icon: ShieldAlert },
  { label: "Integrations", href: "/integrations", icon: Plug },
  { label: "Settings", href: "/settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuthUser();
  const { theme, resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [activeWorkflowCount, setActiveWorkflowCount] = useState(0);
  const [pendingApprovals, setPendingApprovals] = useState(0);
  const [unreadNotifs, setUnreadNotifs] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const [recentNotifs, setRecentNotifs] = useState<any[]>([]);
  const [health, setHealth] = useState<any | null>(null);
  const [demoStatus, setDemoStatus] = useState<{ demo_mode: boolean; organization_name: string } | null>(null);
  const [orgs, setOrgs] = useState<any[]>([]);

  const isAuthRoute = pathname.startsWith("/login") || pathname.startsWith("/register");

  const refreshChrome = useCallback(async () => {
    if (!user) return;
    try {
      const [dash, notifs, hlth, demo, orgRes] = await Promise.all([
        api.getDashboardOverview(),
        api.getNotifications(10),
        api.getHealth().catch(() => null),
        api.getDemoStatus().catch(() => null),
        api.getMyOrganizations().catch(() => null),
      ]);
      setActiveWorkflowCount(dash.kpis?.active_workflows || 0);
      setPendingApprovals(dash.kpis?.pending_approvals || 0);
      setUnreadNotifs(notifs.unread_count || 0);
      setRecentNotifs(notifs.items || []);
      if (hlth) setHealth(hlth);
      if (demo) setDemoStatus(demo);
      if (orgRes?.organizations) setOrgs(orgRes.organizations);
    } catch {
      // ignore transient poll error
    }
  }, [user]);

  useEffect(() => {
    setMounted(true);
    if (theme === "system") {
      setTheme("light");
    }
  }, [theme, setTheme]);

  useEffect(() => {
    if (!mounted) return;
    const isDark = resolvedTheme === "dark";
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.style.colorScheme = isDark ? "dark" : "light";
  }, [mounted, resolvedTheme]);

  useEffect(() => {
    refreshChrome();
  }, [refreshChrome, pathname]);

  useRealtimeEvents(() => {
    refreshChrome();
  }, Boolean(user) && !isAuthRoute);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      return;
    }
    const timer = setTimeout(() => {
      api.globalSearch(q).then((r) => {
        setSearchResults(r.results || []);
        setSearchOpen(true);
      }).catch(() => {});
    }, 220);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  if (isAuthRoute) {
    return <>{children}</>;
  }

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 dark:bg-slate-950 text-sm text-slate-500">
        Initializing Enterprise Agentic OS...
      </div>
    );
  }

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setSearchOpen(false);
    router.push(`/workflows?search=${encodeURIComponent(q)}`);
  };

  const currentNav =
    NAV_ITEMS.find((item) => {
      if (item.href === "/") return pathname === "/";
      if (item.href === "/logistics" && pathname.startsWith("/fleet")) return true;
      if (item.href === "/reports" && (pathname.startsWith("/dashboard") || pathname.startsWith("/evaluations"))) return true;
      if (item.href === "/orchestration" && (pathname.startsWith("/portfolios") || (pathname.startsWith("/workflows") && !pathname.startsWith("/workflows/studio")))) return true;
      return pathname.startsWith(item.href);
    }) || NAV_ITEMS[0];

  const sidebar = (
    <div className="flex h-full flex-col border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 select-none">
      <div className="flex h-14 items-center gap-2.5 px-4 border-b border-slate-200 dark:border-slate-800">
        <div className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 dark:bg-blue-600 text-white text-xs font-bold">
          AO
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
            Agentic OS
          </p>
          <p className="truncate text-[10px] text-slate-500 dark:text-slate-400">
            Enterprise AI Kernel
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-0.5 px-2.5 py-2.5 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active =
            item.href === "/"
              ? pathname === "/"
              : item.href === "/logistics"
                ? pathname.startsWith("/logistics") || pathname.startsWith("/fleet")
                : item.href === "/reports"
                  ? pathname.startsWith("/reports") || pathname.startsWith("/dashboard") || pathname.startsWith("/evaluations")
                  : pathname.startsWith(item.href);
          const showApprovalBadge = item.href === "/approvals" && pendingApprovals > 0;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-[12.5px] font-medium transition-colors",
                active
                  ? "bg-blue-50 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              )}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{item.label}</span>
              </span>
              {showApprovalBadge && (
                <span className="rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                  {pendingApprovals}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 dark:border-slate-800 p-2.5 space-y-1.5">
        <div className="grid grid-cols-3 gap-1.5 text-[11px]">
          <Link
            href="/dashboard"
            className="rounded border border-slate-200 dark:border-slate-700 px-1.5 py-1 text-center font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            Exec View
          </Link>
          <Link
            href="/portfolios"
            className="rounded border border-slate-200 dark:border-slate-700 px-1.5 py-1 text-center font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            W1–W6 Hub
          </Link>
          <Link
            href="/evaluations"
            className="rounded border border-slate-200 dark:border-slate-700 px-1.5 py-1 text-center font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            Benchmarks
          </Link>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <aside className="hidden lg:block lg:w-60 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen">{sidebar}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64 h-full">
            {sidebar}
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute right-2 top-3 rounded p-1 text-slate-500 hover:text-slate-900"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur px-4 lg:px-6">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
              {currentNav.label}
            </h1>
            {demoStatus?.demo_mode && (
              <span className="hidden sm:inline-flex items-center rounded-full bg-amber-100 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-800 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:text-amber-300">
                DEMO MODE
              </span>
            )}
          </div>

          <div className="relative hidden md:block w-72">
            <form onSubmit={handleGlobalSearch} className="flex items-center relative">
              <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-slate-400" />
              <Input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => searchResults.length > 0 && setSearchOpen(true)}
                placeholder="Global search (workflows, SKUs, clients)..."
                className="h-8 pl-8 text-xs bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700"
              />
            </form>
            {searchOpen && searchResults.length > 0 && (
              <div className="absolute left-0 right-0 mt-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-1.5 z-50 max-h-72 overflow-y-auto">
                <div className="flex items-center justify-between px-2 py-1 text-[10px] text-slate-400">
                  <span>Search Results</span>
                  <button type="button" onClick={() => setSearchOpen(false)}>Close</button>
                </div>
                {searchResults.map((r, i) => (
                  <Link
                    key={`${r.type}-${r.id}-${i}`}
                    href={r.href}
                    onClick={() => setSearchOpen(false)}
                    className="block rounded px-2 py-1.5 text-xs hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium truncate">{r.title}</span>
                      <span className="text-[10px] uppercase text-blue-600">{r.type}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate">{r.subtitle}</p>
                  </Link>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            {/* Organization Selector */}
            <div className="hidden xl:flex items-center gap-1.5 rounded-md border border-slate-200 dark:border-slate-700 px-2 py-1 text-xs">
              <Building2 className="h-3.5 w-3.5 text-slate-400" />
              <span className="max-w-32 truncate font-medium">
                {demoStatus?.organization_name || orgs[0]?.name || "Enterprise Org"}
              </span>
            </div>

            {/* System Health Indicator */}
            <Link
              href="/audit"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-md border border-slate-200 dark:border-slate-700 px-2 py-1 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800"
              title={`DB: ${health?.database_dialect || "checking"} | LLM: ${health?.execution_mode || "checking"}`}
            >
              <span className={cn("h-2 w-2 rounded-full", health?.database_connected !== false ? "bg-emerald-500" : "bg-rose-500")} />
              <span className="hidden lg:inline">{activeWorkflowCount} Active</span>
            </Link>

            {/* AI Assistant Quick Access */}
            <Link href="/">
              <Button variant="outline" size="sm" className="h-8 gap-1 text-xs" title="AI Command & Executive Assistant">
                <Sparkles className="h-3.5 w-3.5 text-blue-600" />
                <span className="hidden md:inline">AI OS</span>
              </Button>
            </Link>

            {/* Quick Action Button */}
            <div className="relative">
              <Button
                size="sm"
                onClick={() => setQuickOpen((v) => !v)}
                className="h-8 gap-1 bg-blue-600 hover:bg-blue-700 text-white text-xs"
              >
                <Plus className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Quick</span>
              </Button>
              {quickOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-1.5 z-50 text-xs space-y-0.5">
                  <Link href="/" onClick={() => setQuickOpen(false)} className="block rounded px-2.5 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
                    Submit AI Command
                  </Link>
                  <Link href="/workflows/studio" onClick={() => setQuickOpen(false)} className="block rounded px-2.5 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
                    Build Visual Workflow
                  </Link>
                  <Link href="/finance" onClick={() => setQuickOpen(false)} className="block rounded px-2.5 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
                    Upload Receipt (OCR)
                  </Link>
                  <Link href="/knowledge" onClick={() => setQuickOpen(false)} className="block rounded px-2.5 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
                    Upload Knowledge Doc
                  </Link>
                  <button
                    type="button"
                    onClick={async () => {
                      setQuickOpen(false);
                      await api.seedDemoMode();
                      refreshChrome();
                    }}
                    className="w-full text-left rounded px-2.5 py-1.5 text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-950/40 font-medium"
                  >
                    Enable Demo Mode &amp; Seed
                  </button>
                </div>
              )}
            </div>

            {/* Notification Center */}
            <div className="relative">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setNotifOpen((v) => !v)}
                className="relative h-8 w-8 p-0"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadNotifs > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-blue-600 px-1 text-[10px] font-bold text-white">
                    {unreadNotifs}
                  </span>
                )}
              </Button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-3 z-50">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold">Notification Center</span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-slate-400 hover:text-slate-600"
                    >
                      Close
                    </button>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {recentNotifs.length ? (
                      recentNotifs.slice(0, 6).map((n) => (
                        <div
                          key={n.id}
                          onClick={async () => {
                            await api.markNotificationRead(n.id);
                            refreshChrome();
                          }}
                          className="cursor-pointer rounded-md border border-slate-100 dark:border-slate-800 p-2 text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                        >
                          <div className="font-medium text-slate-800 dark:text-slate-200">{n.title}</div>
                          <div className="mt-0.5 text-[11px] text-slate-500 line-clamp-2">{n.message}</div>
                          <div className="mt-1 text-[10px] text-slate-400">
                            {n.channel} · {n.delivery_status}
                          </div>
                        </div>
                      ))
                    ) : (
                      <p className="text-xs text-slate-500 py-3 text-center">No notifications yet.</p>
                    )}
                  </div>
                </div>
              )}
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
              className="h-8 w-8 p-0"
              title="Toggle theme"
            >
              {mounted && resolvedTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>

            <div className="hidden sm:flex items-center gap-2 border-l border-slate-200 dark:border-slate-800 pl-2">
              <div className="text-right leading-tight">
                <p className="text-xs font-medium text-slate-800 dark:text-slate-200">{user.full_name}</p>
                <p className="text-[10px] text-slate-500">{user.roles[0] || "Operator"}</p>
              </div>
              <Button variant="ghost" size="sm" onClick={logout} className="h-8 w-8 p-0" title="Sign out">
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
