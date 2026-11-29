import { Activity, LayoutDashboard, Radar, Server, Settings2 } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useDevHub } from "@/context/DevHubContext";
import { formatTime } from "@/lib/utils";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/services", label: "Services", icon: Server, end: false },
  { to: "/discovery", label: "Discovery", icon: Radar, end: false },
  { to: "/settings", label: "Settings", icon: Settings2, end: false },
];

function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("h-7 w-7", className)} aria-hidden="true">
      <defs>
        <linearGradient id="devhub-logo" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#67e8f9" />
          <stop offset="100%" stopColor="#8b5cf6" />
        </linearGradient>
      </defs>
      <rect x="1.5" y="1.5" width="29" height="29" rx="8" fill="rgba(34,211,238,0.06)" stroke="rgba(34,211,238,0.28)" />
      <path d="M10 21.5V10.5h4.2c3.2 0 5.3 2 5.3 5.5s-2.1 5.5-5.3 5.5H10Z" fill="none" stroke="url(#devhub-logo)" strokeWidth="1.8" strokeLinejoin="round" />
      <circle cx="23.5" cy="21" r="2" fill="#67e8f9" />
      <circle cx="23.5" cy="21" r="4.2" fill="none" stroke="rgba(103,232,249,0.3)" />
    </svg>
  );
}

function ConnectionPill({ connected }: { connected: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px]",
        connected
          ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-300"
          : "border-amber-500/25 bg-amber-500/10 text-amber-300",
      )}
      title={connected ? "WebSocket 已连接" : "WebSocket 未连接，正在重连"}
    >
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          connected ? "bg-emerald-400" : "bg-amber-400 animate-pulse",
        )}
      />
      {connected ? "实时连接" : "重连中"}
    </span>
  );
}

export function Layout() {
  const { connected, lastScanAt } = useDevHub();

  return (
    <div className="relative flex min-h-screen">
      <div className="pointer-events-none fixed inset-0 grid-overlay" />
      <aside className="sticky top-0 z-30 hidden h-screen w-[212px] shrink-0 flex-col border-r border-white/[0.06] bg-ink-900/60 backdrop-blur-xl md:flex">
        <div className="flex items-center gap-2.5 px-4 pb-5 pt-5">
          <LogoMark />
          <div>
            <p className="text-sm font-semibold tracking-wide text-slate-100">DevHub</p>
            <p className="text-[10px] uppercase tracking-[0.16em] text-slate-500">
              Local service console
            </p>
          </div>
        </div>

        <nav className="flex flex-1 flex-col gap-0.5 px-2">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  "group relative flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] transition",
                  isActive
                    ? "bg-accent/[0.08] text-accent-soft"
                    : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-200",
                )
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={cn(
                      "absolute inset-y-2 left-0 w-[2px] rounded-full bg-accent transition-opacity",
                      isActive ? "opacity-100" : "opacity-0",
                    )}
                  />
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="space-y-2 border-t border-white/[0.06] px-4 py-4">
          <ConnectionPill connected={connected} />
          <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
            <Activity className="h-3 w-3" />
            最近扫描 {formatTime(lastScanAt)}
          </p>
          <p className="text-[10px] text-slate-600">DevHub v1.0 · 127.0.0.1:8765</p>
        </div>
      </aside>

      <div className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-white/[0.06] bg-ink-950/80 backdrop-blur-xl md:hidden">
          <div className="flex items-center justify-between px-4 py-3">
            <div className="flex items-center gap-2">
              <LogoMark className="h-6 w-6" />
              <span className="text-sm font-semibold text-slate-100">DevHub</span>
            </div>
            <ConnectionPill connected={connected} />
          </div>
          <nav className="flex gap-1 overflow-x-auto px-2 pb-2">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs",
                    isActive
                      ? "bg-accent/10 text-accent-soft"
                      : "text-slate-400 hover:text-slate-200",
                  )
                }
              >
                <item.icon className="h-3.5 w-3.5" />
                {item.label}
              </NavLink>
            ))}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">{title}</h1>
        {description ? (
          <p className="mt-1 max-w-2xl text-xs leading-relaxed text-slate-500">
            {description}
          </p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
