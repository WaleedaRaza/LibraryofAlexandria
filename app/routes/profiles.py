"""A reader's public page at /u/{username}, and the private page where they arrange it."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .. import templates
from ..config import settings
from ..services import public_profile
from ..services.catalog_service import CatalogService
from ..services.name_ten import badges as badge_rules, scoring, seals, store
from ..services.scholia_service import ScholiaService
from .account import avatar_response
from .auth import get_current_user_optional, get_current_user_required
from .name_ten import _base_url, proof_states, seal_view
from .scholia import shown

router = APIRouter()


def _notes(reader: dict, viewer: dict | None) -> list[dict]:
    """The reader's published notes, most kept first. Empty when Scholia is off."""
    if not settings.SCHOLIA_ENABLED or not reader.get("username"):
        return []
    rows = ScholiaService().list(username=reader["username"], sort="kept", viewer_id=viewer["id"] if viewer else None)
    books = {book["id"]: book for book in CatalogService().get_books(limit=100000)}
    return [shown(row, books) for row in rows]


def _blazon(user_id: str, ten: list[dict]):
    """The shield of the ten the reader keeps, as (image, words), once it has been judged."""
    keys = [item["work_key"] for item in ten]
    blazon = seals.check_blazon(store.blazon_of(user_id, scoring.combo_hash(keys)))
    return (seals.shield(blazon, keys), seals.blazon_text(blazon)) if blazon else None


def _page(username: str, viewer: dict | None) -> dict:
    """Everything on the page, or 404 when there is nothing the reader chose to show."""
    if not (settings.PROFILES_ENABLED or settings.NAME_TEN_ENABLED):
        raise HTTPException(status_code=404, detail="Not found")
    reader = store.user_by_username(username[:24])
    if not reader:
        raise HTTPException(status_code=404, detail="Not found")
    is_self = bool(viewer and viewer["id"] == reader["id"])
    page = {"reader": reader, "is_self": is_self, "ten": [], "seals": [], "shield": None, "badges": [], "about": {}, "pins": [],
            "notes": [], "recommendations": []}
    if settings.PROFILES_ENABLED:
        page["about"] = public_profile.settings_of(reader["id"])
        if page["about"]["hidden"] and not is_self:
            raise HTTPException(status_code=404, detail="Not found")
        notes = _notes(reader, viewer)
        by_id = {note["id"]: note for note in notes}
        page["pins"] = [by_id[key] for key in public_profile.pinned_ids(reader["id"]) if key in by_id]
        pinned = {note["id"] for note in page["pins"]}
        page["notes"] = [note for note in notes if note["id"] not in pinned][:10]
        page["recommendations"] = public_profile.recommendations(reader["id"])
    if settings.NAME_TEN_ENABLED:
        ten = store.get_ten(reader["id"])
        page["ten"] = proof_states(reader["id"], ten) if is_self else ten
        # Seals and marks are won by a play the reader may not have shared, so they wait for a kept ten.
        if ten:
            counts = store.badge_counts(reader["id"])
            page["badges"] = [{"name": name, "line": line, "count": counts[key]}
                              for key, (name, line) in badge_rules.BADGES.items() if counts.get(key)]
            if settings.SEALS_ENABLED:
                page["seals"] = [seal_view(row["outcome_json"], row["keys"]) for row in store.seals_of(reader["id"])]
                blazon = _blazon(reader["id"], ten)
                page["shield"] = {"image": seals.data_url(blazon[0]), "line": blazon[1]} if blazon else None
    chosen = page["ten"] or page["pins"] or page["notes"] or page["recommendations"] or page["about"].get("reading_for")
    if not chosen and not (is_self and settings.PROFILES_ENABLED):
        raise HTTPException(status_code=404, detail="Not found")
    return page


@router.get("/u/{username}", response_class=HTMLResponse)
def profile(username: str, request: Request, user=Depends(get_current_user_optional)):
    return templates.TemplateResponse("ten/profile.html", {
        "request": request, "user": user, "editable": settings.PROFILES_ENABLED,
        "page_url": f"{_base_url(request)}/u/{username}", **_page(username, user)})


@router.get("/u/{username}/emblem.png")
def emblem(username: str, user=Depends(get_current_user_optional)):
    """The newest seal, or else the shield, at the size link previews want."""
    page = _page(username, user)
    won = store.seals_of(page["reader"]["id"]) if page["seals"] else []
    if won:
        outcome = won[0]["outcome_json"]
        image = seals.seal(outcome["god"], won[0]["keys"], outcome.get("second"))
    elif page["shield"]:
        image = _blazon(page["reader"]["id"], page["ten"])[0]
    else:
        raise HTTPException(status_code=404, detail="Not found")
    return Response(seals.png(image.resize((512, 512), 0)), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=300"})


@router.get("/u/{username}/photo")
def photo(username: str, user=Depends(get_current_user_optional)):
    if not settings.PROFILES_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")
    return avatar_response(_page(username, user)["reader"])


def _enabled() -> None:
    if not settings.PROFILES_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


def _editor(request: Request, user: dict, error: str = "", form: dict | None = None):
    return templates.TemplateResponse("profile_editor.html", {
        "request": request, "user": user, "error": error, "form": form or {}, "notes": _notes(user, user),
        "pinned": public_profile.pinned_ids(user["id"]), "about": public_profile.settings_of(user["id"]),
        "recommendations": public_profile.recommendations(user["id"])}, status_code=400 if error else 200)


def _change(request: Request, user: dict, action, form: dict | None = None):
    try:
        action()
    except ValueError as exc:
        return _editor(request, user, str(exc), form)
    return RedirectResponse("/account/profile", status_code=303)


@router.get("/account/profile", response_class=HTMLResponse, dependencies=[Depends(_enabled)])
def edit(request: Request, user=Depends(get_current_user_optional)):
    if not user:
        return RedirectResponse("/auth/login?next=/account/profile", status_code=303)
    return _editor(request, user)


@router.post("/account/profile", dependencies=[Depends(_enabled)])
def save(request: Request, reading_for: str = Form(""), hidden: bool = Form(False),
         user=Depends(get_current_user_required)):
    return _change(request, user, lambda: public_profile.save_settings(user["id"], reading_for, hidden))


@router.post("/account/profile/pin", dependencies=[Depends(_enabled)])
def pin(request: Request, note: str = Form(""), on: bool = Form(False), user=Depends(get_current_user_required)):
    published = {row["id"] for row in _notes(user, user)}
    return _change(request, user, lambda: public_profile.pin(user["id"], note, published) if on
                   else public_profile.unpin(user["id"], note))


@router.post("/account/profile/recommend", dependencies=[Depends(_enabled)])
def recommend(request: Request, title: str = Form(""), author: str = Form(""), after_title: str = Form(""),
              reason: str = Form(""), user=Depends(get_current_user_required)):
    form = {"title": title, "author": author, "after_title": after_title, "reason": reason}
    return _change(request, user, lambda: public_profile.recommend(user["id"], title, author, after_title, reason), form)


@router.post("/account/profile/withdraw", dependencies=[Depends(_enabled)])
def withdraw(request: Request, recommendation: str = Form(""), user=Depends(get_current_user_required)):
    return _change(request, user, lambda: public_profile.withdraw(user["id"], recommendation))
