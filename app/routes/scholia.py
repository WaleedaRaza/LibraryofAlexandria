"""Scholia: public notes in the margin of a book, the board of all of them, and moderation."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .. import templates
from ..config import settings
from ..services.catalog_service import CatalogService
from ..services.scholia_service import PAGE_SIZE, ScholiaError, ScholiaService
from .auth import get_current_user_optional, get_current_user_required
from .review import reviewer_required


def require_enabled() -> None:
    if not settings.SCHOLIA_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


router = APIRouter(dependencies=[Depends(require_enabled)])


def _shown(row: dict, books: dict) -> dict:
    """What anyone may see of a note: never the reader's account id."""
    book = books.get(row["book_id"]) or {}
    shown = {key: row.get(key) for key in ("id", "book_id", "page_number", "selected_text", "note", "username",
                                           "keeps", "kept", "is_own")}
    return {**shown, "reader": row.get("display_name") or "A reader", "book_title": book.get("title") or "A book"}


def _attempt(action):
    try:
        return action()
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScholiaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_class=HTMLResponse)
def board(request: Request, book: str = "", reader: str = "", kept: bool = False, sort: str = "new", page: int = 1,
          user=Depends(get_current_user_optional)):
    page, sort = min(max(page, 1), 500), "kept" if sort == "kept" else "new"
    rows = [] if kept and not user else ScholiaService().list(
        book_id=book[:200] or None, username=reader[:24] or None, kept_by=user["id"] if kept else None,
        viewer_id=user["id"] if user else None, sort=sort, page=page)
    books = {row["id"]: row for row in CatalogService().get_books(limit=100000)}
    return templates.TemplateResponse("scholia/board.html", {
        "request": request, "user": user, "scholia": [_shown(row, books) for row in rows], "book": books.get(book),
        "book_id": book, "reader": reader, "kept": kept, "sort": sort, "page": page, "more": len(rows) == PAGE_SIZE})


@router.get("/book/{book_id}", response_class=JSONResponse)
def for_book(book_id: str, page: int, user=Depends(get_current_user_optional)):
    """The notes beside one page of one book."""
    book = CatalogService().get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    rows = ScholiaService().list(book_id=book_id, page_number=page, viewer_id=user["id"] if user else None)
    return {"scholia": [_shown(row, {book_id: book}) for row in rows]}


@router.post("/note/{highlight_id}/publish", response_class=JSONResponse)
async def publish(highlight_id: str, request: Request, user=Depends(get_current_user_required)):
    data = await request.json()
    if not isinstance(data, dict) or not isinstance(data.get("public"), bool):
        raise HTTPException(status_code=400, detail="Say whether the note should be public.")
    return await _in_thread(lambda: ScholiaService().publish(user, highlight_id, data["public"]))


@router.post("/{highlight_id}/keep", response_class=JSONResponse)
def keep(highlight_id: str, user=Depends(get_current_user_required)):
    return _attempt(lambda: ScholiaService().toggle_keep(user, highlight_id))


@router.post("/{highlight_id}/report", response_class=JSONResponse)
async def report(highlight_id: str, request: Request, user=Depends(get_current_user_required)):
    data = await request.json()
    reason = str(data.get("reason") or "") if isinstance(data, dict) else ""
    await _in_thread(lambda: ScholiaService().report(user, highlight_id, reason))
    return {"success": True}


async def _in_thread(action):
    return await asyncio.to_thread(_attempt, action)


@router.get("/reports", response_class=HTMLResponse)
def reports(request: Request, user=Depends(reviewer_required)):
    return templates.TemplateResponse("scholia/reports.html", {
        "request": request, "user": user, "reports": ScholiaService().open_reports()})


@router.post("/{highlight_id}/resolve", response_class=JSONResponse)
async def resolve(highlight_id: str, request: Request, user=Depends(reviewer_required)):
    data = await request.json()
    if not isinstance(data, dict) or not isinstance(data.get("hide"), bool):
        raise HTTPException(status_code=400, detail="Choose hide or dismiss.")
    await _in_thread(lambda: ScholiaService().resolve(highlight_id, data["hide"]))
    return {"success": True}
