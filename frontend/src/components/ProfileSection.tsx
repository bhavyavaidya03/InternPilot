"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, FileText, ShieldAlert, Star, Trash2, Upload } from "lucide-react";
import {
  api,
  type CareerPreference,
  type CareerPreferenceUpdate,
  type CareerProfile,
  type CareerProfileUpdate,
  type ResumeDetail,
  type ResumeSummary,
} from "@/lib/api";

function splitCsv(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function joinCsv(items: string[] | undefined): string {
  return (items ?? []).join(", ");
}

export function ProfileSection() {
  const [tab, setTab] = useState<"profile" | "preferences" | "resumes">("profile");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [profile, setProfile] = useState<CareerProfile | null>(null);
  const [preferences, setPreferences] = useState<CareerPreference | null>(null);
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [selectedResume, setSelectedResume] = useState<ResumeDetail | null>(null);

  const [skillsInput, setSkillsInput] = useState("");
  const [rolesInput, setRolesInput] = useState("");
  const [industriesInput, setIndustriesInput] = useState("");
  const [locationsInput, setLocationsInput] = useState("");
  const [excludedCompaniesInput, setExcludedCompaniesInput] = useState("");
  const [excludedRolesInput, setExcludedRolesInput] = useState("");
  const [excludedKeywordsInput, setExcludedKeywordsInput] = useState("");

  const [uploadLabel, setUploadLabel] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [prof, pref, resList] = await Promise.all([
        api.getProfile(),
        api.getPreferences(),
        api.listResumes(),
      ]);
      setProfile(prof);
      setPreferences(pref);
      setResumes(resList);
      setSkillsInput(joinCsv(prof.skills));
      setRolesInput(joinCsv(pref.preferred_roles));
      setIndustriesInput(joinCsv(pref.preferred_industries));
      setLocationsInput(joinCsv(pref.preferred_locations));
      setExcludedCompaniesInput(joinCsv(pref.excluded_companies));
      setExcludedRolesInput(joinCsv(pref.excluded_roles));
      setExcludedKeywordsInput(joinCsv(pref.excluded_keywords));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load profile data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!profile) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const payload: CareerProfileUpdate = {
        headline: profile.headline,
        summary: profile.summary,
        phone: profile.phone,
        location: profile.location,
        experience_level: profile.experience_level,
        graduation_year: profile.graduation_year,
        highest_degree: profile.highest_degree,
        institution: profile.institution,
        gpa: profile.gpa,
        linkedin_url: profile.linkedin_url,
        github_url: profile.github_url,
        portfolio_url: profile.portfolio_url,
        skills: splitCsv(skillsInput),
        education: profile.education,
        experience: profile.experience,
        projects: profile.projects,
        certifications: profile.certifications,
        work_authorization: profile.work_authorization,
      };
      const updated = await api.saveProfile(payload);
      setProfile(updated);
      setSkillsInput(joinCsv(updated.skills));
      setMessage("Career profile saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleSavePreferences(e: React.FormEvent) {
    e.preventDefault();
    if (!preferences) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const payload: CareerPreferenceUpdate = {
        preferred_roles: splitCsv(rolesInput),
        preferred_industries: splitCsv(industriesInput),
        preferred_categories: preferences.preferred_categories,
        preferred_locations: splitCsv(locationsInput),
        work_modes: preferences.work_modes,
        employment_types: preferences.employment_types,
        min_compensation_amount: preferences.min_compensation_amount,
        compensation_currency: preferences.compensation_currency,
        compensation_period: preferences.compensation_period,
        excluded_companies: splitCsv(excludedCompaniesInput),
        excluded_industries: preferences.excluded_industries,
        excluded_roles: splitCsv(excludedRolesInput),
        excluded_keywords: splitCsv(excludedKeywordsInput),
        automation_mode: preferences.automation_mode,
        require_approval_before_send: preferences.require_approval_before_send,
        autonomous_enabled: preferences.autonomous_enabled,
        automation_paused: preferences.automation_paused,
        min_match_score_for_auto: preferences.min_match_score_for_auto,
      };
      const updated = await api.savePreferences(payload);
      setPreferences(updated);
      setMessage("Preferences and automation settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences");
    } finally {
      setSaving(false);
    }
  }

  async function handleUploadResume(e: React.FormEvent) {
    e.preventDefault();
    if (!uploadFile) return;
    setUploading(true);
    setError(null);
    setMessage(null);
    try {
      const uploaded = await api.uploadResume(uploadFile, uploadLabel || undefined);
      setUploadFile(null);
      setUploadLabel("");
      setSelectedResume(uploaded);
      setResumes(await api.listResumes());
      setMessage(`Uploaded "${uploaded.label}" (v${uploaded.version}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload resume");
    } finally {
      setUploading(false);
    }
  }

  async function handleMergeDetectedSkills(skills: string[]) {
    if (!profile || skills.length === 0) return;
    const merged = Array.from(new Set([...splitCsv(skillsInput), ...skills]));
    setSkillsInput(merged.join(", "));
    setMessage("Detected skills added to your profile skills list. Click Save Profile to persist.");
    setTab("profile");
  }

  function toggleArrayValue<T extends string>(list: T[], value: T): T[] {
    return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
  }

  if (loading || !profile || !preferences) {
    return (
      <div className="ip-card p-6 text-sm text-ink-secondary">
        Loading career profile &amp; resumes...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line-subtle pb-3">
        <div className="flex gap-2">
          {[
            { id: "profile", label: "Career Profile" },
            { id: "preferences", label: "Preferences & Exclusions" },
            { id: "resumes", label: `Resumes (${resumes.length})` },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id as typeof tab);
                setMessage(null);
                setError(null);
              }}
              className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                tab === item.id
                  ? "bg-primary text-primary-ink"
                  : "border border-line bg-surface-elevated text-ink-secondary hover:bg-surface-hover hover:text-ink"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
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

      {tab === "profile" && (
        <form onSubmit={handleSaveProfile} className="ip-card space-y-5 p-6">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Headline
              </label>
              <input
                type="text"
                value={profile.headline ?? ""}
                onChange={(e) => setProfile({ ...profile, headline: e.target.value || null })}
                placeholder="e.g. Computer Science Graduate | Backend & Full-Stack"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Experience Level
              </label>
              <select
                value={profile.experience_level}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    experience_level: e.target.value as CareerProfile["experience_level"],
                  })
                }
                className="ip-input"
              >
                <option value="student">Student</option>
                <option value="fresher">Fresher / New Grad</option>
                <option value="junior">Junior (1-2 yrs)</option>
                <option value="mid">Mid-Level</option>
                <option value="senior">Senior</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Current Location
              </label>
              <input
                type="text"
                value={profile.location ?? ""}
                onChange={(e) => setProfile({ ...profile, location: e.target.value || null })}
                placeholder="City, Country"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">Phone</label>
              <input
                type="text"
                value={profile.phone ?? ""}
                onChange={(e) => setProfile({ ...profile, phone: e.target.value || null })}
                placeholder="+91 98xxxxxx"
                className="ip-input"
              />
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-4">
            <div className="md:col-span-2">
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Institution
              </label>
              <input
                type="text"
                value={profile.institution ?? ""}
                onChange={(e) => setProfile({ ...profile, institution: e.target.value || null })}
                placeholder="University / College"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Highest Degree
              </label>
              <input
                type="text"
                value={profile.highest_degree ?? ""}
                onChange={(e) =>
                  setProfile({ ...profile, highest_degree: e.target.value || null })
                }
                placeholder="B.Tech CSE / B.Com / MBA"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Graduation Year
              </label>
              <input
                type="number"
                value={profile.graduation_year ?? ""}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    graduation_year: e.target.value ? Number(e.target.value) : null,
                  })
                }
                placeholder="2026"
                className="ip-input"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-ink-secondary">
              Skills (comma-separated)
            </label>
            <input
              type="text"
              value={skillsInput}
              onChange={(e) => setSkillsInput(e.target.value)}
              placeholder="Python, SQL, React, Financial Modeling, Figma..."
              className="ip-input"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                LinkedIn URL
              </label>
              <input
                type="url"
                value={profile.linkedin_url ?? ""}
                onChange={(e) =>
                  setProfile({ ...profile, linkedin_url: e.target.value || null })
                }
                placeholder="https://linkedin.com/in/..."
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                GitHub URL
              </label>
              <input
                type="url"
                value={profile.github_url ?? ""}
                onChange={(e) => setProfile({ ...profile, github_url: e.target.value || null })}
                placeholder="https://github.com/..."
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Portfolio URL
              </label>
              <input
                type="url"
                value={profile.portfolio_url ?? ""}
                onChange={(e) =>
                  setProfile({ ...profile, portfolio_url: e.target.value || null })
                }
                placeholder="https://..."
                className="ip-input"
              />
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Work Authorization Country
              </label>
              <input
                type="text"
                value={profile.work_authorization.country ?? ""}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    work_authorization: {
                      ...profile.work_authorization,
                      country: e.target.value || null,
                    },
                  })
                }
                placeholder="India / US / EU"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Authorization Status
              </label>
              <input
                type="text"
                value={profile.work_authorization.status ?? ""}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    work_authorization: {
                      ...profile.work_authorization,
                      status: e.target.value || null,
                    },
                  })
                }
                placeholder="Citizen / Student Visa / Authorized"
                className="ip-input"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={profile.work_authorization.requires_sponsorship}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      work_authorization: {
                        ...profile.work_authorization,
                        requires_sponsorship: e.target.checked,
                      },
                    })
                  }
                />
                Requires visa sponsorship
              </label>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-ink-secondary">Summary</label>
            <textarea
              rows={3}
              value={profile.summary ?? ""}
              onChange={(e) => setProfile({ ...profile, summary: e.target.value || null })}
              placeholder="Brief factual summary of your background, goals, and key projects..."
              className="ip-input"
            />
          </div>

          <div className="flex justify-end">
            <button type="submit" disabled={saving} className="ip-btn-primary px-4 py-2 text-sm">
              {saving ? "Saving..." : "Save Career Profile"}
            </button>
          </div>
        </form>
      )}

      {tab === "preferences" && (
        <form onSubmit={handleSavePreferences} className="ip-card space-y-5 p-6">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Preferred Roles (comma-separated)
              </label>
              <input
                type="text"
                value={rolesInput}
                onChange={(e) => setRolesInput(e.target.value)}
                placeholder="Software Engineer Intern, Product Analyst, UI Designer"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Preferred Industries (comma-separated)
              </label>
              <input
                type="text"
                value={industriesInput}
                onChange={(e) => setIndustriesInput(e.target.value)}
                placeholder="SaaS, FinTech, Healthcare, E-Commerce"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Preferred Locations (comma-separated)
              </label>
              <input
                type="text"
                value={locationsInput}
                onChange={(e) => setLocationsInput(e.target.value)}
                placeholder="Remote, Bengaluru, Hyderabad, Pune"
                className="ip-input"
              />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Min Salary / Stipend
                </label>
                <input
                  type="number"
                  min={0}
                  value={preferences.min_compensation_amount ?? ""}
                  onChange={(e) =>
                    setPreferences({
                      ...preferences,
                      min_compensation_amount: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                  className="ip-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Currency
                </label>
                <input
                  type="text"
                  maxLength={10}
                  value={preferences.compensation_currency}
                  onChange={(e) =>
                    setPreferences({ ...preferences, compensation_currency: e.target.value })
                  }
                  className="ip-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">Period</label>
                <select
                  value={preferences.compensation_period}
                  onChange={(e) =>
                    setPreferences({
                      ...preferences,
                      compensation_period: e.target.value as CareerPreference["compensation_period"],
                    })
                  }
                  className="ip-input"
                >
                  <option value="monthly">Monthly</option>
                  <option value="annual">Annual</option>
                  <option value="hourly">Hourly</option>
                </select>
              </div>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-medium text-ink-secondary">Work Modes</p>
              <div className="flex flex-wrap gap-3 text-xs text-ink">
                {(["remote", "hybrid", "onsite"] as const).map((wm) => (
                  <label key={wm} className="flex items-center gap-1.5 capitalize">
                    <input
                      type="checkbox"
                      checked={preferences.work_modes.includes(wm)}
                      onChange={() =>
                        setPreferences({
                          ...preferences,
                          work_modes: toggleArrayValue(preferences.work_modes, wm),
                        })
                      }
                    />
                    {wm}
                  </label>
                ))}
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium text-ink-secondary">Employment Types</p>
              <div className="flex flex-wrap gap-3 text-xs text-ink">
                {(["internship", "full_time", "part_time", "entry_level", "contract"] as const).map(
                  (et) => (
                    <label key={et} className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={preferences.employment_types.includes(et)}
                        onChange={() =>
                          setPreferences({
                            ...preferences,
                            employment_types: toggleArrayValue(preferences.employment_types, et),
                          })
                        }
                      />
                      {et.replace("_", " ")}
                    </label>
                  ),
                )}
              </div>
            </div>
          </div>

          <div className="grid gap-4 border-t border-line-subtle pt-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Excluded Companies
              </label>
              <input
                type="text"
                value={excludedCompaniesInput}
                onChange={(e) => setExcludedCompaniesInput(e.target.value)}
                placeholder="Company A, Company B"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Excluded Roles
              </label>
              <input
                type="text"
                value={excludedRolesInput}
                onChange={(e) => setExcludedRolesInput(e.target.value)}
                placeholder="Cold Caller, Commission Sales"
                className="ip-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-ink-secondary">
                Excluded Keywords
              </label>
              <input
                type="text"
                value={excludedKeywordsInput}
                onChange={(e) => setExcludedKeywordsInput(e.target.value)}
                placeholder="unpaid, registration fee"
                className="ip-input"
              />
            </div>
          </div>

          <div className="ip-panel space-y-3 p-4">
            <p className="text-xs font-semibold text-ink">
              Automation &amp; Approval Controls
            </p>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Automation Mode
                </label>
                <select
                  value={preferences.automation_mode}
                  onChange={(e) =>
                    setPreferences({
                      ...preferences,
                      automation_mode: e.target.value as CareerPreference["automation_mode"],
                    })
                  }
                  className="ip-input"
                >
                  <option value="review">Review Mode (Discover &amp; evaluate only)</option>
                  <option value="approval">Approval Mode (Prepare &amp; ask before submit)</option>
                  <option value="autonomous">
                    Rule-Based Autonomous (Requires explicit consent below)
                  </option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-secondary">
                  Minimum Match Score for Auto-Apply ({preferences.min_match_score_for_auto}%)
                </label>
                <input
                  type="range"
                  min={50}
                  max={100}
                  value={preferences.min_match_score_for_auto}
                  onChange={(e) =>
                    setPreferences({
                      ...preferences,
                      min_match_score_for_auto: Number(e.target.value),
                    })
                  }
                  className="w-full"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-5 text-xs text-ink-secondary">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.require_approval_before_send}
                  onChange={(e) =>
                    setPreferences({
                      ...preferences,
                      require_approval_before_send: e.target.checked,
                    })
                  }
                />
                Require explicit confirmation before sending emails
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={preferences.autonomous_enabled}
                  onChange={(e) =>
                    setPreferences({ ...preferences, autonomous_enabled: e.target.checked })
                  }
                />
                I authorize rule-based autonomous submissions
              </label>
              <label className="flex items-center gap-2 font-medium text-ink-mustard">
                <input
                  type="checkbox"
                  checked={preferences.automation_paused}
                  onChange={(e) =>
                    setPreferences({ ...preferences, automation_paused: e.target.checked })
                  }
                />
                Pause all background automation
              </label>
            </div>
          </div>

          <div className="flex justify-end">
            <button type="submit" disabled={saving} className="ip-btn-primary px-4 py-2 text-sm">
              {saving ? "Saving..." : "Save Preferences"}
            </button>
          </div>
        </form>
      )}

      {tab === "resumes" && (
        <div className="grid gap-5 lg:grid-cols-5">
          <div className="space-y-5 lg:col-span-3">
            <form onSubmit={handleUploadResume} className="ip-card space-y-4 p-5">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <Upload className="h-4 w-4 text-ink-primaryAccent" />
                Upload Resume (PDF, DOCX, or TXT, max 5 MB)
              </h3>
              <div className="grid gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  value={uploadLabel}
                  onChange={(e) => setUploadLabel(e.target.value)}
                  placeholder="Version label (e.g. Backend Intern CV)"
                  className="ip-input"
                />
                <input
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                  className="text-xs text-ink-secondary file:mr-3 file:rounded-md file:border file:border-primary/30 file:bg-surface-selected file:px-3 file:py-2 file:text-xs file:font-medium file:text-ink-primaryAccent"
                />
              </div>
              <button
                type="submit"
                disabled={!uploadFile || uploading}
                className="ip-btn-primary px-4 py-2 text-xs"
              >
                {uploading ? "Uploading & Parsing..." : "Upload & Parse Resume"}
              </button>
            </form>

            <div className="space-y-3">
              {resumes.length === 0 ? (
                <div className="ip-card border-dashed p-6 text-center text-xs text-ink-muted">
                  No resumes uploaded yet. Upload your first resume above to extract skills and prepare applications.
                </div>
              ) : (
                resumes.map((res) => (
                  <div
                    key={res.id}
                    className="ip-card p-4 transition hover:border-line-strong"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <FileText className="h-4 w-4 text-ink-primaryAccent" />
                          <span className="text-sm font-semibold text-ink">{res.label}</span>
                          <span className="ip-badge text-[10px]">v{res.version}</span>
                          {res.is_primary && (
                            <span className="ip-badge ip-badge-primary text-[10px]">
                              <Star className="h-3 w-3" /> Primary
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-ink-muted">
                          {res.original_filename} &bull; {(res.file_size_bytes / 1024).toFixed(1)} KB &bull;{" "}
                          {res.parsed_data.word_count ?? 0} words
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={async () => setSelectedResume(await api.getResume(res.id))}
                          className="ip-btn-ghost px-2.5 py-1 text-xs"
                        >
                          Inspect
                        </button>
                        {!res.is_primary && (
                          <button
                            type="button"
                            onClick={async () => {
                              await api.updateResume(res.id, { is_primary: true });
                              setResumes(await api.listResumes());
                            }}
                            className="ip-btn-secondary px-2.5 py-1 text-xs"
                          >
                            Set Primary
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={async () => {
                            await api.deleteResume(res.id);
                            if (selectedResume?.id === res.id) setSelectedResume(null);
                            setResumes(await api.listResumes());
                          }}
                          className="rounded-md p-1.5 text-ink-muted transition hover:bg-danger-soft hover:text-ink-danger"
                          title="Delete resume"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>

                    {res.parsed_data.skills_detected && res.parsed_data.skills_detected.length > 0 && (
                      <div className="mt-3 flex flex-wrap items-center gap-1.5">
                        {res.parsed_data.skills_detected.map((skill) => (
                          <span key={skill} className="ip-badge text-[11px]">
                            {skill}
                          </span>
                        ))}
                        <button
                          type="button"
                          onClick={() =>
                            handleMergeDetectedSkills(res.parsed_data.skills_detected ?? [])
                          }
                          className="ml-1 text-[11px] font-medium text-ink-primaryAccent hover:underline"
                        >
                          + Sync to Profile
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="ip-card p-5 lg:col-span-2">
            <h3 className="text-sm font-semibold text-ink">Extracted Text Preview</h3>
            {selectedResume ? (
              <div className="mt-3 space-y-3">
                <p className="text-xs font-medium text-ink-secondary">
                  {selectedResume.label} (v{selectedResume.version})
                </p>
                {selectedResume.parsed_data.warnings?.map((warn) => (
                  <p
                    key={warn}
                    className="rounded-md border border-accent/40 bg-accent-soft p-2 text-xs text-ink-mustard"
                  >
                    {warn}
                  </p>
                ))}
                <pre className="ip-panel max-h-96 overflow-auto whitespace-pre-wrap p-3 text-xs text-ink-secondary">
                  {selectedResume.extracted_text || "(No selectable text found)"}
                </pre>
              </div>
            ) : (
              <p className="mt-3 text-xs text-ink-muted">
                Select &ldquo;Inspect&rdquo; on any uploaded resume to verify the exact text extracted for job matching.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
