"use client";

import { useEffect, useState } from "react";
import { BookOpen, CheckCircle2, Circle, Download, Shield, Trash2 } from "lucide-react";
import { api, type OnboardingGuidance } from "@/lib/api";

interface OnboardingSectionProps {
  onNavigate: (section: string) => void;
  onAccountDeleted: () => void;
}

export function OnboardingSection({ onNavigate, onAccountDeleted }: OnboardingSectionProps) {
  const [guidance, setGuidance] = useState<OnboardingGuidance | null>(null);
  const [deletePassword, setDeletePassword] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getOnboardingGuidance()
      .then(setGuidance)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load onboarding guidance"),
      );
  }, []);

  async function handleExport() {
    setError(null);
    try {
      const data = await api.exportAccountData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "internpilot-export.json";
      link.click();
      URL.revokeObjectURL(url);
      setMessage("Exported your InternPilot data as internpilot-export.json.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Data export failed");
    }
  }

  async function handleDeleteAccount(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.deleteAccount(deletePassword, confirmDelete);
      onAccountDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Account deletion failed");
    }
  }

  if (!guidance) {
    return (
      <div className="ip-card p-6 text-xs text-ink-muted">
        Loading career guidance &amp; onboarding roadmap...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {message && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{message}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      {/* Setup Checklist */}
      <div className="ip-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <BookOpen className="h-4 w-4 text-ink-primaryAccent" />
              Guided Setup Roadmap ({guidance.completion_percent}% complete)
            </h3>
            <p className="mt-1 text-xs text-ink-secondary">{guidance.tailored_tip}</p>
          </div>
        </div>

        <div className="h-2 w-full overflow-hidden rounded-full bg-surface-elevated">
          <div
            className="h-full rounded-full bg-primary transition-all"
            style={{ width: `${guidance.completion_percent}%` }}
          />
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {guidance.checklist.map((step) => (
            <div
              key={step.key}
              onClick={() => onNavigate(step.target_section)}
              className="ip-panel cursor-pointer p-3.5 text-xs transition hover:border-primary/45"
            >
              <div className="flex items-center gap-2 font-semibold text-ink">
                {step.completed ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-ink-primaryAccent" />
                ) : (
                  <Circle className="h-4 w-4 shrink-0 text-ink-muted" />
                )}
                {step.title}
              </div>
              <p className="mt-1 text-[11px] text-ink-muted">{step.description}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Career Guidance Topics */}
      <div className="grid gap-4 md:grid-cols-2">
        {guidance.topics.map((topic) => (
          <div key={topic.id} className="ip-card p-5">
            <h4 className="text-sm font-semibold text-ink">{topic.title}</h4>
            <p className="mt-1 text-xs text-ink-secondary">{topic.summary}</p>
            <ul className="mt-3 list-disc space-y-1.5 pl-4 text-xs text-ink-secondary">
              {topic.key_points.map((pt) => (
                <li key={pt}>{pt}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      {/* Privacy, Export & Account Deletion */}
      <div className="ip-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Shield className="h-4 w-4 text-ink-secondaryAccent" />
            Data Privacy, Export &amp; Account Control
          </h3>
          <button type="button" onClick={handleExport} className="ip-btn-ghost px-3 py-1.5 text-xs">
            <Download className="h-3.5 w-3.5" /> Export My Data (JSON)
          </button>
        </div>

        <p className="text-xs text-ink-secondary">{guidance.privacy_notice.purpose}</p>
        <div className="grid gap-4 text-xs md:grid-cols-2">
          <div className="ip-panel p-3">
            <p className="font-semibold text-ink">Data Stored</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-ink-secondary">
              {guidance.privacy_notice.collected_data.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
          <div className="ip-panel p-3">
            <p className="font-semibold text-ink">Your Controls</p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-ink-secondary">
              {guidance.privacy_notice.controls.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>

        <form
          onSubmit={handleDeleteAccount}
          className="space-y-2.5 rounded-lg border border-danger-border bg-danger-soft p-4 text-xs"
        >
          <p className="font-semibold text-ink-danger">Danger Zone: Permanently Delete Account</p>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="password"
              required
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
              placeholder="Confirm current password"
              className="ip-input w-auto py-1.5 text-xs"
            />
            <label className="flex items-center gap-1.5 text-ink-danger">
              <input
                type="checkbox"
                checked={confirmDelete}
                onChange={(e) => setConfirmDelete(e.target.checked)}
              />
              Permanently delete my account, resumes, and application records
            </label>
            <button
              type="submit"
              disabled={!confirmDelete || !deletePassword}
              className="ip-btn-danger px-3 py-1.5 text-xs"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete Account
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
