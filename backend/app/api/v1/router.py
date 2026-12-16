from fastapi import APIRouter

from app.api.v1 import (
    account,
    applications,
    auth,
    automation,
    directory,
    emails,
    evaluations,
    health,
    jobs,
    productivity,
    profile,
    resumes,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(resumes.router)
api_router.include_router(directory.router)
api_router.include_router(jobs.router)
api_router.include_router(evaluations.router)
api_router.include_router(applications.router)
api_router.include_router(emails.router)
api_router.include_router(automation.router)
api_router.include_router(productivity.router)
api_router.include_router(account.router)
