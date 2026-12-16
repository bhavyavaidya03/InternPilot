"use client";

import { useEffect, useState } from "react";
import { Building2, Globe, Mail, Search, ShieldCheck, ShieldQuestion } from "lucide-react";
import { api, type Company, type RecruiterContact } from "@/lib/api";

export function DirectorySection() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [contacts, setContacts] = useState<RecruiterContact[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>("");
  const [contactQuery, setContactQuery] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [companyName, setCompanyName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [careersUrl, setCareersUrl] = useState("");

  const [contactEmail, setContactEmail] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactRole, setContactRole] = useState("");
  const [contactSourceUrl, setContactSourceUrl] = useState("");
  const [contactStatus, setContactStatus] = useState<
    "verified_official" | "public_unverified" | "inferred_unverified"
  >("public_unverified");

  async function loadDirectory(companyId?: string, q?: string) {
    try {
      const [comps, conts] = await Promise.all([
        api.listCompanies(),
        api.listContacts({
          company_id: companyId || undefined,
          q: q || undefined,
        }),
      ]);
      setCompanies(comps);
      setContacts(conts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load directory");
    }
  }

  useEffect(() => {
    loadDirectory();
  }, []);

  async function handleAddCompany(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await api.createCompany({
        name: companyName,
        website_url: websiteUrl || undefined,
        careers_url: careersUrl || undefined,
      });
      setCompanyName("");
      setWebsiteUrl("");
      setCareersUrl("");
      setSelectedCompanyId(created.id);
      setMessage(`Saved company "${created.name}".`);
      await loadDirectory(created.id, contactQuery);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save company");
    }
  }

  async function handleDiscoverContacts(companyId: string) {
    setError(null);
    setMessage(null);
    try {
      const res = await api.discoverCompanyContacts(companyId);
      setMessage(res.message);
      await loadDirectory(selectedCompanyId, contactQuery);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Contact discovery failed");
    }
  }

  async function handleAddContact(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCompanyId) {
      setError("Select or create a company first.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await api.createContact({
        company_id: selectedCompanyId,
        full_name: contactName || undefined,
        role_title: contactRole || undefined,
        email: contactEmail || undefined,
        source_url: contactSourceUrl || undefined,
        verification_status: contactStatus,
      });
      setContactEmail("");
      setContactName("");
      setContactRole("");
      setContactSourceUrl("");
      setMessage("Recruiter contact added.");
      await loadDirectory(selectedCompanyId, contactQuery);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add contact");
    }
  }

  return (
    <div className="space-y-5">
      {message && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{message}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="ip-card space-y-4 p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Building2 className="h-4 w-4 text-ink-primaryAccent" />
            Companies ({companies.length})
          </h3>

          <form onSubmit={handleAddCompany} className="space-y-2.5 border-b border-line-subtle pb-4">
            <input
              type="text"
              required
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Company name *"
              className="ip-input py-1.5"
            />
            <input
              type="url"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="Official website (https://...)"
              className="ip-input py-1.5"
            />
            <input
              type="url"
              value={careersUrl}
              onChange={(e) => setCareersUrl(e.target.value)}
              placeholder="Careers page URL (https://...)"
              className="ip-input py-1.5"
            />
            <button type="submit" className="ip-btn-primary w-full py-1.5 text-xs">
              Add / Update Company
            </button>
          </form>

          <div className="space-y-2">
            <button
              type="button"
              onClick={() => {
                setSelectedCompanyId("");
                loadDirectory("", contactQuery);
              }}
              className={`w-full rounded-lg border px-3 py-2 text-left text-xs font-medium transition ${
                selectedCompanyId === ""
                  ? "border-primary/40 bg-surface-selected text-ink-primaryAccent"
                  : "border-transparent bg-surface-elevated text-ink-secondary hover:bg-surface-hover hover:text-ink"
              }`}
            >
              All Companies
            </button>
            {companies.map((comp) => (
              <div
                key={comp.id}
                onClick={() => {
                  setSelectedCompanyId(comp.id);
                  loadDirectory(comp.id, contactQuery);
                }}
                className={`cursor-pointer rounded-lg border p-3 text-xs transition ${
                  selectedCompanyId === comp.id
                    ? "border-primary bg-surface-selected"
                    : "border-line-subtle bg-surface-elevated hover:border-line-strong"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{comp.name}</span>
                  {(comp.careers_url || comp.website_url) && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDiscoverContacts(comp.id);
                      }}
                      className="ip-btn-ghost px-2 py-0.5 text-[11px] text-ink-primaryAccent"
                    >
                      <Globe className="h-3 w-3" /> Scan HR Emails
                    </button>
                  )}
                </div>
                {comp.domain && <p className="mt-1 text-ink-muted">{comp.domain}</p>}
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 lg:col-span-2">
          <div className="ip-card p-5">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Mail className="h-4 w-4 text-ink-secondaryAccent" />
              Add Recruiter / HR Contact
            </h3>
            <p className="mt-0.5 text-xs text-ink-muted">
              Verified official contacts require a recorded source URL. Never mark guessed emails as verified.
            </p>
            <form onSubmit={handleAddContact} className="mt-3 grid gap-3 sm:grid-cols-2">
              <input
                type="email"
                required
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                placeholder="Email address *"
                className="ip-input py-1.5"
              />
              <input
                type="text"
                value={contactName}
                onChange={(e) => setContactName(e.target.value)}
                placeholder="Contact name"
                className="ip-input py-1.5"
              />
              <input
                type="text"
                value={contactRole}
                onChange={(e) => setContactRole(e.target.value)}
                placeholder="Role (e.g. Campus Recruiter)"
                className="ip-input py-1.5"
              />
              <select
                value={contactStatus}
                onChange={(e) => setContactStatus(e.target.value as typeof contactStatus)}
                className="ip-input py-1.5"
              >
                <option value="verified_official">Verified Official</option>
                <option value="public_unverified">Public (Unverified)</option>
                <option value="inferred_unverified">Inferred (Unverified)</option>
              </select>
              <input
                type="url"
                value={contactSourceUrl}
                onChange={(e) => setContactSourceUrl(e.target.value)}
                placeholder="Source URL (required for verified)"
                className="ip-input py-1.5 sm:col-span-2"
              />
              <button type="submit" className="ip-btn-secondary px-4 py-2 text-xs sm:col-span-2">
                Save Contact to Selected Company
              </button>
            </form>
          </div>

          <div className="ip-card p-5">
            <div className="mb-3 flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-2 h-4 w-4 text-ink-muted" />
                <input
                  type="text"
                  value={contactQuery}
                  onChange={(e) => setContactQuery(e.target.value)}
                  placeholder="Search contacts by name, role, or email..."
                  className="ip-input py-1.5 pl-9"
                />
              </div>
              <button
                type="button"
                onClick={() => loadDirectory(selectedCompanyId, contactQuery)}
                className="ip-btn-ghost px-3 py-1.5 text-xs"
              >
                Search
              </button>
            </div>

            {contacts.length === 0 ? (
              <p className="py-6 text-center text-xs text-ink-muted">
                No contacts recorded yet for this filter.
              </p>
            ) : (
              <div className="space-y-2.5">
                {contacts.map((c) => (
                  <div
                    key={c.id}
                    className="ip-panel flex flex-wrap items-center justify-between gap-2 p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-ink">
                        {c.email ?? "(No email)"}{" "}
                        {c.full_name && (
                          <span className="font-normal text-ink-secondary">&bull; {c.full_name}</span>
                        )}
                      </p>
                      <p className="text-ink-muted">
                        {c.role_title ?? c.contact_type}
                        {c.source_url && (
                          <>
                            {" "}
                            &bull;{" "}
                            <a
                              href={c.source_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-ink-primaryAccent hover:underline"
                            >
                              Source
                            </a>
                          </>
                        )}
                      </p>
                    </div>
                    <span
                      className={`ip-badge ${
                        c.verification_status === "verified_official"
                          ? "ip-badge-primary"
                          : "ip-badge-accent"
                      }`}
                    >
                      {c.verification_status === "verified_official" ? (
                        <ShieldCheck className="h-3.5 w-3.5" />
                      ) : (
                        <ShieldQuestion className="h-3.5 w-3.5" />
                      )}
                      {c.verification_status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
