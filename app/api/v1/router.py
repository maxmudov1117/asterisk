from fastapi import APIRouter
from app.api.v1.endpoints import auth, campaigns, calls, reports, blacklist

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(campaigns.router)
api_router.include_router(calls.router)
api_router.include_router(reports.router)
api_router.include_router(blacklist.router)
