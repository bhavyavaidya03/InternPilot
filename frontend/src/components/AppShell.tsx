"use client";

import {
  Activity,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  CheckSquare,
  ClipboardCheck,
  Compass,
  LayoutDashboard,
  LogOut,
  Mail,
  Settings,
  UserCheck,
} from "lucide-react";
import type { ReactNode } from "react";
import { ThemeSwitcher } from "@/components/ThemeProvider";
import type { HealthResponse, User } from "@/lib/api";

export interface NavItem {
  id: string;
  label: string;
  icon: ReactNode;
  status: "ready" | "planned";
}

const NAV_ITEMS: NavItem[] = [
  { id: "dashboard", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" />, status: "ready" },
  { id: "discovery", label: "Job Discovery", icon: <Compass className="h-4 w-4" />, status: "ready" },
  { id: "review", label: "Pending Review", icon: <ClipboardCheck className="h-4 w-4" />, status: "ready" },
  { id: "applications", label: "Applications", icon: <Briefcase className="h-4 w-4" />, status: "ready" },
  { id: "directory", label: "Company & HR", icon: <Building2 className="h-4 w-4" />, status: "ready" },
  { id: "profile", label: "Profile & Resume", icon: <UserCheck className="h-4 w-4" />, status: "ready" },
  { id: "emails", label: "Email & Drafts", icon: <Mail className="h-4 w-4" />, status: "ready" },
  { id: "tasks", label: "Tasks & Focus", icon: <CheckSquare className="h-4 w-4" />, status: "ready" },
  { id: "automation", label: "Automation & Logs", icon: <Settings className="h-4 w-4" />, status: "ready" },
  { id: "onboarding", label: "Guidance & Help", icon: <BookOpen className="h-4 w-4" />, status: "ready" },
];

interface AppShellProps {
  user: User;
  health: HealthResponse | null;
  pendingCount: number;
  activeSection: string;
  onSelectSection: (id: string) => void;
  onLogout: () => void;
  children: ReactNode;
}

export function AppShell({
  user,
  health,
  pendingCount,
  activeSection,
  onSelectSection,
  onLogout,
  children,
}: AppShellProps) {
  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      <aside className="flex w-64 flex-col border-r border-line-subtle bg-surface">
        <div className="border-b border-line-subtle px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-xs font-bold tracking-tight text-primary-ink">
              IP
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-ink">InternPilot</h1>
              <p className="text-xs text-ink-muted">Career Automation</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map((item) => {
            const isActive = item.id === activeSection;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectSection(item.id)}
                className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition ${
                  isActive
                    ? "border-primary/35 bg-surface-selected font-medium text-ink-primaryAccent"
                    : "border-transparent text-ink-secondary hover:bg-surface-hover hover:text-ink"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  {item.label}
                </span>
                {item.status === "planned" && (
                  <span className="ip-badge text-[10px]">Next</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-line-subtle p-4 text-xs">
          <div className="mb-3 flex items-center justify-between rounded-md border border-line-subtle bg-surface-elevated px-2.5 py-2">
            <span className="flex items-center gap-1.5 text-ink-secondary">
              <Activity className="h-3.5 w-3.5 text-ink-primaryAccent" />
              API Status
            </span>
            <span
              className={`font-medium ${
                health?.status === "ok" ? "text-ink-primaryAccent" : "text-ink-mustard"
              }`}
            >
              {health?.status === "ok" ? "Connected" : "Checking"}
            </span>
          </div>

          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate font-medium text-ink">{user.full_name}</p>
              <p className="truncate text-ink-muted">{user.email}</p>
            </div>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              className="rounded-md p-1.5 text-ink-muted transition hover:bg-surface-hover hover:text-ink"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line-subtle bg-surface px-6 py-3.5">
          <div>
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              {NAV_ITEMS.find((i) => i.id === activeSection)?.label ?? "Workspace"}
            </h2>
            <p className="text-xs text-ink-muted">
              Persistent background automation platform (Review Mode safe default)
            </p>
          </div>
          <div className="flex items-center gap-3">
            <ThemeSwitcher />
            <button
              type="button"
              onClick={() => onSelectSection("review")}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                pendingCount > 0
                  ? "border-accent/45 bg-accent-soft text-ink-mustard hover:opacity-90"
                  : "border-line bg-surface-elevated text-ink-secondary hover:bg-surface-hover hover:text-ink"
              }`}
            >
              <Bell className="h-3.5 w-3.5" />
              {pendingCount} Pending Reviews
            </button>
          </div>
        </header>

        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
