"""What a reader chose to show on /u/{username}: a line, pinned notes and recommendations.

Everything here is opt-in, item by item. Pins can only point at the reader's
own published notes, so a note taken back also leaves the profile.
"""

from __future__ import annotations

import uuid

from ..db.database import get_db, get_supabase, is_sqlite_mode
from .name_ten import resolve

MAX_PINS = 6
MAX_RECOMMENDATIONS = 10


def _rows(table: str, user_id: str) -> list[dict]:
    if is_sqlite_mode():
        return [dict(row) for row in get_db().execute(
            f"SELECT * FROM {table} WHERE user_id = ? ORDER BY created_at DESC, rowid DESC", (user_id,))]
    return get_supabase().table(table).select("*").eq("user_id", user_id).order("created_at", desc=True).execute().data or []


def _insert(table: str, record: dict) -> None:
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute(f"INSERT INTO {table}({','.join(record)}) VALUES({','.join(':' + key for key in record)})", record)
    else:
        get_supabase().table(table).insert(record).execute()


def _delete(table: str, user_id: str, column: str, value: str) -> None:
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute(f"DELETE FROM {table} WHERE user_id = ? AND {column} = ?", (user_id, value))
    else:
        get_supabase().table(table).delete().eq("user_id", user_id).eq(column, value).execute()


def settings_of(user_id: str) -> dict:
    if is_sqlite_mode():
        row = get_db().execute("SELECT reading_for, hidden FROM reader_profile WHERE user_id = ?", (user_id,)).fetchone()
        rows = [dict(row)] if row else []
    else:
        rows = get_supabase().table("reader_profile").select("reading_for,hidden").eq("user_id", user_id).limit(1).execute().data
    return {"reading_for": rows[0]["reading_for"], "hidden": bool(rows[0]["hidden"])} if rows else \
        {"reading_for": "", "hidden": False}


def save_settings(user_id: str, reading_for: str, hidden: bool) -> None:
    reading_for = " ".join(reading_for.split())
    if len(reading_for) > 160:
        raise ValueError("Keep that line under 160 characters.")
    record = {"user_id": user_id, "reading_for": reading_for, "hidden": hidden}
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("INSERT INTO reader_profile(user_id, reading_for, hidden) VALUES(:user_id,:reading_for,:hidden) "
                       "ON CONFLICT(user_id) DO UPDATE SET reading_for = excluded.reading_for, hidden = excluded.hidden", record)
    else:
        get_supabase().table("reader_profile").upsert(record, on_conflict="user_id").execute()


def pinned_ids(user_id: str) -> list[str]:
    return [row["highlight_id"] for row in _rows("profile_pin", user_id)]


def pin(user_id: str, highlight_id: str, published_ids: set[str]) -> None:
    """published_ids are the reader's notes that are public now; older pins outside it no longer count."""
    if highlight_id not in published_ids:
        raise ValueError("Publish the note first, then pin it.")
    pins = pinned_ids(user_id)
    if highlight_id in pins:
        return
    if len(set(pins) & published_ids) >= MAX_PINS:
        raise ValueError(f"You have pinned {MAX_PINS} notes. Unpin one to make room.")
    _insert("profile_pin", {"user_id": user_id, "highlight_id": highlight_id})


def unpin(user_id: str, highlight_id: str) -> None:
    _delete("profile_pin", user_id, "highlight_id", highlight_id)


def recommendations(user_id: str) -> list[dict]:
    return _rows("recommendation", user_id)


def recommend(user_id: str, title: str, author: str, after_title: str, reason: str) -> None:
    title, reason = title.strip(), " ".join(reason.split())
    if not title:
        raise ValueError("Name the book you recommend.")
    if not 10 <= len(reason) <= 400:
        raise ValueError("Say why in 10 to 400 characters.")
    if len(recommendations(user_id)) >= MAX_RECOMMENDATIONS:
        raise ValueError(f"You have {MAX_RECOMMENDATIONS} recommendations. Remove one to make room.")
    book = resolve(title, author)
    _insert("recommendation", {"id": f"rec_{uuid.uuid4().hex[:12]}", "user_id": user_id, "title": book["title"],
                               "author": book["author"], "book_id": book["book_id"],
                               "after_title": after_title.strip()[:200], "reason": reason})


def withdraw(user_id: str, recommendation_id: str) -> None:
    _delete("recommendation", user_id, "id", recommendation_id)
