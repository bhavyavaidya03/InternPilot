"use client";

import { useEffect, useState } from "react";
import { Briefcase, ClipboardCheck, Compass, ShieldCheck, Sparkles, Workflow } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ApplicationsSection } from "@/components/ApplicationsSection";
import { AutomationSection } from "@/components/AutomationSection";
import { DirectorySection } from "@/components/DirectorySection";
import { DiscoverySection } from "@/components/DiscoverySection";
import { EmailsSection } from "@/components/EmailsSection";
import { OnboardingSection } from "@/components/OnboardingSection";
import { ProfileSection } from "@/components/ProfileSection";
import { ReviewQueueSection } from "@/components/ReviewQueueSection";
import { TasksAndFocusSection } from "@/components/TasksAndFocusSection";
import { ThemeSwitcher } from "@/components/ThemeProvider";
import {
  api,
  getStoredToken,
  setStoredToken,
  type DashboardStats,
  type HealthResponse,
  type User,
} from "@/lib/api";

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [activeSection, setActiveSection] = useState("dashboard");

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        const healthData = await api.health();
        if (!cancelled) setHealth(healthData);
      } catch {
        if (!cancelled) setHealth(null);
      }

      const token = getStoredToken();
      if (!token) {
        if (!cancelled) setLoading(false);
        return;
      }

      try {
        const currentUser = await api.me(token);
        if (!cancelled) {
          setUser(currentUser);
          try {
            setStats(await api.getApplicationStats());
          } catch {
            // Non-blocking stats load
          }
        }
      } catch {
        setStoredToken(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    api
      .getApplicationStats()
      .then(setStats)
      .catch(() => {});
  }, [user, activeSection]);

  async function handleAuthSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const result =
        mode === "register"
          ? await api.register({ email, full_name: fullName, password })
          : await api.login({ email, password });
      setStoredToken(result.access_token);
      setUser(result.user);
      try {
        setStats(await api.getApplicationStats());
      } catch {
        // ignore
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setPassword("");
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-sm text-ink-secondary">
        Initializing InternPilot...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas p-6">
        <div className="ip-card w-full max-w-md p-8">
          <div className="mb-6 flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-sm font-bold text-primary-ink">
                IP
              </div>
              <div>
                <h1 className="text-xl font-semibold tracking-tight text-ink">InternPilot</h1>
                <p className="text-xs text-ink-muted">
                  Autonomous Career &amp; Application Assistant
                </p>
              </div>
            </div>
            <ThemeSwitcher />
          </div>

          <div className="mb-5 flex rounded-lg border border-line-subtle bg-surface-elevated p-1 text-sm">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 rounded-md py-1.5 font-medium transition ${
                mode === "login"
                  ? "bg-primary text-primary-ink"
                  : "text-ink-secondary hover:text-ink"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`flex-1 rounded-md py-1.5 font-medium transition ${
                mode === "register"
                  ? "bg-primary text-primary-ink"
                  : "text-ink-secondary hover:text-ink"
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleAuthSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Sharma"
                  className="ip-input"
                />
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="alex@example.com"
                className="ip-input"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Password
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="ip-input"
              />
            </div>

            {error && <div className="ip-alert-error px-3 py-2 text-xs">{error}</div>}

            <button
              type="submit"
              disabled={submitting}
              className="ip-btn-primary w-full px-4 py-2.5 text-sm"
            >
              {submitting
                ? "Please wait..."
                : mode === "register"
                  ? "Create InternPilot Account"
                  : "Sign In to Workspace"}
            </button>
          </form>

          <div className="mt-6 flex items-center justify-between border-t border-line-subtle pt-4 text-xs text-ink-muted">
            <span>
              Backend API:{" "}
              <span className={health?.status === "ok" ? "text-ink-primaryAccent" : "text-ink-mustard"}>
                {health?.status === "ok" ? "Online" : "Offline"}
              </span>
            </span>
            <span>Env: {health?.environment ?? "unknown"}</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <AppShell
      user={user}
      health={health}
      pendingCount={stats?.pending_reviews ?? 0}
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      onLogout={handleLogout}
    >
      {activeSection === "dashboard" ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <Compass className="h-4 w-4 text-ink-primaryAccent" />
                Discovered Jobs
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink">
                {stats?.total_jobs_discovered ?? 0}
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                {stats?.eligible_jobs ?? 0} eligible to apply
              </p>
            </div>

            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <ClipboardCheck className="h-4 w-4 text-ink-mustard" />
                Pending Reviews
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink">
                {stats?.pending_reviews ?? 0}
              </p>
              <button
                type="button"
                onClick={() => setActiveSection("review")}
                className="mt-1 text-xs font-medium text-ink-primaryAccent hover:underline"
              >
                Open Review Queue &rarr;
              </button>
            </div>

            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <Briefcase className="h-4 w-4 text-ink-secondaryAccent" />
                Applications Tracked
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink">
                {stats?.total_applications ?? 0}
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                {stats?.submitted ?? 0} submitted &bull; {stats?.interviews ?? 0} interviews
              </p>
            </div>

            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <Workflow className="h-4 w-4 text-ink-primaryAccent" />
                Follow-Ups &amp; Failures
              </div>
              <p className="mt-2 text-2xl font-semibold text-ink">
                {stats?.upcoming_follow_ups ?? 0}
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                {stats?.failed_submissions ?? 0} failed &bull; {stats?.awaiting_approval ?? 0} awaiting approval
              </p>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-ink-secondary">
                <ShieldCheck className="h-4 w-4 text-ink-primaryAccent" />
                Platform Ready (M1–M10)
              </div>
              <p className="mt-2 text-lg font-semibold text-ink">
                Full Workflow Operational
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                Discovery, matching, verification, tracking, Gmail drafts, persistent workers, follow-ups, focus mode, and privacy controls are live.
              </p>
            </div>

            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-ink-secondary">
                <Workflow className="h-4 w-4 text-ink-secondaryAccent" />
                Automation Mode
              </div>
              <p className="mt-2 text-lg font-semibold text-ink">Review Mode</p>
              <p className="mt-1 text-xs text-ink-muted">
                Safe default: no application is submitted without your explicit rules or approval.
              </p>
            </div>

            <div className="ip-card p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-ink-secondary">
                <Sparkles className="h-4 w-4 text-ink-mustard" />
                Quick Start Guide
              </div>
              <p className="mt-2 text-lg font-semibold text-ink">Onboarding &amp; Privacy</p>
              <button
                type="button"
                onClick={() => setActiveSection("onboarding")}
                className="mt-1 text-xs font-medium text-ink-primaryAccent hover:underline"
              >
                Open Setup Roadmap &rarr;
              </button>
            </div>
          </div>

          <div className="ip-card p-6">
            <h3 className="text-sm font-semibold text-ink">Platform Roadmap Progress</h3>
            <p className="mt-1 text-xs text-ink-muted">
              All 10 milestones built, migrated, and verified with automated tests.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {[
                { name: "M1: Architecture & Data Model", done: true },
                { name: "M2: Auth, DB & App Shell", done: true },
                { name: "M3: Career Profile & Resume Parser", done: true },
                { name: "M4: Job Discovery & HR Directory", done: true },
                { name: "M5: Eligibility, Matching & Verification", done: true },
                { name: "M6: Application Tracker & Lifecycle", done: true },
                { name: "M7: Gmail OAuth & Email Drafts", done: true },
                { name: "M8: Persistent Workers & Schedules", done: true },
                { name: "M9: Follow-Ups, Tasks & Focus Mode", done: true },
                { name: "M10: Onboarding, Privacy & Hardening", done: true },
              ].map((step) => (
                <div
                  key={step.name}
                  className="flex items-center justify-between rounded-lg border border-line-subtle bg-surface-elevated px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-ink">{step.name}</span>
                  <span className={step.done ? "ip-badge ip-badge-primary" : "ip-badge"}>
                    {step.done ? "Done" : "Queued"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : activeSection === "discovery" ? (
        <DiscoverySection />
      ) : activeSection === "review" ? (
        <ReviewQueueSection />
      ) : activeSection === "applications" ? (
        <ApplicationsSection />
      ) : activeSection === "directory" ? (
        <DirectorySection />
      ) : activeSection === "profile" ? (
        <ProfileSection />
      ) : activeSection === "emails" ? (
        <EmailsSection />
      ) : activeSection === "tasks" ? (
        <TasksAndFocusSection />
      ) : activeSection === "automation" ? (
        <AutomationSection />
      ) : activeSection === "onboarding" ? (
        <OnboardingSection
          onNavigate={setActiveSection}
          onAccountDeleted={handleLogout}
        />
      ) : (
        <div className="ip-card border-dashed p-8 text-center">
          <p className="text-sm font-medium text-ink">
            Section scheduled in upcoming milestone
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            This view is wired into the navigation shell and will be implemented in its dedicated milestone.
          </p>
        </div>
      )}
    </AppShell>
  );
}
