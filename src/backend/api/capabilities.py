"""HTTP routes: capabilities."""

from fastapi import APIRouter
from fastapi.responses import FileResponse
from infrastructure import config

from app.formats import catalog

router = APIRouter()


@router.get("/api/formats")
def formats():
    return catalog()


@router.get("/docs", include_in_schema=False)
def api_docs():
    return FileResponse(config.FRONTEND_DIR / "api.html")
