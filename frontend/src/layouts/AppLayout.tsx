import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, Bell, Bot, Calendar, ClipboardList, FileText, LayoutDashboard,
  LogOut, Mail, Menu, Moon, Settings, Sparkles, Sun, X, Zap,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useToast } from "../context/ToastContext";
import { approvalsApi, remindersApi } from "../services/api";
import { useReminderNotifications } from "../hooks/useReminderNotifications";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/tasks", label: "My Tasks", icon: ClipboardList },
  { to: "/planner", label: "Daily Planner", icon: Sparkles },
  { to: "/calendar", label: "Calendar", icon: Calendar },
  { to: "/emails", label: "Email Drafts", icon: Mail },
  { to: "/notes", label: "Notes", icon: FileText },
  { to: "/reminders", label: "Reminders", icon: Bell },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const { toast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const [dueCount, setDueCount] = useState(0);

  // Reminder notifications — fires browser + in-app alerts when reminders come due
  useReminderNotifications(toast, !!user);

  useEffect(() => {
    const load = () => {
      approvalsApi
        .list("pending")
        .then((list) => setPendingCount(list.length))
        .catch(() => undefined);
      remindersApi
        .list({ upcoming: true })
        .then((list) =>
          setDueCount(
            list.filter((r) => new Date(r.remind_at) <= new Date()).length,
          ),
        )
        .catch(() => undefined);
    };
    load();
    const interval = setInterval(load, 30000);
    return () => clearInterval(interval);
  }, [location.pathname]);

  const badgeFor = (path: string) => {
    if (path === "/assistant" && pendingCount > 0)
      return (
        <span className="ml-auto rounded-full bg-primary/15 px-2 text-xs font-semibold text-primary">
          {pendingCount}
        </span>
      );
    if (path === "/reminders" && dueCount > 0)
      return (
        <span className="ml-auto rounded-full bg-destructive/25 px-2 text-xs font-semibold text-foreground">
          {dueCount}
        </span>
      );
    return null;
  };

  const sidebar = (
    <div className="app-sidebar flex h-full w-[260px] flex-col border-r">
      <div className="flex items-center gap-3 px-5 py-6">
        <div className="rounded-xl bg-primary p-2 text-primary-foreground shadow-raised">
          <Zap className="h-5 w-5" />
        </div>
        <div>
          <p className="text-[15px] font-bold leading-tight tracking-tight">TaskFlow <span className="text-primary">AI</span></p>
          <p className="mt-1 text-[10px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
            Your daily companion
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-2" aria-label="Main navigation">
        <p className="px-3 pb-2 pt-1 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground/70">
          Workspace
        </p>
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `sidebar-nav-link flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${
                isActive ? "active" : ""
              }`
            }
          >
            <item.icon className="h-[17px] w-[17px] shrink-0" />
            {item.label}
            {badgeFor(item.to)}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-white/10 p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full border border-primary/30 bg-primary/15 text-sm font-bold text-primary">
            {(user?.full_name || user?.email || "?").charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-foreground">
              {user?.full_name || "User"}
            </p>
            <p className="truncate text-[11px] text-muted-foreground">
              {user?.email}
            </p>
          </div>
          <button
            onClick={() => {
              logout();
              navigate("/login");
            }}
            className="rounded-lg p-2 text-muted-foreground transition-colors hover:bg-accent hover:text-destructive"
            title="Log out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="app-shell flex h-screen min-h-screen overflow-hidden">
      {/* Desktop sidebar */}
      <aside className="hidden md:block">{sidebar}</aside>

      {/* Mobile sidebar */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <div
            className="absolute inset-0 bg-[#171514]/75 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="absolute left-0 top-0 h-full">{sidebar}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-white/10 bg-[#171514]/55 px-4 py-3 backdrop-blur-xl md:hidden">
          <button
            className="btn-secondary p-2"
            onClick={() => setMobileOpen(true)}
            aria-label="Open menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <p className="font-bold tracking-tight">TaskFlow <span className="text-primary">AI</span></p>
          <button
            className="ml-auto rounded-lg p-2 text-muted-foreground hover:bg-accent"
            onClick={toggle}
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
          </button>
        </header>

        <header className="hidden items-center justify-between border-b border-white/10 bg-[#171514]/25 px-8 py-4 backdrop-blur-xl md:flex">
          <div>
            <p className="text-sm font-semibold tracking-wide">
              {NAV.find((item) => item.to === location.pathname)?.label ?? "Workspace"}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {new Date().toLocaleDateString(undefined, {
                weekday: "long",
                month: "long",
                day: "numeric",
              })}
            </p>
          </div>
          <button
            className="btn-outline gap-2 border-white/10"
            onClick={toggle}
            aria-label="Toggle theme"
          >
            {theme === "dark" ? (
              <>
                <Sun className="h-4 w-4" /> Light mode
              </>
            ) : (
              <>
                <Moon className="h-4 w-4" /> Dark mode
              </>
            )}
          </button>
        </header>

        <main className="flex-1 overflow-y-auto px-4 py-5 sm:px-6 lg:px-9 lg:py-8">
          <div key={location.pathname} className="page-enter mx-auto w-full max-w-[1440px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
