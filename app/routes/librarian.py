"""The librarian's desk at /librarian, and connecting a reader's own model key."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from .. import templates
from ..config import settings
from ..services import librarian, librarian_store as store, reader_key
from .auth import get_current_user_optional, get_current_user_required
from .name_ten import _base_url

logger = logging.getLogger(__name__)


def _enabled() -> None:
    if not settings.LIBRARIAN_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


def _keys_enabled() -> None:
    if not reader_key.available():
        raise HTTPException(status_code=404, detail="Not found")


router = APIRouter(prefix="/librarian", dependencies=[Depends(_enabled)])
_slots = asyncio.Semaphore(3)


def _desk(request: Request, user: dict, error: str = "", draft: str = ""):
    state = store.get_card(user["id"])
    own = reader_key.last_four(user["id"])
    page = {"request": request, "user": user, "error": error, "draft": draft, "card": state["card"],
            "topics": librarian.TOPICS, "number": len(state["answers"]) + 1, "own_key": own,
            "key_available": reader_key.available(), "daily_turns": librarian.DAILY_TURNS}
    if state["card"]:
        page.update(messages=store.messages(user["id"]), turns_left=librarian.turns_left(user["id"]),
                    review_ready=librarian.review_ready(user["id"]))
    else:
        page["question"] = librarian.current_question(state)
    return templates.TemplateResponse("librarian/desk.html", page, status_code=400 if error else 200)


@router.get("", response_class=HTMLResponse)
def desk(request: Request, user=Depends(get_current_user_optional)):
    if not user:
        return RedirectResponse("/auth/login?next=/librarian", status_code=303)
    return _desk(request, user)


@router.post("/interview")
def interview(request: Request, answer: str = Form(""), number: int = Form(...), user=Depends(get_current_user_required)):
    try:
        librarian.answer_question(user["id"], answer, number)
    except librarian.LibrarianError as exc:
        return _desk(request, user, str(exc), answer)
    return RedirectResponse("/librarian", status_code=303)


@router.post("/card")
async def edit_card(request: Request, user=Depends(get_current_user_required)):
    form = dict(await request.form())
    try:
        await asyncio.to_thread(librarian.edit_card, user["id"], form)
    except librarian.LibrarianError as exc:
        return await asyncio.to_thread(_desk, request, user, str(exc))
    return RedirectResponse("/librarian#card", status_code=303)


@router.post("/forget")
def forget(user=Depends(get_current_user_required)):
    store.forget(user["id"])
    return RedirectResponse("/librarian", status_code=303)


async def _reply(user: dict, call, *args) -> JSONResponse:
    try:
        async with _slots:
            message = await asyncio.to_thread(call, user, *args)
    except librarian.LibrarianError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except librarian.LibrarianAway as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    html = templates.get_template("librarian/message.html").render(message=message)
    return JSONResponse({"html": html, "turns_left": await asyncio.to_thread(librarian.turns_left, user["id"])})


@router.post("/ask")
async def ask(request: Request, user=Depends(get_current_user_required)):
    data = await request.json()
    return await _reply(user, librarian.ask, str(data.get("question") or ""))


@router.post("/review")
async def review(user=Depends(get_current_user_required)):
    return await _reply(user, librarian.review)


@router.post("/find")
def find(message: str = Form(""), book: int = Form(0), user=Depends(get_current_user_required)):
    """Hand one recommended book that the library lacks to the Finder."""
    from ..services.finder_job_service import FinderJobService

    row = store.get_message(user["id"], message)
    books = row["extras"].get("books") or [] if row else []
    if not settings.SOURCE_FINDER_ENABLED or not 0 <= book < len(books) or books[book]["book_id"]:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        job = FinderJobService().create(user["id"], [{"title": books[book]["title"], "author": books[book]["author"]}])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return RedirectResponse(f"/library/find/{job}", status_code=303)


# ---- the reader's own key -----------------------------------------------------------------
# A link, not a form: the site's policy lets forms go only to itself, and that covers redirects.
@router.get("/key/connect", dependencies=[Depends(_keys_enabled)])
def connect(request: Request, user=Depends(get_current_user_required)):
    return RedirectResponse(reader_key.connect_url(user["id"], f"{_base_url(request)}/librarian/key/callback"), status_code=303)


@router.get("/key/callback", dependencies=[Depends(_keys_enabled)])
def callback(request: Request, code: str = "", state: str = "", user=Depends(get_current_user_required)):
    try:
        reader_key.finish(user["id"], code, state)
    except reader_key.ReaderKeyError as exc:
        return _desk(request, user, str(exc))
    except Exception as exc:
        logger.error("Encrypting a reader key failed: %s", type(exc).__name__)
        return _desk(request, user, "Your key could not be stored safely, so it was not stored at all. "
                                    "You can delete it in your OpenRouter settings.")
    return RedirectResponse("/librarian#key", status_code=303)


@router.post("/key/remove", dependencies=[Depends(_keys_enabled)])
def remove(user=Depends(get_current_user_required)):
    reader_key.remove(user["id"])
    return RedirectResponse("/librarian#key", status_code=303)
