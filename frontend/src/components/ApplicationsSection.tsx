"use client";

import { useEffect, useState } from "react";
import { Briefcase, CheckCircle2, ExternalLink, Search, Send, ShieldAlert } from "lucide-react";
import { api, type Application, type ApplicationDetail } from "@/lib/api";

const STATUS_OPTIONS = [
  "application_prepared",
  "awaiting_approval",
  "submitted",
  "submission_failed",
  "under_review",
  "assessment_or_interview",
  "offer_received",
  "rejected",
  "withdrawn",
  "closed_or_expired",
];

export function ApplicationsSection() {
  const [apps, setApps] = useState<Application[]>([]);
  const [selected, setSelected] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [confirmationId, setConfirmationId] = useState("");
  const [manualConfirmed, setManualConfirmed] = useState(false);
  const [nextStatus, setNextStatus] = useState("under_review");
  const [statusReason, setStatusReason] = useState("");

  async function loadApps() {
    setLoading(true);
    try {
      setApps(
        await api.listApplications({
          q: query || undefined,
          status: statusFilter || undefined,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load applications");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadApps();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function selectApp(id: string) {
    setError(null);
    setMessage(null);
    try {
      setSelected(await api.getApplication(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load application details");
    }
  }

  async function handleConfirmSubmission(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    setMessage(null);
    try {
      const key = `ui-${selected.id}-${Date.now()}`;
      await api.submitApplication(selected.id, {
        idempotency_key: key,
        outcome: "submitted",
        confirmation_id: confirmationId || undefined,
        manual_confirmed: manualConfirmed,
      });
      setConfirmationId("");
      setManualConfirmed(false);
      setMessage("Submission recorded with verification evidence.");
      await loadApps();
      await selectApp(selected.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed");
    }
  }

  async function handleTransitionStatus(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    setMessage(null);
    try {
      await api.updateApplicationStatus(selected.id, {
        status: nextStatus,
        confidence: "user_reported",
        reason: statusReason || undefined,
      });
      setStatusReason("");
      setMessage(`Updated status to "${nextStatus.replaceAll("_", " ")}".`);
      await loadApps();
      await selectApp(selected.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update failed");
    }
  }

  return (
    <div className="space-y-5">
      <div className="ip-card flex flex-wrap items-center gap-2 p-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search applications by company or role..."
            className="ip-input py-1.5 pl-9"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="ip-input w-auto py-1.5"
        >
          <option value="">All Statuses</option>
          {STATUS_OPTIONS.map((st) => (
            <option key={st} value={st}>
              {st.replaceAll("_", " ")}
            </option>
          ))}
        </select>
        <button type="button" onClick={loadApps} className="ip-btn-ghost px-3.5 py-1.5 text-xs">
          Filter
        </button>
      </div>

      {message && (
        <div className="ip-alert-success flex items-center gap-2 px-3.5 py-2.5 text-xs">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {message}
        </div>
      )}
      {error && (
        <div className="ip-alert-error flex items-center gap-2 px-3.5 py-2.5 text-xs">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="space-y-3 lg:col-span-3">
          {loading ? (
            <div className="ip-card p-6 text-xs text-ink-muted">
              Loading tracked applications...
            </div>
          ) : apps.length === 0 ? (
            <div className="ip-card border-dashed p-8 text-center text-xs text-ink-muted">
              No applications prepared or submitted yet. Use &ldquo;Prepare Application&rdquo; from Job Discovery or Pending Review.
            </div>
          ) : (
            apps.map((app) => (
              <div
                key={app.id}
                onClick={() => selectApp(app.id)}
                className={`ip-card cursor-pointer p-4 transition ${
                  selected?.id === app.id
                    ? "border-primary bg-surface-selected"
                    : "hover:border-line-strong"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h4 className="flex items-center gap-2 text-sm font-semibold text-ink">
                      <Briefcase className="h-4 w-4 text-ink-primaryAccent" />
                      {app.job_title}
                    </h4>
                    <p className="text-xs text-ink-secondary">
                      {app.company_name} &bull; {app.source_platform} &bull; {app.application_method}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 text-[10px] font-medium">
                    <span
                      className={`ip-badge ${
                        app.status === "submitted" || app.status === "offer_received"
                          ? "ip-badge-primary"
                          : app.status === "submission_failed" || app.status === "rejected"
                            ? "ip-badge-danger"
                            : app.status === "awaiting_approval"
                              ? "ip-badge-accent"
                              : "ip-badge-secondary"
                      }`}
                    >
                      {app.status.replaceAll("_", " ")}
                    </span>
                    <span className="ip-badge">{app.status_confidence}</span>
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-3 text-[11px] text-ink-muted">
                  {app.match_score_snapshot !== null && (
                    <span>Match: {app.match_score_snapshot}/100</span>
                  )}
                  {app.elapsed_days !== null && <span>Elapsed: {app.elapsed_days}d</span>}
                  {app.next_action && <span>Next: {app.next_action}</span>}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="ip-card p-5 lg:col-span-2">
          {selected ? (
            <div className="space-y-4 text-xs">
              <div>
                <h4 className="text-base font-semibold text-ink">{selected.job_title}</h4>
                <p className="text-ink-secondary">{selected.company_name}</p>
                {selected.application_url && (
                  <a
                    href={selected.application_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 font-medium text-ink-primaryAccent hover:underline"
                  >
                    Open Application Portal <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              {selected.prepared_payload.missing_fields &&
                selected.prepared_payload.missing_fields.length > 0 && (
                  <div className="rounded-lg border border-accent/40 bg-accent-soft p-3 text-ink-mustard">
                    Missing mandatory fields:{" "}
                    {selected.prepared_payload.missing_fields.join(", ")}
                  </div>
                )}

              {(selected.status === "application_prepared" ||
                selected.status === "awaiting_approval" ||
                selected.status === "submission_failed") && (
                <form
                  onSubmit={handleConfirmSubmission}
                  className="ip-panel space-y-2.5 p-3"
                >
                  <p className="font-semibold text-ink">Record Submission</p>
                  <input
                    type="text"
                    value={confirmationId}
                    onChange={(e) => setConfirmationId(e.target.value)}
                    placeholder="Confirmation / Receipt ID (if available)"
                    className="ip-input py-1.5 text-xs"
                  />
                  <label className="flex items-center gap-2 text-ink-secondary">
                    <input
                      type="checkbox"
                      checked={manualConfirmed}
                      onChange={(e) => setManualConfirmed(e.target.checked)}
                    />
                    I completed &amp; confirmed this submission
                  </label>
                  <button type="submit" className="ip-btn-primary w-full px-3 py-1.5 text-xs">
                    <Send className="h-3.5 w-3.5" /> Confirm Submitted
                  </button>
                </form>
              )}

              <form
                onSubmit={handleTransitionStatus}
                className="ip-panel space-y-2 p-3"
              >
                <p className="font-semibold text-ink">Update Lifecycle Status</p>
                <select
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                  className="ip-input py-1.5 text-xs"
                >
                  <option value="under_review">Under Review</option>
                  <option value="assessment_or_interview">Assessment or Interview</option>
                  <option value="offer_received">Offer Received</option>
                  <option value="rejected">Rejected</option>
                  <option value="withdrawn">Withdrawn</option>
                </select>
                <input
                  type="text"
                  value={statusReason}
                  onChange={(e) => setStatusReason(e.target.value)}
                  placeholder="Optional update reason/notes..."
                  className="ip-input py-1.5 text-xs"
                />
                <button type="submit" className="ip-btn-secondary w-full px-3 py-1.5 text-xs">
                  Update Status
                </button>
              </form>

              <div>
                <p className="font-semibold text-ink">
                  Status History ({selected.history.length})
                </p>
                <ul className="mt-1.5 space-y-1.5">
                  {selected.history.map((h) => (
                    <li key={h.id} className="ip-panel px-2.5 py-1.5 text-[11px]">
                      <span className="font-medium text-ink">
                        {h.to_status.replaceAll("_", " ")}
                      </span>{" "}
                      <span className="text-ink-muted">({h.confidence})</span>
                      {h.reason && <p className="text-ink-secondary">{h.reason}</p>}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <p className="text-xs text-ink-muted">
              Select any application to inspect prepared fields, confirm submission evidence, update status, and view attempt history.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
