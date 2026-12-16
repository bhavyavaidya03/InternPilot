"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Clock, Mail, Play, Plus, Sparkles, Square, Trash2 } from "lucide-react";
import {
  api,
  type Application,
  type FocusSession,
  type FollowUp,
  type ProductivitySummary,
  type TaskItem,
} from "@/lib/api";

export function TasksAndFocusSection() {
  const [summary, setSummary] = useState<ProductivitySummary | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [sessions, setSessions] = useState<FocusSession[]>([]);
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [submittedApps, setSubmittedApps] = useState<Application[]>([]);

  // New task form
  const [taskTitle, setTaskTitle] = useState("");
  const [taskPriority, setTaskPriority] = useState<"critical" | "high" | "medium" | "low">("high");
  const [taskRecurrence, setTaskRecurrence] = useState<"none" | "daily" | "weekly">("none");

  // Focus mode
  const [focusTitle, setFocusTitle] = useState("Application & Resume Sprint");
  const [focusMinutes, setFocusMinutes] = useState(25);
  const [strictMode, setStrictMode] = useState(false);
  const [remainingSeconds, setRemainingSeconds] = useState<number | null>(null);
  const [showStrictExit, setShowStrictExit] = useState(false);
  const [exitReason, setExitReason] = useState("");

  // Follow-up form
  const [selectedAppId, setSelectedAppId] = useState("");
  const [intervalDays, setIntervalDays] = useState(7);

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    try {
      const [sum, t, fs, fu, apps] = await Promise.all([
        api.getProductivitySummary(),
        api.listProductivityTasks(),
        api.listFocusSessions(),
        api.listFollowUps(),
        api.listApplications({ status: "submitted" }),
      ]);
      setSummary(sum);
      setTasks(t);
      setSessions(fs);
      setFollowUps(fu);
      setSubmittedApps(apps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load productivity workspace");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  const activeSession = sessions.find((s) => s.status === "active") ?? null;

  useEffect(() => {
    if (!activeSession) {
      setRemainingSeconds(null);
      return;
    }
    const updateTimer = () => {
      const diff = Math.max(
        0,
        Math.floor((new Date(activeSession.ends_at).getTime() - Date.now()) / 1000),
      );
      setRemainingSeconds(diff);
    };
    updateTimer();
    const handle = window.setInterval(updateTimer, 1000);
    return () => window.clearInterval(handle);
  }, [activeSession]);

  function formatCountdown(secs: number | null): string {
    if (secs === null) return "00:00";
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-4">
        {[
          { label: "Tasks Completed Today", val: summary?.tasks_completed_today ?? 0 },
          { label: "Tasks Completed (7d)", val: summary?.tasks_completed_week ?? 0 },
          { label: "Focus Minutes (7d)", val: summary?.focus_minutes_week ?? 0 },
          { label: "Pending Follow-Ups", val: summary?.pending_follow_ups ?? 0 },
        ].map((card) => (
          <div key={card.label} className="ip-card p-4">
            <p className="text-xs text-ink-muted">{card.label}</p>
            <p className="mt-1 text-2xl font-semibold text-ink">{card.val}</p>
          </div>
        ))}
      </div>

      {message && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{message}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Focus Mode */}
        <div className="ip-card space-y-4 p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Clock className="h-4 w-4 text-ink-primaryAccent" />
            Focus Mode
          </h3>
          {activeSession ? (
            <div className="space-y-3 rounded-xl border border-primary/40 bg-surface-selected p-4">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-ink">{activeSession.title}</span>
                {activeSession.strict_mode && (
                  <span className="ip-badge ip-badge-accent text-[10px]">Strict Mode</span>
                )}
              </div>
              <p className="font-mono text-3xl font-bold text-ink-primaryAccent">
                {formatCountdown(remainingSeconds)}
              </p>

              {!showStrictExit ? (
                <button
                  type="button"
                  onClick={async () => {
                    const isEarly = (remainingSeconds ?? 0) > 0;
                    if (activeSession.strict_mode && isEarly) {
                      setShowStrictExit(true);
                      return;
                    }
                    await api.stopFocusSession(activeSession.id, {
                      outcome: isEarly ? "exited_early" : "completed",
                      confirm_early_exit: true,
                    });
                    setMessage("Focus session ended.");
                    await loadAll();
                  }}
                  className="ip-btn-ghost px-3.5 py-2 text-xs"
                >
                  <Square className="h-3.5 w-3.5" /> End Focus Session
                </button>
              ) : (
                <div className="ip-panel space-y-2 border-accent/40 p-3 text-xs">
                  <p className="font-medium text-ink-mustard">
                    Strict focus mode confirmation: explain why you are ending early.
                  </p>
                  <input
                    type="text"
                    value={exitReason}
                    onChange={(e) => setExitReason(e.target.value)}
                    placeholder="Reason for early exit..."
                    className="ip-input py-1.5 text-xs"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        await api.stopFocusSession(activeSession.id, {
                          outcome: "exited_early",
                          confirm_early_exit: true,
                          exit_reason: exitReason || undefined,
                        });
                        setShowStrictExit(false);
                        setExitReason("");
                        await loadAll();
                      }}
                      className="ip-btn-danger px-3 py-1.5 text-xs"
                    >
                      Confirm Early Exit
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowStrictExit(false)}
                      className="ip-btn-ghost px-3 py-1.5 text-xs"
                    >
                      Stay Focused
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setError(null);
                try {
                  await api.startFocusSession({
                    title: focusTitle,
                    planned_minutes: focusMinutes,
                    strict_mode: strictMode,
                  });
                  await loadAll();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Could not start focus session");
                }
              }}
              className="space-y-3"
            >
              <input
                type="text"
                required
                value={focusTitle}
                onChange={(e) => setFocusTitle(e.target.value)}
                className="ip-input"
              />
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <select
                  value={focusMinutes}
                  onChange={(e) => setFocusMinutes(Number(e.target.value))}
                  className="ip-input w-auto py-1.5"
                >
                  <option value={15}>15 minutes</option>
                  <option value={25}>25 minutes</option>
                  <option value={45}>45 minutes</option>
                  <option value={60}>60 minutes</option>
                </select>
                <label className="flex items-center gap-1.5 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={strictMode}
                    onChange={(e) => setStrictMode(e.target.checked)}
                  />
                  Strict mode (deliberate early-exit confirmation)
                </label>
              </div>
              <button type="submit" className="ip-btn-primary px-4 py-2 text-xs">
                <Play className="h-3.5 w-3.5" /> Start Focus Session
              </button>
            </form>
          )}
        </div>

        {/* Follow-Up Automation */}
        <div className="ip-card space-y-4 p-5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Mail className="h-4 w-4 text-ink-secondaryAccent" />
              Follow-Up Automation ({followUps.length})
            </h3>
            <button
              type="button"
              onClick={async () => {
                const res = await api.processDueFollowUps();
                setMessage(`Processed due follow-ups: ${res.drafted} drafted, ${res.cancelled} cancelled.`);
                await loadAll();
              }}
              className="ip-btn-ghost px-2.5 py-1 text-xs"
            >
              Process Due
            </button>
          </div>

          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!selectedAppId) return;
              setError(null);
              try {
                await api.scheduleFollowUp(selectedAppId, intervalDays);
                setMessage("Follow-up reminder scheduled.");
                await loadAll();
              } catch (err) {
                setError(err instanceof Error ? err.message : "Could not schedule follow-up");
              }
            }}
            className="flex flex-wrap gap-2"
          >
            <select
              value={selectedAppId}
              onChange={(e) => setSelectedAppId(e.target.value)}
              className="ip-input flex-1 py-1.5 text-xs"
            >
              <option value="">Select submitted application...</option>
              {submittedApps.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.job_title} — {a.company_name}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              max={60}
              value={intervalDays}
              onChange={(e) => setIntervalDays(Number(e.target.value))}
              className="ip-input w-16 py-1.5 text-xs"
              title="Interval days"
            />
            <button type="submit" className="ip-btn-secondary px-3 py-1.5 text-xs">
              Schedule
            </button>
          </form>

          <div className="max-h-52 space-y-2 overflow-auto">
            {followUps.map((fu) => (
              <div
                key={fu.id}
                className="ip-panel flex items-center justify-between p-2.5 text-xs"
              >
                <div>
                  <p className="font-medium text-ink">
                    Follow-Up #{fu.sequence_number} ({fu.status})
                  </p>
                  <p className="text-ink-muted">
                    Due: {new Date(fu.scheduled_for).toLocaleDateString()}
                    {fu.cancel_reason && ` • ${fu.cancel_reason}`}
                  </p>
                </div>
                {fu.status === "draft_ready" && (
                  <button
                    type="button"
                    onClick={async () => {
                      setError(null);
                      try {
                        await api.sendFollowUp(fu.id, true);
                        setMessage("Follow-up sent.");
                        await loadAll();
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Follow-up send failed");
                      }
                    }}
                    className="ip-btn-primary px-2.5 py-1 text-xs"
                  >
                    Approve &amp; Send
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Task Manager */}
      <div className="ip-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-ink">Ordered Tasks ({tasks.length})</h3>
          <button
            type="button"
            onClick={async () => {
              const generated = await api.generateCareerTasks();
              setMessage(`Generated ${generated.length} task(s) from pending career actions.`);
              await loadAll();
            }}
            className="ip-btn-secondary px-3 py-1.5 text-xs"
          >
            <Sparkles className="h-3.5 w-3.5" /> Generate Career Tasks
          </button>
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await api.createProductivityTask({
              title: taskTitle,
              priority: taskPriority,
              recurrence: taskRecurrence,
            });
            setTaskTitle("");
            await loadAll();
          }}
          className="grid gap-2.5 sm:grid-cols-4"
        >
          <input
            type="text"
            required
            value={taskTitle}
            onChange={(e) => setTaskTitle(e.target.value)}
            placeholder="New task title..."
            className="ip-input py-1.5 sm:col-span-2"
          />
          <select
            value={taskPriority}
            onChange={(e) => setTaskPriority(e.target.value as typeof taskPriority)}
            className="ip-input py-1.5 text-xs"
          >
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <div className="flex gap-2">
            <select
              value={taskRecurrence}
              onChange={(e) => setTaskRecurrence(e.target.value as typeof taskRecurrence)}
              className="ip-input flex-1 py-1.5 text-xs"
            >
              <option value="none">One-time</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
            <button type="submit" className="ip-btn-primary px-3 py-1.5 text-xs">
              <Plus className="h-3.5 w-3.5" /> Add
            </button>
          </div>
        </form>

        <div className="space-y-2">
          {tasks.map((t) => (
            <div
              key={t.id}
              className="ip-panel flex items-center justify-between gap-2 p-3 text-xs"
            >
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={async () => {
                    await api.updateProductivityTask(t.id, {
                      status: t.status === "completed" ? "todo" : "completed",
                    });
                    await loadAll();
                  }}
                  className={`rounded-full p-1 transition ${
                    t.status === "completed"
                      ? "text-ink-primaryAccent"
                      : "text-ink-muted hover:text-ink-primaryAccent"
                  }`}
                >
                  <CheckCircle2 className="h-4 w-4" />
                </button>
                <div>
                  <p
                    className={`font-medium ${
                      t.status === "completed" ? "text-ink-muted line-through" : "text-ink"
                    }`}
                  >
                    {t.title}
                  </p>
                  <p className="text-[11px] text-ink-muted">
                    Priority:{" "}
                    <span
                      className={
                        t.priority === "critical"
                          ? "font-semibold text-ink-mustard"
                          : "text-ink-secondary"
                      }
                    >
                      {t.priority}
                    </span>{" "}
                    &bull; {t.recurrence}
                    {t.is_blocked && " • Blocked by dependency"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={async () => {
                  await api.deleteProductivityTask(t.id);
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
    </div>
  );
}
