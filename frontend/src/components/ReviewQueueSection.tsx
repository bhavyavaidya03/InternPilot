"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Check, ClipboardCheck, RefreshCw, ShieldCheck, X } from "lucide-react";
import { api, type ReviewQueueItem } from "@/lib/api";

export function ReviewQueueSection() {
  const [items, setItems] = useState<ReviewQueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [notesByJob, setNotesByJob] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadQueue() {
    setLoading(true);
    try {
      setItems(await api.getReviewQueue(false));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review queue");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadQueue();
  }, []);

  async function handleEvaluatePending() {
    setError(null);
    setMessage(null);
    try {
      const res = await api.evaluatePendingJobs();
      setMessage(
        `Evaluated ${res.evaluated_count} job(s): ${res.eligible_count} eligible, ${res.pending_review_count} pending review, ${res.ineligible_count} ineligible.`,
      );
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch evaluation failed");
    }
  }

  async function handleDecision(jobId: string, decision: "approve" | "reject") {
    setError(null);
    setMessage(null);
    try {
      await api.decideReview(jobId, decision, notesByJob[jobId]);
      setMessage(`Recorded decision: ${decision}.`);
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision");
    }
  }

  return (
    <div className="space-y-5">
      <div className="ip-card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <ClipboardCheck className="h-4 w-4 text-ink-mustard" />
            Pending-Review Queue ({items.length})
          </h3>
          <p className="text-xs text-ink-muted">
            Opportunities with incomplete verification, high-risk warnings, or moderate match scores wait here for your explicit decision.
          </p>
        </div>
        <button
          type="button"
          onClick={handleEvaluatePending}
          className="ip-btn-primary px-3.5 py-2 text-xs"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Evaluate Newly Discovered Jobs
        </button>
      </div>

      {message && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{message}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      {loading ? (
        <div className="ip-card p-6 text-xs text-ink-muted">Loading pending review items...</div>
      ) : items.length === 0 ? (
        <div className="ip-card border-dashed p-8 text-center text-xs text-ink-muted">
          No jobs currently waiting in your pending-review queue.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map(({ job, match, verification_evidence }) => (
            <div key={job.id} className="ip-card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h4 className="text-base font-semibold text-ink">{job.title}</h4>
                  <p className="text-xs text-ink-secondary">
                    {job.company_name} &bull; {job.location ?? "Unspecified"} &bull;{" "}
                    {job.source_platform}
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  {match && (
                    <span className="ip-badge ip-badge-secondary font-semibold">
                      Match {match.match_score}/100
                    </span>
                  )}
                  <span
                    className={`ip-badge ${
                      job.verification_status === "high_risk"
                        ? "ip-badge-danger"
                        : job.verification_status === "verified_high_confidence"
                          ? "ip-badge-primary"
                          : "ip-badge-accent"
                    }`}
                  >
                    {job.verification_status === "high_risk" ? (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    ) : (
                      <ShieldCheck className="h-3.5 w-3.5" />
                    )}
                    {job.verification_status}
                  </span>
                </div>
              </div>

              {match && (
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div className="ip-panel space-y-2 p-3 text-xs">
                    <p className="font-semibold text-ink">Match &amp; Review Reasons</p>
                    <p className="text-ink-secondary">{match.methodology_explanation}</p>
                    {match.review_reasons.length > 0 && (
                      <ul className="list-disc space-y-1 pl-4 text-ink-mustard">
                        {match.review_reasons.map((reason) => (
                          <li key={reason}>{reason}</li>
                        ))}
                      </ul>
                    )}
                    {match.matched_skills.length > 0 && (
                      <p className="text-ink-primaryAccent">
                        Matched skills: {match.matched_skills.join(", ")}
                      </p>
                    )}
                    {match.missing_skills.length > 0 && (
                      <p className="text-ink-muted">
                        Missing skills: {match.missing_skills.join(", ")}
                      </p>
                    )}
                  </div>

                  <div className="ip-panel space-y-2 p-3 text-xs">
                    <p className="font-semibold text-ink">Verification Evidence</p>
                    <ul className="space-y-1.5">
                      {verification_evidence.map((ev) => (
                        <li
                          key={ev.id}
                          className={`rounded-md border px-2 py-1 ${
                            ev.outcome === "fail"
                              ? "border-danger-border bg-danger-soft text-ink-danger"
                              : ev.outcome === "warn"
                                ? "border-accent/40 bg-accent-soft text-ink-mustard"
                                : "border-primary/35 bg-surface-selected text-ink-primaryAccent"
                          }`}
                        >
                          <span className="font-medium">{ev.check_name}:</span> {ev.summary}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line-subtle pt-3">
                <input
                  type="text"
                  value={notesByJob[job.id] ?? ""}
                  onChange={(e) =>
                    setNotesByJob({ ...notesByJob, [job.id]: e.target.value })
                  }
                  placeholder="Optional decision notes..."
                  className="ip-input flex-1 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={!match?.eligibility_passed}
                  onClick={() => handleDecision(job.id, "approve")}
                  className="ip-btn-primary px-3.5 py-1.5 text-xs"
                >
                  <Check className="h-3.5 w-3.5" /> Approve
                </button>
                <button
                  type="button"
                  onClick={() => handleDecision(job.id, "reject")}
                  className="ip-btn-danger px-3.5 py-1.5 text-xs"
                >
                  <X className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
