# InternPilot Architecture & Implementation Plan

## Confirmed Architecture Decisions
1. **Local-First, Production-Ready Persistence**: SQLAlchemy 2.0 + Alembic configured for self-contained SQLite in local dev and PostgreSQL in production via `DATABASE_URL`. Background workers use a durable DB-backed task queue (`background_tasks` table with atomic claiming, exponential backoff retries, heartbeats, and dead-letter handling) so closing the frontend never halts background work.
2. **Backend**: Python 3.13 + FastAPI + Pydantic v2, cleanly separated into `api`, `core`, `models`, `schemas`, `services`, `connectors`, `ai`, and `worker` modules.
3. **Frontend**: Next.js (App Router, TypeScript, Tailwind CSS) communicating strictly via typed REST APIs.
4. **AI Orchestration**: Provider-agnostic structured-output adapter defaulting to Google Gemini API with deterministic offline/mock fallback. Untrusted external inputs (job descriptions, web pages, uploaded resumes) are strictly isolated from deterministic eligibility rules, state transitions, and authorization checks.
5. **Gmail Integration**: Minimal OAuth 2.0 scope (`gmail.compose` + `gmail.send`) with Fernet-encrypted token storage at rest. Drafts are never reported as sent emails; sends require explicit user approval (unless explicitly configured in post-MVP autonomous mode).

## Milestones
- [x] **M1**: Requirements review, architecture, data model, and plan
- [x] **M2**: Foundation (repo layout, DB, Alembic, Auth, Audit log, Health check, Next.js shell)
- [x] **M3**: Career Profile, Preferences, Exclusions & Resume Upload/Parser
- [x] **M4**: Companies, Recruiter Contacts & Job Discovery Connectors + Deduplication
- [x] **M5**: Deterministic Eligibility, Explainable Matching & Credibility Verification
- [x] **M6**: Application Lifecycle State Machine & Tracker Dashboard
- [x] **M7**: Gmail OAuth, Templates, Drafts & Approved Sending
- [x] **M8**: Persistent Background Workers, Scheduler, Retries & Notifications
- [x] **M9**: Follow-Up Automation, Task Management & Focus Mode
- [x] **M10**: Fresher Onboarding, Controlled Auto-Apply & Security/E2E Hardening
