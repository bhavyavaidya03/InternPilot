# InternPilot — Autonomous AI Job & Internship Application Assistant

InternPilot is a modular, persistent career automation platform designed for students, freshers, and job seekers across industries. It centralizes permitted job discovery, HR contact management, explainable resume-to-JD matching, employer credibility verification, application tracking, Gmail OAuth drafting/sending, persistent background workers, follow-up automation, focus sessions, and privacy controls.

## Architecture Overview

- **Backend API (`backend/app/main.py`)**: Python 3.13 + FastAPI + SQLAlchemy 2.0 + Alembic.
- **Persistent Worker (`backend/app/worker/runner.py`)**: Independent process polling a durable DB-backed queue with optimistic locking, exponential backoff retries, stale-lock crash recovery, recurring schedules, and dead-letter handling.
- **Frontend (`frontend/`)**: Next.js 15 (App Router, TypeScript, Tailwind CSS) communicating via typed REST endpoints.
- **AI Adapter (`backend/app/ai/client.py`)**: Provider-agnostic structured-output layer (Google Gemini API or deterministic offline fallback) isolated from deterministic eligibility, exclusion, verification, and state-transition rules.

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` and set strong secrets (`SECRET_KEY`, optional `GEMINI_API_KEY`, optional Google OAuth `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`).

### 2. Backend Migrations & API
```powershell
Set-Location backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

### 3. Persistent Background Worker (Separate Terminal)
```powershell
Set-Location backend
python -m app.worker.runner
```

### 4. Frontend Web UI (Separate Terminal)
```powershell
Set-Location frontend
npm install
npm run dev
```

## Verification & Testing

- **Backend Test Suite**:
  ```powershell
  Set-Location backend
  python -m pytest -v
  ```
- **Frontend Typecheck & Production Build**:
  ```powershell
  Set-Location frontend
  npm run typecheck
  npm run build
  ```

## Key Safety & Integrity Guarantees
- **Review Mode Safe Default**: New accounts start in `review` mode with `autonomous_enabled=False`.
- **Deterministic Eligibility & Scam Gating**: Exclusions, work authorization conflicts, and high-risk fee/scam listings are blocked from auto-apply regardless of match score or prompt-injection payloads.
- **Honest Verification & Statuses**: Contacts distinguish `verified_official` from `public_unverified`/`inferred_unverified`; Gmail drafts are never reported as sent; submitted applications require confirmation evidence.
- **Data Privacy**: Fernet-encrypted OAuth tokens at rest, strict per-user tenant isolation, JSON data export (`GET /api/v1/account/export`), and full account/file deletion (`DELETE /api/v1/account`).
