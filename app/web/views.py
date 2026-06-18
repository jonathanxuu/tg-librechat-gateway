from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse


router = APIRouter(tags=["web"])

_INDEX_PATH = Path(__file__).resolve().parent / "index.html"
_DEVELOPERS_PATH = Path(__file__).resolve().parent / "developers.html"


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    return _INDEX_PATH.read_text(encoding="utf-8")


@router.get("/developers", response_class=HTMLResponse, include_in_schema=False)
async def developers() -> str:
    return _DEVELOPERS_PATH.read_text(encoding="utf-8")
