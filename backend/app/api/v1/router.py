from fastapi import APIRouter

from app.api.v1.analytics import router as analytics_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.auth import router as auth_router
from app.api.v1.automation import router as automation_router
from app.api.v1.companies import router as companies_router
from app.api.v1.domains import router as domains_router
from app.api.v1.health import router as health_router
from app.api.v1.indeed import router as indeed_router
from app.api.v1.job_generation import router as job_generation_router
from app.api.v1.job_modifications import router as job_modifications_router
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.publishing import router as publishing_router
from app.api.v1.rbac import router as rbac_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(rbac_router)
api_v1_router.include_router(companies_router)
api_v1_router.include_router(onboarding_router)
api_v1_router.include_router(domains_router)
api_v1_router.include_router(indeed_router)
api_v1_router.include_router(job_generation_router)
api_v1_router.include_router(job_modifications_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(publishing_router)
api_v1_router.include_router(automation_router)
api_v1_router.include_router(analytics_router)
