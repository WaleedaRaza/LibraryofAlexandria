"""Storage for the librarian: the reader card, the conversation, and what was used today."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from ..db.database import get_db, get_supabase, is_sqlite_mode


def _iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if is_sqlite_mode() else value.isoformat()


def _write(sql: str, params: tuple | dict) -> None:
    db = get_db()
    with db:
        db.execute(sql, params)


# ---- the card -----------------------------------------------------------------------------
def get_card(user_id: str) -> dict:
    """{answers, question, card}: the interview so far, the question on the table, and the finished card."""
    if is_sqlite_mode():
        row = get_db().execute("SELECT * FROM reader_card WHERE user_id = ?", (user_id,)).fetchone()
        row = dict(row) if row else None
        for field in ("answers_json", "card_json"):
            if row and row[field]:
                row[field] = json.loads(row[field])
    else:
        rows = get_supabase().table("reader_card").select("*").eq("user_id", user_id).limit(1).execute().data
        row = rows[0] if rows else None
    row = row or {}
    return {"answers": row.get("answers_json") or [], "question": row.get("question") or "", "card": row.get("card_json")}


def save_card(user_id: str, *, answers: list, question: str, card: dict | None) -> None:
    record = {"user_id": user_id, "answers_json": answers, "question": question, "card_json": card}
    if is_sqlite_mode():
        _write("INSERT INTO reader_card(user_id, answers_json, question, card_json) VALUES(:user_id,:answers_json,:question,:card_json) "
               "ON CONFLICT(user_id) DO UPDATE SET answers_json = excluded.answers_json, question = excluded.question, "
               "card_json = excluded.card_json",
               {**record, "answers_json": json.dumps(answers), "card_json": json.dumps(card) if card else None})
    else:
        get_supabase().table("reader_card").upsert(record, on_conflict="user_id").execute()


def forget(user_id: str) -> None:
    """Remove the card and the whole conversation. The daily count stays."""
    for table in ("reader_card", "librarian_message"):
        if is_sqlite_mode():
            _write(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        else:
            get_supabase().table(table).delete().eq("user_id", user_id).execute()


# ---- the conversation ---------------------------------------------------------------------
def messages(user_id: str, limit: int = 40) -> list[dict]:
    if is_sqlite_mode():
        rows = [dict(row) for row in get_db().execute(
            "SELECT * FROM librarian_message WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?", (user_id, limit))]
        for row in rows:
            row["extras_json"] = json.loads(row["extras_json"])
    else:
        rows = get_supabase().table("librarian_message").select("*").eq("user_id", user_id).order(
            "created_at", desc=True).limit(limit).execute().data or []
    return [{**row, "extras": row["extras_json"]} for row in reversed(rows)]


def get_message(user_id: str, message_id: str) -> dict | None:
    return next((row for row in messages(user_id, 200) if row["id"] == message_id), None)


def add_message(user_id: str, role: str, content: str, extras: dict | None = None) -> dict:
    record = {"id": f"lib_{uuid.uuid4().hex[:16]}", "user_id": user_id, "role": role, "content": content,
              "extras_json": extras or {}}
    if is_sqlite_mode():
        _write("INSERT INTO librarian_message(id, user_id, role, content, extras_json) "
               "VALUES(:id,:user_id,:role,:content,:extras_json)", {**record, "extras_json": json.dumps(extras or {})})
    else:
        get_supabase().table("librarian_message").insert(record).execute()
    return {**record, "extras": record["extras_json"]}


# ---- allowance ----------------------------------------------------------------------------
def reserve(user_id: str, kind: str, own_key: bool) -> str:
    """Record a use before the model is called, so parallel requests cannot slip past the limit."""
    record = {"id": f"use_{uuid.uuid4().hex[:16]}", "user_id": user_id, "kind": kind, "own_key": own_key}
    if is_sqlite_mode():
        _write("INSERT INTO librarian_use(id, user_id, kind, own_key) VALUES(:id,:user_id,:kind,:own_key)", record)
    else:
        get_supabase().table("librarian_use").insert(record).execute()
    return record["id"]


def release(use_id: str) -> None:
    if is_sqlite_mode():
        _write("DELETE FROM librarian_use WHERE id = ?", (use_id,))
    else:
        get_supabase().table("librarian_use").delete().eq("id", use_id).execute()


def used(user_id: str, kind: str, *, days: int | None = 1, house_only: bool = True) -> int:
    since = _iso(datetime.now(timezone.utc) - timedelta(days=days or 36500))
    if is_sqlite_mode():
        return get_db().execute(
            "SELECT count(*) FROM librarian_use WHERE user_id = ? AND kind = ? AND created_at >= ?"
            + (" AND own_key = 0" if house_only else ""), (user_id, kind, since)).fetchone()[0]
    query = get_supabase().table("librarian_use").select("id", count="exact").eq("user_id", user_id).eq(
        "kind", kind).gte("created_at", since)
    if house_only:
        query = query.eq("own_key", False)
    return query.limit(1).execute().count or 0
