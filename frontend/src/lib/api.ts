export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database: string;
}

export interface EducationItem {
  institution: string;
  degree: string;
  field?: string | null;
  start_year?: number | null;
  end_year?: number | null;
  grade?: string | null;
}

export interface ExperienceItem {
  company: string;
  title: string;
  start_date?: string | null;
  end_date?: string | null;
  current: boolean;
  description?: string | null;
}

export interface ProjectItem {
  name: string;
  url?: string | null;
  description?: string | null;
  technologies: string[];
}

export interface CertificationItem {
  name: string;
  issuer?: string | null;
  year?: number | null;
  url?: string | null;
}

export interface WorkAuthorization {
  country?: string | null;
  status?: string | null;
  requires_sponsorship: boolean;
  notes?: string | null;
}

export interface CareerProfile {
  id: string;
  user_id: string;
  headline: string | null;
  summary: string | null;
  phone: string | null;
  location: string | null;
  experience_level: "student" | "fresher" | "junior" | "mid" | "senior" | "other";
  graduation_year: number | null;
  highest_degree: string | null;
  institution: string | null;
  gpa: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
  skills: string[];
  education: EducationItem[];
  experience: ExperienceItem[];
  projects: ProjectItem[];
  certifications: CertificationItem[];
  work_authorization: WorkAuthorization;
  updated_at: string;
}

export type CareerProfileUpdate = Omit<CareerProfile, "id" | "user_id" | "updated_at">;

export interface CareerPreference {
  id: string;
  user_id: string;
  preferred_roles: string[];
  preferred_industries: string[];
  preferred_categories: string[];
  preferred_locations: string[];
  work_modes: ("remote" | "hybrid" | "onsite")[];
  employment_types: ("internship" | "full_time" | "part_time" | "entry_level" | "contract")[];
  min_compensation_amount: number | null;
  compensation_currency: string;
  compensation_period: "hourly" | "monthly" | "annual";
  excluded_companies: string[];
  excluded_industries: string[];
  excluded_roles: string[];
  excluded_keywords: string[];
  automation_mode: "review" | "approval" | "autonomous";
  require_approval_before_send: boolean;
  autonomous_enabled: boolean;
  automation_paused: boolean;
  min_match_score_for_auto: number;
  updated_at: string;
}

export type CareerPreferenceUpdate = Omit<CareerPreference, "id" | "user_id" | "updated_at">;

export interface ResumeSummary {
  id: string;
  user_id: string;
  label: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  version: number;
  is_primary: boolean;
  parse_status: string;
  parsed_data: {
    skills_detected?: string[];
    emails_detected?: string[];
    links_detected?: string[];
    sections_detected?: string[];
    word_count?: number;
    warnings?: string[];
  };
  created_at: string;
  updated_at: string;
}

export interface ResumeDetail extends ResumeSummary {
  extracted_text: string;
}

export interface Company {
  id: string;
  user_id: string;
  name: string;
  normalized_name: string;
  website_url: string | null;
  careers_url: string | null;
  domain: string | null;
  industry: string | null;
  description: string | null;
  verification_notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface RecruiterContact {
  id: string;
  user_id: string;
  company_id: string;
  job_listing_id: string | null;
  full_name: string | null;
  role_title: string | null;
  email: string | null;
  phone: string | null;
  contact_type: string;
  source_url: string | null;
  discovery_date: string;
  verification_status: "verified_official" | "public_unverified" | "inferred_unverified";
  confidence_notes: string | null;
  created_at: string;
}

export interface JobSource {
  id: string;
  source_platform: string;
  external_job_id: string;
  listing_url: string | null;
  first_seen_at: string;
  last_seen_at: string;
}

export interface JobListing {
  id: string;
  user_id: string;
  company_id: string;
  title: string;
  company_name: string;
  description: string;
  source_platform: string;
  original_url: string | null;
  application_url: string | null;
  application_method: string;
  location: string | null;
  work_mode: string;
  employment_type: string;
  required_qualifications: string[];
  preferred_qualifications: string[];
  salary_text: string | null;
  posted_at: string | null;
  discovered_at: string;
  deadline_at: string | null;
  last_checked_at: string | null;
  freshness_status: string;
  verification_status: string;
  verification_findings: Record<string, unknown>;
  processing_status: string;
}

export interface JobListingDetail extends JobListing {
  sources: JobSource[];
}

export interface VerificationEvidence {
  id: string;
  check_name: string;
  outcome: "pass" | "warn" | "fail";
  severity: "info" | "medium" | "high";
  summary: string;
  details: Record<string, unknown>;
  checked_at: string;
}

export interface JobMatch {
  id: string;
  job_listing_id: string;
  resume_id: string | null;
  match_score: number;
  eligibility_passed: boolean;
  eligibility_issues: string[];
  matched_skills: string[];
  missing_skills: string[];
  mandatory_requirements: string[];
  desirable_requirements: string[];
  recommendation: string;
  review_reasons: string[];
  methodology_explanation: string;
  improvement_suggestions: string[];
  user_decision: string | null;
  user_decision_notes: string | null;
  decided_at: string | null;
  updated_at: string;
}

export interface JobEvaluation {
  job: JobListing;
  match: JobMatch;
  verification_evidence: VerificationEvidence[];
}

export interface ReviewQueueItem {
  job: JobListing;
  match: JobMatch | null;
  verification_evidence: VerificationEvidence[];
}

export interface ApplicationAttempt {
  id: string;
  idempotency_key: string;
  attempt_number: number;
  method: string;
  outcome: string;
  confirmation_id: string | null;
  error_message: string | null;
  evidence: Record<string, unknown>;
  attempted_at: string;
}

export interface ApplicationStatusHistory {
  id: string;
  from_status: string | null;
  to_status: string;
  confidence: string;
  reason: string | null;
  changed_by: string;
  changed_at: string;
}

export interface Application {
  id: string;
  user_id: string;
  job_listing_id: string;
  resume_id: string | null;
  recruiter_contact_id: string | null;
  company_name: string;
  job_title: string;
  source_platform: string;
  original_url: string | null;
  application_url: string | null;
  application_method: string;
  match_score_snapshot: number | null;
  notes: string | null;
  status: string;
  status_confidence: string;
  applied_at: string | null;
  last_activity_at: string;
  next_action: string | null;
  follow_up_eligible: boolean;
  follow_up_due_at: string | null;
  submission_confirmation_id: string | null;
  submission_evidence: Record<string, unknown>;
  prepared_payload: {
    mapped_fields?: Record<string, unknown>;
    missing_fields?: string[];
    resume_label?: string | null;
    resume_version?: number | null;
    recipient_email?: string | null;
  };
  elapsed_days: number | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationDetail extends Application {
  attempts: ApplicationAttempt[];
  history: ApplicationStatusHistory[];
}

export interface DashboardStats {
  total_jobs_discovered: number;
  pending_reviews: number;
  eligible_jobs: number;
  total_applications: number;
  awaiting_approval: number;
  submitted: number;
  failed_submissions: number;
  interviews: number;
  offers: number;
  rejections: number;
  upcoming_follow_ups: number;
}

export interface GmailStatus {
  configured: boolean;
  connected: boolean;
  status: string;
  account_email: string | null;
  scopes: string[];
  setup_instructions: string | null;
}

export interface EmailTemplateInfo {
  key: string;
  name: string;
  description: string;
  draft_type: string;
}

export interface EmailDraft {
  id: string;
  user_id: string;
  application_id: string | null;
  job_listing_id: string | null;
  recruiter_contact_id: string | null;
  resume_id: string | null;
  draft_type: string;
  template_key: string;
  recipient_email: string | null;
  recipient_verification_status: string;
  subject: string;
  body: string;
  attachment_filename: string | null;
  status: "local_draft" | "gmail_draft" | "sent" | "send_failed";
  user_approved_send: boolean;
  gmail_draft_id: string | null;
  gmail_message_id: string | null;
  gmail_thread_id: string | null;
  sent_at: string | null;
  error_message: string | null;
  mailto_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkerHeartbeat {
  worker_id: string;
  status: string;
  last_seen_at: string;
  current_task_id: string | null;
  processed_count: number;
}

export interface AutomationStatus {
  automation_mode: string;
  automation_paused: boolean;
  autonomous_enabled: boolean;
  queued_tasks: number;
  running_tasks: number;
  dead_letter_tasks: number;
  completed_tasks: number;
  unread_notifications: number;
  workers: WorkerHeartbeat[];
}

export interface BackgroundTask {
  id: string;
  task_type: string;
  status: string;
  attempts: number;
  max_attempts: number;
  run_after: string;
  locked_by: string | null;
  last_error: string | null;
  result: Record<string, unknown> | null;
  created_at: string;
}

export interface AutomationSchedule {
  id: string;
  name: string;
  task_type: string;
  interval_minutes: number;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string;
}

export interface NotificationItem {
  id: string;
  kind: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface FollowUp {
  id: string;
  application_id: string;
  email_draft_id: string | null;
  sequence_number: number;
  interval_days: number;
  scheduled_for: string;
  status: string;
  cancel_reason: string | null;
  sent_at: string | null;
}

export interface TaskItem {
  id: string;
  application_id: string | null;
  job_listing_id: string | null;
  depends_on_task_id: string | null;
  title: string;
  description: string | null;
  priority: "critical" | "high" | "medium" | "low";
  status: "todo" | "in_progress" | "completed";
  due_at: string | null;
  remind_at: string | null;
  recurrence: "none" | "daily" | "weekly";
  is_blocked: boolean;
  completed_at: string | null;
}

export interface FocusSession {
  id: string;
  task_id: string | null;
  title: string;
  planned_minutes: number;
  strict_mode: boolean;
  status: "active" | "completed" | "exited_early";
  started_at: string;
  ends_at: string;
  ended_at: string | null;
  exit_reason: string | null;
}

export interface ProductivitySummary {
  tasks_total: number;
  tasks_completed_today: number;
  tasks_completed_week: number;
  tasks_overdue: number;
  focus_minutes_today: number;
  focus_minutes_week: number;
  pending_follow_ups: number;
}

export interface OnboardingGuidance {
  experience_level: string;
  completion_percent: number;
  tailored_tip: string;
  checklist: {
    key: string;
    title: string;
    description: string;
    completed: boolean;
    target_section: string;
  }[];
  topics: {
    id: string;
    title: string;
    summary: string;
    key_points: string[];
  }[];
  privacy_notice: {
    collected_data: string[];
    purpose: string;
    controls: string[];
  };
}

const TOKEN_STORAGE_KEY = "internpilot_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const activeToken = token ?? getStoredToken();
  if (activeToken) {
    headers.set("Authorization", `Bearer ${activeToken}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errorData = (await response.json()) as { detail?: string };
      if (errorData.detail) message = errorData.detail;
    } catch {
      // Fallback to status message when body is not JSON.
    }
    throw new Error(message);
  }

  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const api = {
  health: () => apiRequest<HealthResponse>("/health", { method: "GET" }, null),
  register: (payload: { email: string; full_name: string; password: string }) =>
    apiRequest<TokenResponse>(
      "/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      null,
    ),
  login: (payload: { email: string; password: string }) =>
    apiRequest<TokenResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      null,
    ),
  me: (token?: string | null) => apiRequest<User>("/auth/me", { method: "GET" }, token),
  getProfile: () => apiRequest<CareerProfile>("/profile", { method: "GET" }),
  saveProfile: (payload: CareerProfileUpdate) =>
    apiRequest<CareerProfile>("/profile", { method: "PUT", body: JSON.stringify(payload) }),
  getPreferences: () => apiRequest<CareerPreference>("/preferences", { method: "GET" }),
  savePreferences: (payload: CareerPreferenceUpdate) =>
    apiRequest<CareerPreference>("/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  listResumes: () => apiRequest<ResumeSummary[]>("/resumes", { method: "GET" }),
  getResume: (id: string) => apiRequest<ResumeDetail>(`/resumes/${id}`, { method: "GET" }),
  uploadResume: (file: File, label?: string, isPrimary?: boolean) => {
    const form = new FormData();
    form.append("file", file);
    if (label) form.append("label", label);
    if (isPrimary !== undefined) form.append("is_primary", String(isPrimary));
    return apiRequest<ResumeDetail>("/resumes", { method: "POST", body: form });
  },
  updateResume: (id: string, payload: { label?: string; is_primary?: boolean }) =>
    apiRequest<ResumeSummary>(`/resumes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteResume: (id: string) => apiRequest<void>(`/resumes/${id}`, { method: "DELETE" }),
  listCompanies: (q?: string) =>
    apiRequest<Company[]>(`/companies${q ? `?q=${encodeURIComponent(q)}` : ""}`, {
      method: "GET",
    }),
  createCompany: (payload: {
    name: string;
    website_url?: string;
    careers_url?: string;
    industry?: string;
  }) =>
    apiRequest<Company>("/companies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listContacts: (params?: { company_id?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.company_id) qs.set("company_id", params.company_id);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<RecruiterContact[]>(`/contacts${suffix}`, { method: "GET" });
  },
  createContact: (payload: {
    company_id: string;
    full_name?: string;
    role_title?: string;
    email?: string;
    contact_type?: string;
    source_url?: string;
    verification_status: "verified_official" | "public_unverified" | "inferred_unverified";
  }) =>
    apiRequest<RecruiterContact>("/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  discoverCompanyContacts: (companyId: string, targetUrl?: string) =>
    apiRequest<{
      company_id: string;
      urls_checked: string[];
      contacts_found: RecruiterContact[];
      message: string;
    }>(`/companies/${companyId}/discover-contacts`, {
      method: "POST",
      body: JSON.stringify({ target_url: targetUrl || null }),
    }),
  listJobs: (params?: { q?: string; work_mode?: string; employment_type?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.work_mode) qs.set("work_mode", params.work_mode);
    if (params?.employment_type) qs.set("employment_type", params.employment_type);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<JobListing[]>(`/jobs${suffix}`, { method: "GET" });
  },
  getJob: (id: string) => apiRequest<JobListingDetail>(`/jobs/${id}`, { method: "GET" }),
  importJob: (payload: {
    title: string;
    company_name: string;
    description: string;
    original_url?: string;
    location?: string;
    work_mode?: string;
    employment_type?: string;
    salary_text?: string;
  }) =>
    apiRequest<JobListing>("/jobs/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  discoverJobs: (payload: {
    connector: "greenhouse" | "lever" | "remotive";
    target?: string;
    company_name?: string;
    limit?: number;
  }) =>
    apiRequest<{
      connector: string;
      fetched_count: number;
      created_count: number;
      deduplicated_count: number;
      jobs: JobListing[];
    }>("/jobs/discover", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  checkJobFreshness: (id: string) =>
    apiRequest<JobListing>(`/jobs/${id}/check-freshness`, { method: "POST" }),
  evaluateJob: (id: string) =>
    apiRequest<JobEvaluation>(`/jobs/${id}/evaluate`, { method: "POST" }),
  getJobEvaluation: (id: string) =>
    apiRequest<JobEvaluation>(`/jobs/${id}/evaluation`, { method: "GET" }),
  evaluatePendingJobs: () =>
    apiRequest<{
      evaluated_count: number;
      eligible_count: number;
      pending_review_count: number;
      ineligible_count: number;
    }>("/jobs/evaluate-pending", { method: "POST" }),
  getReviewQueue: (includeEligible = false) =>
    apiRequest<ReviewQueueItem[]>(
      `/review-queue?include_eligible=${includeEligible ? "true" : "false"}`,
      { method: "GET" },
    ),
  decideReview: (jobId: string, decision: "approve" | "reject", notes?: string) =>
    apiRequest<JobMatch>(`/review-queue/${jobId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, notes: notes || null }),
    }),
  getApplicationStats: () => apiRequest<DashboardStats>("/applications/stats", { method: "GET" }),
  listApplications: (params?: { q?: string; status?: string; method?: string; sort_by?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.status) qs.set("status", params.status);
    if (params?.method) qs.set("method", params.method);
    if (params?.sort_by) qs.set("sort_by", params.sort_by);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<Application[]>(`/applications${suffix}`, { method: "GET" });
  },
  getApplication: (id: string) =>
    apiRequest<ApplicationDetail>(`/applications/${id}`, { method: "GET" }),
  prepareApplication: (payload: { job_listing_id: string; notes?: string }) =>
    apiRequest<Application>("/applications/prepare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitApplication: (
    id: string,
    payload: {
      idempotency_key: string;
      outcome: "submitted" | "failed";
      confirmation_id?: string;
      manual_confirmed?: boolean;
      error_message?: string;
    },
  ) =>
    apiRequest<Application>(`/applications/${id}/submit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateApplicationStatus: (
    id: string,
    payload: { status: string; confidence: "confirmed" | "user_reported"; reason?: string },
  ) =>
    apiRequest<Application>(`/applications/${id}/status`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getGmailStatus: () => apiRequest<GmailStatus>("/integrations/gmail/status", { method: "GET" }),
  authorizeGmail: () =>
    apiRequest<{ authorization_url: string }>("/integrations/gmail/authorize", { method: "GET" }),
  disconnectGmail: () => apiRequest<void>("/integrations/gmail", { method: "DELETE" }),
  listEmailTemplates: () => apiRequest<EmailTemplateInfo[]>("/emails/templates", { method: "GET" }),
  listEmailDrafts: () => apiRequest<EmailDraft[]>("/emails/drafts", { method: "GET" }),
  generateEmailDraft: (payload: {
    job_listing_id?: string;
    application_id?: string;
    draft_type?: "application" | "follow_up" | "custom";
    template_key?: string;
    recipient_email?: string;
    custom_note?: string;
  }) =>
    apiRequest<EmailDraft>("/emails/drafts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateEmailDraft: (
    id: string,
    payload: { recipient_email?: string; subject?: string; body?: string },
  ) =>
    apiRequest<EmailDraft>(`/emails/drafts/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  pushGmailDraft: (id: string) =>
    apiRequest<EmailDraft>(`/emails/drafts/${id}/gmail-draft`, { method: "POST" }),
  sendEmailDraft: (
    id: string,
    payload: { user_approved_send: boolean; confirm_unverified_recipient?: boolean },
  ) =>
    apiRequest<EmailDraft>(`/emails/drafts/${id}/send`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAutomationStatus: () =>
    apiRequest<AutomationStatus>("/automation/status", { method: "GET" }),
  pauseAutomation: () =>
    apiRequest<AutomationStatus>("/automation/pause", { method: "POST" }),
  resumeAutomation: () =>
    apiRequest<AutomationStatus>("/automation/resume", { method: "POST" }),
  listTasks: () => apiRequest<BackgroundTask[]>("/automation/tasks", { method: "GET" }),
  enqueueTask: (payload: {
    task_type:
      | "discover_jobs"
      | "evaluate_pending_jobs"
      | "check_freshness"
      | "run_autonomous_pipeline";
    payload?: Record<string, unknown>;
  }) =>
    apiRequest<BackgroundTask>("/automation/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  retryTask: (id: string) =>
    apiRequest<BackgroundTask>(`/automation/tasks/${id}/retry`, { method: "POST" }),
  runWorkerCycle: () =>
    apiRequest<{ processed_count: number }>("/automation/run-cycle", { method: "POST" }),
  listSchedules: () =>
    apiRequest<AutomationSchedule[]>("/automation/schedules", { method: "GET" }),
  createSchedule: (payload: {
    name: string;
    task_type:
      | "discover_jobs"
      | "evaluate_pending_jobs"
      | "check_freshness"
      | "run_autonomous_pipeline";
    interval_minutes: number;
  }) =>
    apiRequest<AutomationSchedule>("/automation/schedules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSchedule: (id: string) =>
    apiRequest<void>(`/automation/schedules/${id}`, { method: "DELETE" }),
  listNotifications: (unreadOnly = false) =>
    apiRequest<NotificationItem[]>(
      `/notifications?unread_only=${unreadOnly ? "true" : "false"}`,
      { method: "GET" },
    ),
  markNotificationRead: (id: string) =>
    apiRequest<NotificationItem>(`/notifications/${id}/read`, { method: "POST" }),
  markAllNotificationsRead: () =>
    apiRequest<{ marked_read: number }>("/notifications/read-all", { method: "POST" }),
  listFollowUps: () => apiRequest<FollowUp[]>("/follow-ups", { method: "GET" }),
  scheduleFollowUp: (applicationId: string, intervalDays = 7) =>
    apiRequest<FollowUp>("/follow-ups", {
      method: "POST",
      body: JSON.stringify({ application_id: applicationId, interval_days: intervalDays }),
    }),
  processDueFollowUps: () =>
    apiRequest<{ drafted: number; cancelled: number }>("/follow-ups/process-due", {
      method: "POST",
    }),
  sendFollowUp: (id: string, userApprovedSend: boolean) =>
    apiRequest<FollowUp>(`/follow-ups/${id}/send`, {
      method: "POST",
      body: JSON.stringify({ user_approved_send: userApprovedSend }),
    }),
  listProductivityTasks: () => apiRequest<TaskItem[]>("/tasks", { method: "GET" }),
  createProductivityTask: (payload: {
    title: string;
    priority: "critical" | "high" | "medium" | "low";
    recurrence?: "none" | "daily" | "weekly";
    due_at?: string;
    remind_at?: string;
  }) =>
    apiRequest<TaskItem>("/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  generateCareerTasks: () =>
    apiRequest<TaskItem[]>("/tasks/generate-from-applications", { method: "POST" }),
  updateProductivityTask: (
    id: string,
    payload: { status?: "todo" | "in_progress" | "completed" },
  ) =>
    apiRequest<TaskItem>(`/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteProductivityTask: (id: string) =>
    apiRequest<void>(`/tasks/${id}`, { method: "DELETE" }),
  listFocusSessions: () => apiRequest<FocusSession[]>("/focus-sessions", { method: "GET" }),
  startFocusSession: (payload: {
    title: string;
    planned_minutes: number;
    strict_mode: boolean;
    task_id?: string;
  }) =>
    apiRequest<FocusSession>("/focus-sessions/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  stopFocusSession: (
    id: string,
    payload: {
      outcome: "completed" | "exited_early";
      confirm_early_exit?: boolean;
      exit_reason?: string;
    },
  ) =>
    apiRequest<FocusSession>(`/focus-sessions/${id}/stop`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getProductivitySummary: () =>
    apiRequest<ProductivitySummary>("/productivity/summary", { method: "GET" }),
  getOnboardingGuidance: () =>
    apiRequest<OnboardingGuidance>("/onboarding/guidance", { method: "GET" }),
  exportAccountData: () => apiRequest<Record<string, unknown>>("/account/export", { method: "GET" }),
  deleteAccount: (password: string, confirmDelete: boolean) =>
    apiRequest<void>("/account", {
      method: "DELETE",
      body: JSON.stringify({ password, confirm_delete: confirmDelete }),
    }),
};
