"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Mail, Save, Send, ShieldAlert, Unlink } from "lucide-react";
import {
  api,
  type EmailDraft,
  type EmailTemplateInfo,
  type GmailStatus,
  type JobListing,
} from "@/lib/api";

export function EmailsSection() {
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [templates, setTemplates] = useState<EmailTemplateInfo[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [jobs, setJobs] = useState<JobListing[]>([]);
  const [selected, setSelected] = useState<EmailDraft | null>(null);

  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedTemplate, setSelectedTemplate] = useState("ats_direct_application");
  const [recipientOverride, setRecipientOverride] = useState("");
  const [customNote, setCustomNote] = useState("");

  const [editRecipient, setEditRecipient] = useState("");
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");
  const [approveSend, setApproveSend] = useState(false);

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    try {
      const [g, t, d, j] = await Promise.all([
        api.getGmailStatus(),
        api.listEmailTemplates(),
        api.listEmailDrafts(),
        api.listJobs(),
      ]);
      setGmail(g);
      setTemplates(t);
      setDrafts(d);
      setJobs(j);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load email workspace");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  function selectDraft(d: EmailDraft) {
    setSelected(d);
    setEditRecipient(d.recipient_email ?? "");
    setEditSubject(d.subject);
    setEditBody(d.body);
    setApproveSend(false);
  }

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await api.generateEmailDraft({
        job_listing_id: selectedJobId || undefined,
        template_key: selectedTemplate,
        recipient_email: recipientOverride || undefined,
        custom_note: customNote || undefined,
      });
      setCustomNote("");
      setRecipientOverride("");
      setMessage("Application email draft generated.");
      await loadAll();
      selectDraft(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate email draft");
    }
  }

  async function handleSaveEdits(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateEmailDraft(selected.id, {
        recipient_email: editRecipient || undefined,
        subject: editSubject,
        body: editBody,
      });
      setMessage("Draft changes saved.");
      await loadAll();
      selectDraft(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save draft");
    }
  }

  return (
    <div className="space-y-5">
      <div className="ip-card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Mail className="h-4 w-4 text-ink-primaryAccent" />
            Gmail Integration
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            {gmail?.connected
              ? `Connected as ${gmail.account_email ?? "Gmail user"} (${gmail.scopes.length} scope(s))`
              : gmail?.setup_instructions ?? "Connect Gmail via OAuth2 to save drafts or send approved emails."}
          </p>
        </div>
        {gmail?.connected ? (
          <button
            type="button"
            onClick={async () => {
              await api.disconnectGmail();
              setMessage("Gmail connection revoked and tokens cleared.");
              await loadAll();
            }}
            className="ip-btn-danger px-3 py-1.5 text-xs"
          >
            <Unlink className="h-3.5 w-3.5" /> Disconnect Gmail
          </button>
        ) : (
          <button
            type="button"
            disabled={!gmail?.configured}
            onClick={async () => {
              const { authorization_url } = await api.authorizeGmail();
              window.open(authorization_url, "_blank", "noopener,noreferrer");
            }}
            className="ip-btn-primary px-3.5 py-2 text-xs"
          >
            Connect Gmail OAuth
          </button>
        )}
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

      <form onSubmit={handleGenerate} className="ip-card space-y-3 p-5">
        <h3 className="text-sm font-semibold text-ink">Write Application Email</h3>
        <div className="grid gap-3 md:grid-cols-3">
          <select
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="ip-input"
          >
            <option value="">Select Job Opportunity (optional)</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title} — {j.company_name}
              </option>
            ))}
          </select>
          <select
            value={selectedTemplate}
            onChange={(e) => setSelectedTemplate(e.target.value)}
            className="ip-input"
          >
            {templates.map((t) => (
              <option key={t.key} value={t.key}>
                {t.name}
              </option>
            ))}
          </select>
          <input
            type="email"
            value={recipientOverride}
            onChange={(e) => setRecipientOverride(e.target.value)}
            placeholder="Recipient email (auto-resolved if blank)"
            className="ip-input"
          />
        </div>
        <div className="flex flex-wrap gap-3">
          <input
            type="text"
            value={customNote}
            onChange={(e) => setCustomNote(e.target.value)}
            placeholder="Optional truthful highlight or project note..."
            className="ip-input flex-1"
          />
          <button type="submit" className="ip-btn-secondary px-4 py-2 text-xs">
            Generate Editable Draft
          </button>
        </div>
      </form>

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="space-y-2.5 lg:col-span-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
            Saved Drafts &amp; Sent Emails ({drafts.length})
          </h4>
          {drafts.length === 0 ? (
            <div className="ip-card border-dashed p-6 text-center text-xs text-ink-muted">
              No email drafts generated yet.
            </div>
          ) : (
            drafts.map((d) => (
              <div
                key={d.id}
                onClick={() => selectDraft(d)}
                className={`ip-card cursor-pointer p-3.5 text-xs transition ${
                  selected?.id === d.id
                    ? "border-primary bg-surface-selected"
                    : "hover:border-line-strong"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-semibold text-ink">{d.subject}</span>
                  <span
                    className={`ip-badge text-[10px] ${
                      d.status === "sent"
                        ? "ip-badge-primary"
                        : d.status === "gmail_draft"
                          ? "ip-badge-secondary"
                          : d.status === "send_failed"
                            ? "ip-badge-danger"
                            : ""
                    }`}
                  >
                    {d.status.replace("_", " ")}
                  </span>
                </div>
                <p className="mt-1 truncate text-ink-muted">
                  To: {d.recipient_email ?? "Not set"} &bull; {d.attachment_filename ?? "No attachment"}
                </p>
              </div>
            ))
          )}
        </div>

        <div className="ip-card p-5 lg:col-span-3">
          {selected ? (
            <form onSubmit={handleSaveEdits} className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-ink">
                  Draft Editor ({selected.status.replace("_", " ")})
                </span>
                {selected.mailto_url && (
                  <a
                    href={selected.mailto_url}
                    className="inline-flex items-center gap-1 text-ink-primaryAccent hover:underline"
                  >
                    Open in Email App <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">Recipient</label>
                <input
                  type="email"
                  disabled={selected.status === "sent"}
                  value={editRecipient}
                  onChange={(e) => setEditRecipient(e.target.value)}
                  className="ip-input py-1.5"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">Subject</label>
                <input
                  type="text"
                  disabled={selected.status === "sent"}
                  value={editSubject}
                  onChange={(e) => setEditSubject(e.target.value)}
                  className="ip-input py-1.5"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Body {selected.attachment_filename && `(Attachment: ${selected.attachment_filename})`}
                </label>
                <textarea
                  rows={9}
                  disabled={selected.status === "sent"}
                  value={editBody}
                  onChange={(e) => setEditBody(e.target.value)}
                  className="ip-input text-xs"
                />
              </div>

              {selected.status !== "sent" && (
                <div className="space-y-3 border-t border-line-subtle pt-3">
                  <div className="flex flex-wrap gap-2">
                    <button type="submit" className="ip-btn-ghost px-3 py-1.5 text-xs">
                      <Save className="h-3.5 w-3.5" /> Save Edits
                    </button>
                    <button
                      type="button"
                      disabled={!gmail?.connected}
                      onClick={async () => {
                        setError(null);
                        try {
                          const updated = await api.pushGmailDraft(selected.id);
                          setMessage("Saved draft in Gmail (not sent).");
                          await loadAll();
                          selectDraft(updated);
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Gmail draft failed");
                        }
                      }}
                      className="ip-btn-secondary px-3 py-1.5 text-xs"
                    >
                      Create Gmail Draft
                    </button>
                  </div>

                  <div className="ip-panel flex flex-wrap items-center justify-between gap-2 p-3">
                    <label className="flex items-center gap-2 text-ink-secondary">
                      <input
                        type="checkbox"
                        checked={approveSend}
                        onChange={(e) => setApproveSend(e.target.checked)}
                      />
                      I reviewed this message and approve sending via Gmail
                    </label>
                    <button
                      type="button"
                      disabled={!gmail?.connected || !approveSend}
                      onClick={async () => {
                        setError(null);
                        try {
                          const sent = await api.sendEmailDraft(selected.id, {
                            user_approved_send: approveSend,
                            confirm_unverified_recipient: true,
                          });
                          setMessage(`Email sent via Gmail (ID: ${sent.gmail_message_id}).`);
                          await loadAll();
                          selectDraft(sent);
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Send failed");
                        }
                      }}
                      className="ip-btn-primary px-3.5 py-1.5 text-xs"
                    >
                      <Send className="h-3.5 w-3.5" /> Send via Gmail
                    </button>
                  </div>
                </div>
              )}
            </form>
          ) : (
            <p className="text-xs text-ink-muted">
              Select a draft on the left or generate a new application email above.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
