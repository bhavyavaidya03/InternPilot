"use client";

import { useEffect, useState } from "react";
import { Bell, Pause, Play, RefreshCw, RotateCcw, Server, Trash2 } from "lucide-react";
import {
  api,
  type AutomationSchedule,
  type AutomationStatus,
  type BackgroundTask,
  type NotificationItem,
} from "@/lib/api";

export function AutomationSection() {
  const [status, setStatus] = useState<AutomationStatus | null>(null);
  const [tasks, setTasks] = useState<BackgroundTask[]>([]);
  const [schedules, setSchedules] = useState<AutomationSchedule[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const [schedName, setSchedName] = useState("");
  const [schedTask, setSchedTask] = useState<
    "run_autonomous_pipeline" | "evaluate_pending_jobs" | "check_freshness"
  >("run_autonomous_pipeline");
  const [schedInterval, setSchedInterval] = useState(60);

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    try {
      const [st, t, sc, n] = await Promise.all([
        api.getAutomationStatus(),
        api.listTasks(),
        api.listSchedules(),
        api.listNotifications(),
      ]);
      setStatus(st);
      setTasks(t);
      setSchedules(sc);
      setNotifications(n);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load automation status");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleCreateSchedule(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await api.createSchedule({
        name: schedName,
        task_type: schedTask,
        interval_minutes: schedInterval,
      });
      setSchedName("");
      setMessage("Recurring schedule created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create schedule");
    }
  }

  return (
    <div className="space-y-5">
      <div className="ip-card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Server className="h-4 w-4 text-ink-primaryAccent" />
            Persistent Background Automation
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            Mode: <span className="font-medium text-ink">{status?.automation_mode ?? "review"}</span> &bull;{" "}
            State:{" "}
            <span
              className={`font-semibold ${
                status?.automation_paused ? "text-ink-mustard" : "text-ink-primaryAccent"
              }`}
            >
              {status?.automation_paused ? "Paused" : "Active"}
            </span>{" "}
            &bull; Standalone worker command:{" "}
            <code className="rounded border border-line-subtle bg-surface-elevated px-1.5 py-0.5 text-[11px] text-ink">
              python -m app.worker.runner
            </code>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {status?.automation_paused ? (
            <button
              type="button"
              onClick={async () => {
                await api.resumeAutomation();
                setMessage("Background automation resumed.");
                await loadAll();
              }}
              className="ip-btn-primary px-3 py-1.5 text-xs"
            >
              <Play className="h-3.5 w-3.5" /> Resume
            </button>
          ) : (
            <button
              type="button"
              onClick={async () => {
                await api.pauseAutomation();
                setMessage("Background automation paused.");
                await loadAll();
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-accent/45 bg-accent-soft px-3 py-1.5 text-xs font-medium text-ink-mustard transition hover:opacity-90"
            >
              <Pause className="h-3.5 w-3.5" /> Pause All
            </button>
          )}
          <button
            type="button"
            onClick={async () => {
              await api.enqueueTask({ task_type: "run_autonomous_pipeline" });
              const res = await api.runWorkerCycle();
              setMessage(`Ran worker cycle (${res.processed_count} task(s) processed).`);
              await loadAll();
            }}
            className="ip-btn-secondary px-3 py-1.5 text-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Run Pipeline Cycle Now
          </button>
        </div>
      </div>

      {message && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{message}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      <div className="grid gap-4 sm:grid-cols-4">
        {[
          { label: "Queued / Retry", val: status?.queued_tasks ?? 0 },
          { label: "Running", val: status?.running_tasks ?? 0 },
          { label: "Completed", val: status?.completed_tasks ?? 0 },
          { label: "Dead Letter", val: status?.dead_letter_tasks ?? 0 },
        ].map((card) => (
          <div key={card.label} className="ip-card p-4">
            <p className="text-xs text-ink-muted">{card.label}</p>
            <p className="mt-1 text-2xl font-semibold text-ink">{card.val}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="ip-card space-y-4 p-5">
          <h4 className="text-sm font-semibold text-ink">
            Recurring Schedules ({schedules.length})
          </h4>
          <form onSubmit={handleCreateSchedule} className="grid gap-2.5 sm:grid-cols-3">
            <input
              type="text"
              required
              value={schedName}
              onChange={(e) => setSchedName(e.target.value)}
              placeholder="Schedule name *"
              className="ip-input py-1.5 text-xs"
            />
            <select
              value={schedTask}
              onChange={(e) => setSchedTask(e.target.value as typeof schedTask)}
              className="ip-input py-1.5 text-xs"
            >
              <option value="run_autonomous_pipeline">Evaluate &amp; Prepare Pipeline</option>
              <option value="evaluate_pending_jobs">Evaluate Pending Jobs</option>
              <option value="check_freshness">Check Listing Freshness</option>
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                min={5}
                value={schedInterval}
                onChange={(e) => setSchedInterval(Number(e.target.value))}
                className="ip-input w-20 py-1.5 text-xs"
                title="Interval minutes"
              />
              <button type="submit" className="ip-btn-primary flex-1 px-3 py-1.5 text-xs">
                Add
              </button>
            </div>
          </form>

          <div className="space-y-2">
            {schedules.map((sc) => (
              <div
                key={sc.id}
                className="ip-panel flex items-center justify-between p-2.5 text-xs"
              >
                <div>
                  <p className="font-medium text-ink">{sc.name}</p>
                  <p className="text-ink-muted">
                    {sc.task_type} &bull; every {sc.interval_minutes}m
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteSchedule(sc.id);
                    await loadAll();
                  }}
                  className="rounded p-1 text-ink-muted transition hover:bg-danger-soft hover:text-ink-danger"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="ip-card space-y-3 p-5">
          <div className="flex items-center justify-between">
            <h4 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
              <Bell className="h-4 w-4 text-ink-mustard" />
              Notifications ({status?.unread_notifications ?? 0} unread)
            </h4>
            <button
              type="button"
              onClick={async () => {
                await api.markAllNotificationsRead();
                await loadAll();
              }}
              className="text-xs font-medium text-ink-primaryAccent hover:underline"
            >
              Mark all read
            </button>
          </div>
          <div className="max-h-72 space-y-2 overflow-auto">
            {notifications.length === 0 ? (
              <p className="py-4 text-center text-xs text-ink-muted">No notifications yet.</p>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  onClick={async () => {
                    if (!n.is_read) {
                      await api.markNotificationRead(n.id);
                      await loadAll();
                    }
                  }}
                  className={`cursor-pointer rounded-lg border p-2.5 text-xs transition ${
                    n.is_read
                      ? "border-line-subtle bg-surface-elevated text-ink-secondary"
                      : "border-primary/40 bg-surface-selected text-ink"
                  }`}
                >
                  <p className="font-semibold">{n.title}</p>
                  <p className="mt-0.5 text-[11px] text-ink-secondary">{n.message}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <div className="ip-card p-5">
        <h4 className="mb-3 text-sm font-semibold text-ink">
          Recent Background Tasks &amp; Dead-Letter Queue
        </h4>
        {tasks.length === 0 ? (
          <p className="text-xs text-ink-muted">No background tasks queued yet.</p>
        ) : (
          <div className="space-y-2">
            {tasks.map((t) => (
              <div
                key={t.id}
                className="ip-panel flex flex-wrap items-center justify-between gap-2 p-3 text-xs"
              >
                <div>
                  <span className="font-semibold text-ink">{t.task_type}</span>{" "}
                  <span className="text-ink-muted">
                    (attempts: {t.attempts}/{t.max_attempts})
                  </span>
                  {t.last_error && <p className="mt-0.5 text-ink-danger">{t.last_error}</p>}
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`ip-badge text-[10px] ${
                      t.status === "completed"
                        ? "ip-badge-primary"
                        : t.status === "dead_letter"
                          ? "ip-badge-danger"
                          : ""
                    }`}
                  >
                    {t.status}
                  </span>
                  {t.status === "dead_letter" && (
                    <button
                      type="button"
                      onClick={async () => {
                        await api.retryTask(t.id);
                        await loadAll();
                      }}
                      className="ip-btn-ghost px-2 py-0.5 text-[11px]"
                    >
                      <RotateCcw className="h-3 w-3" /> Retry
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
