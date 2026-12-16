"use client";

import { useEffect, useState } from "react";
import { Briefcase, Compass, ExternalLink, Plus, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { api, type JobEvaluation, type JobListing, type JobListingDetail } from "@/lib/api";

export function DiscoverySection() {
  const [jobs, setJobs] = useState<JobListing[]>([]);
  const [selectedJob, setSelectedJob] = useState<JobListingDetail | null>(null);
  const [evaluation, setEvaluation] = useState<JobEvaluation | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [employmentType, setEmploymentType] = useState("");

  // Connector form
  const [connector, setConnector] = useState<"remotive" | "greenhouse" | "lever">("remotive");
  const [target, setTarget] = useState("");
  const [connectorCompany, setConnectorCompany] = useState("");
  const [runningConnector, setRunningConnector] = useState(false);

  // Manual import form
  const [showImport, setShowImport] = useState(false);
  const [manualTitle, setManualTitle] = useState("");
  const [manualCompany, setManualCompany] = useState("");
  const [manualLocation, setManualLocation] = useState("");
  const [manualUrl, setManualUrl] = useState("");
  const [manualDesc, setManualDesc] = useState("");

  async function loadJobs() {
    setLoading(true);
    try {
      const items = await api.listJobs({
        q: query || undefined,
        work_mode: workMode || undefined,
        employment_type: employmentType || undefined,
      });
      setJobs(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load jobs");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadJobs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleRunConnector(e: React.FormEvent) {
    e.preventDefault();
    setRunningConnector(true);
    setError(null);
    setStatusMsg(null);
    try {
      const result = await api.discoverJobs({
        connector,
        target: target || undefined,
        company_name: connectorCompany || undefined,
        limit: 15,
      });
      setStatusMsg(
        `${result.connector}: fetched ${result.fetched_count}, added ${result.created_count}, deduplicated ${result.deduplicated_count}.`,
      );
      await loadJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery run failed");
    } finally {
      setRunningConnector(false);
    }
  }

  async function handleManualImport(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    try {
      const imported = await api.importJob({
        title: manualTitle,
        company_name: manualCompany,
        location: manualLocation || undefined,
        original_url: manualUrl || undefined,
        description: manualDesc,
      });
      setManualTitle("");
      setManualCompany("");
      setManualLocation("");
      setManualUrl("");
      setManualDesc("");
      setShowImport(false);
      setStatusMsg(`Imported "${imported.title}" at ${imported.company_name}.`);
      await loadJobs();
      setSelectedJob(await api.getJob(imported.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import job");
    }
  }

  return (
    <div className="space-y-5">
      <div className="ip-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Compass className="h-4 w-4 text-ink-primaryAccent" />
              Permitted Opportunity Discovery
            </h3>
            <p className="text-xs text-ink-muted">
              Fetch structured listings from official APIs (Remotive, Greenhouse, Lever) or import manually with cross-source deduplication.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowImport(!showImport)}
            className="ip-btn-ghost px-3 py-2 text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            {showImport ? "Hide Manual Import" : "Manual Job Import"}
          </button>
        </div>

        <form onSubmit={handleRunConnector} className="mt-4 grid gap-3 md:grid-cols-4">
          <select
            value={connector}
            onChange={(e) => setConnector(e.target.value as typeof connector)}
            className="ip-input"
          >
            <option value="remotive">Remotive Public API</option>
            <option value="greenhouse">Greenhouse Board API</option>
            <option value="lever">Lever Postings API</option>
          </select>
          <input
            type="text"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            placeholder={
              connector === "remotive"
                ? "Search keyword (e.g. python, intern, design)"
                : connector === "greenhouse"
                  ? "Board token (e.g. stripe, figma)"
                  : "Company slug (e.g. netflix)"
            }
            className="ip-input"
          />
          <input
            type="text"
            value={connectorCompany}
            onChange={(e) => setConnectorCompany(e.target.value)}
            placeholder="Company display name (optional)"
            className="ip-input"
          />
          <button type="submit" disabled={runningConnector} className="ip-btn-primary px-4 py-2 text-sm">
            {runningConnector ? "Discovering..." : "Run Discovery"}
          </button>
        </form>

        {showImport && (
          <form
            onSubmit={handleManualImport}
            className="mt-4 space-y-3 border-t border-line-subtle pt-4"
          >
            <div className="grid gap-3 md:grid-cols-2">
              <input
                type="text"
                required
                value={manualTitle}
                onChange={(e) => setManualTitle(e.target.value)}
                placeholder="Job Title *"
                className="ip-input"
              />
              <input
                type="text"
                required
                value={manualCompany}
                onChange={(e) => setManualCompany(e.target.value)}
                placeholder="Company Name *"
                className="ip-input"
              />
              <input
                type="text"
                value={manualLocation}
                onChange={(e) => setManualLocation(e.target.value)}
                placeholder="Location (e.g. Remote, Bengaluru)"
                className="ip-input"
              />
              <input
                type="url"
                value={manualUrl}
                onChange={(e) => setManualUrl(e.target.value)}
                placeholder="Original Listing URL (https://...)"
                className="ip-input"
              />
            </div>
            <textarea
              rows={3}
              value={manualDesc}
              onChange={(e) => setManualDesc(e.target.value)}
              placeholder="Paste job description..."
              className="ip-input"
            />
            <button type="submit" className="ip-btn-secondary px-4 py-2 text-xs">
              Save Imported Job
            </button>
          </form>
        )}
      </div>

      {statusMsg && <div className="ip-alert-success px-3.5 py-2.5 text-xs">{statusMsg}</div>}
      {error && <div className="ip-alert-error px-3.5 py-2.5 text-xs">{error}</div>}

      <div className="ip-card flex flex-wrap items-center gap-2 p-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by title, company, or location..."
            className="ip-input py-1.5 pl-9"
          />
        </div>
        <select
          value={workMode}
          onChange={(e) => setWorkMode(e.target.value)}
          className="ip-input w-auto py-1.5"
        >
          <option value="">All Work Modes</option>
          <option value="remote">Remote</option>
          <option value="hybrid">Hybrid</option>
          <option value="onsite">Onsite</option>
        </select>
        <select
          value={employmentType}
          onChange={(e) => setEmploymentType(e.target.value)}
          className="ip-input w-auto py-1.5"
        >
          <option value="">All Types</option>
          <option value="internship">Internship</option>
          <option value="full_time">Full-time</option>
          <option value="entry_level">Entry-level</option>
          <option value="part_time">Part-time</option>
        </select>
        <button type="button" onClick={loadJobs} className="ip-btn-ghost px-3.5 py-1.5 text-xs">
          Apply Filters
        </button>
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="space-y-3 lg:col-span-3">
          {loading ? (
            <div className="ip-card p-6 text-xs text-ink-muted">Loading jobs...</div>
          ) : jobs.length === 0 ? (
            <div className="ip-card border-dashed p-8 text-center text-xs text-ink-muted">
              No opportunities discovered yet. Run a connector above or import a job manually.
            </div>
          ) : (
            jobs.map((job) => (
              <div
                key={job.id}
                onClick={async () => {
                  const detail = await api.getJob(job.id);
                  setSelectedJob(detail);
                  try {
                    setEvaluation(await api.getJobEvaluation(job.id));
                  } catch {
                    setEvaluation(null);
                  }
                }}
                className={`ip-card cursor-pointer p-4 transition ${
                  selectedJob?.id === job.id
                    ? "border-primary bg-surface-selected"
                    : "hover:border-line-strong"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-ink">{job.title}</h4>
                    <p className="text-xs text-ink-secondary">
                      {job.company_name} &bull; {job.location ?? "Unspecified location"}
                    </p>
                  </div>
                  <span
                    className={`ip-badge text-[10px] ${
                      job.freshness_status === "active"
                        ? "ip-badge-primary"
                        : "ip-badge-accent"
                    }`}
                  >
                    {job.freshness_status}
                  </span>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5 text-[11px]">
                  <span className="ip-badge">{job.source_platform}</span>
                  <span className="ip-badge">{job.work_mode}</span>
                  <span className="ip-badge">{job.employment_type.replace("_", " ")}</span>
                  {job.salary_text && (
                    <span className="ip-badge ip-badge-secondary">{job.salary_text}</span>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="ip-card p-5 lg:col-span-2">
          {selectedJob ? (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="text-base font-semibold text-ink">{selectedJob.title}</h4>
                  <p className="text-xs text-ink-secondary">{selectedJob.company_name}</p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const updated = await api.checkJobFreshness(selectedJob.id);
                    setSelectedJob({ ...selectedJob, ...updated });
                    await loadJobs();
                  }}
                  className="ip-btn-ghost px-2 py-1 text-[11px]"
                >
                  <RefreshCw className="h-3 w-3" /> Check Freshness
                </button>
              </div>

              <div className="flex flex-col gap-2">
                <button
                  type="button"
                  disabled={evaluating}
                  onClick={async () => {
                    setEvaluating(true);
                    try {
                      const res = await api.evaluateJob(selectedJob.id);
                      setEvaluation(res);
                      setSelectedJob({ ...selectedJob, ...res.job });
                      await loadJobs();
                    } finally {
                      setEvaluating(false);
                    }
                  }}
                  className="ip-btn-primary w-full px-3 py-2 text-xs"
                >
                  <ShieldCheck className="h-4 w-4" />
                  {evaluating ? "Evaluating Match & Credibility..." : "Evaluate Match & Credibility"}
                </button>

                <button
                  type="button"
                  onClick={async () => {
                    setError(null);
                    setStatusMsg(null);
                    try {
                      const app = await api.prepareApplication({ job_listing_id: selectedJob.id });
                      setStatusMsg(
                        `Application prepared for "${app.job_title}" (status: ${app.status.replaceAll("_", " ")}).`,
                      );
                    } catch (err) {
                      setError(
                        err instanceof Error ? err.message : "Could not prepare application",
                      );
                    }
                  }}
                  className="ip-btn-ghost w-full px-3 py-2 text-xs"
                >
                  <Briefcase className="h-4 w-4" />
                  Prepare Application Packet
                </button>
              </div>

              {evaluation && (
                <div className="ip-panel space-y-2.5 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-ink">
                      Match Score: {evaluation.match.match_score}/100
                    </span>
                    <span
                      className={`ip-badge text-[10px] ${
                        evaluation.job.verification_status === "verified_high_confidence"
                          ? "ip-badge-primary"
                          : evaluation.job.verification_status === "high_risk"
                            ? "ip-badge-danger"
                            : "ip-badge-accent"
                      }`}
                    >
                      {evaluation.job.verification_status}
                    </span>
                  </div>
                  <p className="text-[11px] text-ink-secondary">
                    {evaluation.match.methodology_explanation}
                  </p>
                  {evaluation.match.matched_skills.length > 0 && (
                    <p className="text-[11px] text-ink-primaryAccent">
                      Matched: {evaluation.match.matched_skills.join(", ")}
                    </p>
                  )}
                  {evaluation.match.missing_skills.length > 0 && (
                    <p className="text-[11px] text-ink-mustard">
                      Missing: {evaluation.match.missing_skills.join(", ")}
                    </p>
                  )}
                  {evaluation.match.improvement_suggestions.length > 0 && (
                    <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-ink-secondary">
                      {evaluation.match.improvement_suggestions.map((sug) => (
                        <li key={sug}>{sug}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {selectedJob.original_url && (
                <a
                  href={selectedJob.original_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-ink-primaryAccent hover:underline"
                >
                  View Original Listing <ExternalLink className="h-3 w-3" />
                </a>
              )}

              <div>
                <p className="text-xs font-semibold text-ink-secondary">
                  Observed Sources ({selectedJob.sources.length})
                </p>
                <ul className="mt-1 space-y-1 text-[11px] text-ink-muted">
                  {selectedJob.sources.map((src) => (
                    <li key={src.id} className="ip-panel px-2 py-1">
                      {src.source_platform} &bull; {src.external_job_id}
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <p className="text-xs font-semibold text-ink-secondary">Description</p>
                <pre className="ip-panel mt-1 max-h-72 overflow-auto whitespace-pre-wrap p-3 text-xs text-ink-secondary">
                  {selectedJob.description || "(No description provided)"}
                </pre>
              </div>
            </div>
          ) : (
            <p className="text-xs text-ink-muted">
              Select any job listing to inspect its deduplicated sources, freshness status, and full description.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
