"""Scholia: notes a reader chose to leave for the next reader of the same page.

The name is the Alexandrian one: scholia were the comments that the Library's
scholars wrote beside the texts they edited. Here a scholion is a highlight
with a note whose owner switched it to public.

Rules kept in this one place:
- Private stays the default; publishing is a separate, explicit act.
- A scholion must carry a note: commentary, not a bare quotation.
- Quotes from books that are not public domain are capped at QUOTE_CAP_WORDS.
- A reader may publish at most DAILY_LIMIT notes in any 24 hours.
- Hidden notes (after a report) never appear anywhere but the owner's own notebook.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from ..db.database import get_db, get_supabase, is_sqlite_mode
from .catalog_service import CatalogService
from .user_service import UserService

QUOTE_CAP_WORDS = 75
MIN_NOTE_CHARS = 10
DAILY_LIMIT = 30
PAGE_SIZE = 30
PUBLIC_DOMAIN_RIGHTS = {"public_domain", "open_license"}


class ScholiaError(ValueError):
    """A reason the request cannot be done, phrased for the reader."""


def is_public_domain(book: dict | None) -> bool:
    """Whether full quotation is allowed. Unknown means no: the cap is the safe side."""
    if not book:
        return False
    return bool(book.get("public_domain")) or book.get("rights_status") in PUBLIC_DOMAIN_RIGHTS


def quote_words(text: str) -> int:
    return len((text or "").split())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if is_sqlite_mode() else value.isoformat()


class ScholiaService:
    # ---- publishing -------------------------------------------------------------------
    def publish(self, user: dict, highlight_id: str, public: bool) -> dict:
        highlight = UserService().get_highlight(user["id"], highlight_id)
        if not highlight:
            raise PermissionError("Passage not found")
        if not public:
            self._set_visibility(highlight_id, user["id"], "private", None)
            return {"visibility": "private"}
        book = CatalogService().get_book(highlight["book_id"])
        if not book:
            raise ScholiaError("This copy is private to you, so notes on it stay private too.")
        if highlight.get("hidden_at"):
            raise ScholiaError("This note was hidden after a report, so it can't be published again.")
        note = (highlight.get("note") or "").strip()
        if len(note) < MIN_NOTE_CHARS:
            raise ScholiaError("Write a note of at least a sentence first. Scholia are comments, not bare quotes.")
        if not is_public_domain(book) and quote_words(highlight["selected_text"]) > QUOTE_CAP_WORDS:
            raise ScholiaError(
                f"This book may still be in copyright, so a public note can quote at most {QUOTE_CAP_WORDS} words. "
                "Keep a shorter passage and publish that."
            )
        if highlight.get("visibility") != "public" and self._published_since(user["id"], _now() - timedelta(days=1)) >= DAILY_LIMIT:
            raise ScholiaError(f"You've published {DAILY_LIMIT} notes today. The rest can wait until tomorrow.")
        published_at = highlight.get("published_at") or _iso(_now())
        self._set_visibility(highlight_id, user["id"], "public", published_at)
        return {"visibility": "public", "published_at": published_at}

    def _set_visibility(self, highlight_id: str, user_id: str, visibility: str, published_at) -> None:
        record = {"visibility": visibility, "published_at": published_at}
        if is_sqlite_mode():
            db = get_db()
            db.execute("UPDATE highlights SET visibility=:visibility, published_at=:published_at WHERE id=:id AND user_id=:user_id",
                       {**record, "id": highlight_id, "user_id": user_id})
            db.commit()
        else:
            get_supabase().table("highlights").update(record).eq("id", highlight_id).eq("user_id", user_id).execute()

    def _published_since(self, user_id: str, since: datetime) -> int:
        if is_sqlite_mode():
            return get_db().execute(
                "SELECT count(*) FROM highlights WHERE user_id=? AND visibility='public' AND published_at>=?",
                (user_id, _iso(since)),
            ).fetchone()[0]
        return get_supabase().table("highlights").select("id", count="exact").eq("user_id", user_id) \
            .eq("visibility", "public").gte("published_at", _iso(since)).limit(1).execute().count or 0

    # ---- reading ----------------------------------------------------------------------
    def list(self, *, book_id: str | None = None, page_number: int | None = None, username: str | None = None, kept_by: str | None = None,
             viewer_id: str | None = None, sort: str = "new", page: int = 1) -> list[dict]:
        """Public, unhidden scholia, newest first (or most kept first), with keep counts and the viewer's keeps."""
        limit, offset = PAGE_SIZE, max(0, page - 1) * PAGE_SIZE
        rows = self._query(book_id=book_id, page_number=page_number, username=username, kept_by=kept_by,
                           limit=500 if sort == "kept" else limit, offset=0 if sort == "kept" else offset)
        ids = [row["id"] for row in rows]
        counts, mine = self._keep_counts(ids), self._kept_by(viewer_id, ids)
        for row in rows:
            row["keeps"] = counts.get(row["id"], 0)
            row["kept"] = row["id"] in mine
            row["is_own"] = bool(viewer_id and row["user_id"] == viewer_id)
        if sort == "kept":
            rows.sort(key=lambda row: (row["keeps"], row.get("published_at") or ""), reverse=True)
            rows = rows[offset:offset + limit]
        return rows

    def _query(self, *, book_id, page_number, username, kept_by, limit, offset) -> list[dict]:
        if is_sqlite_mode():
            sql = """SELECT h.id, h.user_id, h.book_id, h.page_number, h.selected_text, h.published_at,
                            a.text note, u.display_name, u.username
                     FROM highlights h JOIN annotations a ON a.highlight_id = h.id
                     JOIN users u ON u.id = h.user_id
                     WHERE h.visibility = 'public' AND h.hidden_at IS NULL AND trim(a.text) <> ''"""
            params: list = []
            if book_id:
                sql += " AND h.book_id = ?"
                params.append(book_id)
            if page_number is not None:
                sql += " AND h.page_number = ?"
                params.append(page_number)
            if username:
                sql += " AND lower(u.username) = lower(?)"
                params.append(username)
            if kept_by:
                sql += " AND h.id IN (SELECT highlight_id FROM scholion_keep WHERE user_id = ?)"
                params.append(kept_by)
            sql += " ORDER BY " + ("h.page_number, h.published_at" if book_id and not username else "h.published_at DESC")
            sql += " LIMIT ? OFFSET ?"
            params += [limit, offset]
            return [dict(row) for row in get_db().execute(sql, params).fetchall()]
        client = get_supabase()
        query = client.table("highlights").select(
            "id,user_id,book_id,page_number,selected_text,published_at,annotations(text),users!inner(display_name,username)"
        ).eq("visibility", "public").is_("hidden_at", "null")
        if book_id:
            query = query.eq("book_id", book_id)
        if page_number is not None:
            query = query.eq("page_number", page_number)
        if username:
            query = query.eq("users.username", username.casefold())
        if kept_by:
            kept = client.table("scholion_keep").select("highlight_id").eq("user_id", kept_by).limit(1000).execute().data or []
            if not kept:
                return []
            query = query.in_("id", [row["highlight_id"] for row in kept])
        if book_id and not username:
            query = query.order("page_number").order("published_at")
        else:
            query = query.order("published_at", desc=True)
        rows = query.range(offset, offset + limit - 1).execute().data or []
        out = []
        for row in rows:
            note = row.pop("annotations", None)
            if isinstance(note, list):
                note = note[0] if note else None
            person = row.pop("users", None) or {}
            if not note or not (note.get("text") or "").strip():
                continue
            out.append({**row, "note": note["text"], "display_name": person.get("display_name"),
                        "username": person.get("username")})
        return out

    def _keep_counts(self, ids: list[str]) -> dict[str, int]:
        if not ids:
            return {}
        if is_sqlite_mode():
            marks = ",".join("?" for _ in ids)
            return {row[0]: row[1] for row in get_db().execute(
                f"SELECT highlight_id, count(*) FROM scholion_keep WHERE highlight_id IN ({marks}) GROUP BY highlight_id", ids)}
        counts: dict[str, int] = {}
        for row in get_supabase().table("scholion_keep").select("highlight_id").in_("highlight_id", ids).limit(10000).execute().data or []:
            counts[row["highlight_id"]] = counts.get(row["highlight_id"], 0) + 1
        return counts

    def _kept_by(self, user_id: str | None, ids: list[str]) -> set[str]:
        if not user_id or not ids:
            return set()
        if is_sqlite_mode():
            marks = ",".join("?" for _ in ids)
            return {row[0] for row in get_db().execute(
                f"SELECT highlight_id FROM scholion_keep WHERE user_id=? AND highlight_id IN ({marks})", [user_id, *ids])}
        rows = get_supabase().table("scholion_keep").select("highlight_id").eq("user_id", user_id).in_("highlight_id", ids).execute().data or []
        return {row["highlight_id"] for row in rows}

    def get_public(self, highlight_id: str) -> dict | None:
        if is_sqlite_mode():
            row = get_db().execute(
                "SELECT id, user_id, book_id FROM highlights WHERE id=? AND visibility='public' AND hidden_at IS NULL",
                (highlight_id,)).fetchone()
            return dict(row) if row else None
        rows = get_supabase().table("highlights").select("id,user_id,book_id").eq("id", highlight_id) \
            .eq("visibility", "public").is_("hidden_at", "null").limit(1).execute().data
        return rows[0] if rows else None

    # ---- keeping and reporting ----------------------------------------------------------
    def toggle_keep(self, user: dict, highlight_id: str) -> dict:
        scholion = self.get_public(highlight_id)
        if not scholion:
            raise PermissionError("Note not found")
        if scholion["user_id"] == user["id"]:
            raise ScholiaError("This note is already yours.")
        kept = highlight_id in self._kept_by(user["id"], [highlight_id])
        if is_sqlite_mode():
            db = get_db()
            if kept:
                db.execute("DELETE FROM scholion_keep WHERE user_id=? AND highlight_id=?", (user["id"], highlight_id))
            else:
                db.execute("INSERT OR IGNORE INTO scholion_keep(user_id, highlight_id) VALUES(?,?)", (user["id"], highlight_id))
            db.commit()
        elif kept:
            get_supabase().table("scholion_keep").delete().eq("user_id", user["id"]).eq("highlight_id", highlight_id).execute()
        else:
            get_supabase().table("scholion_keep").upsert({"user_id": user["id"], "highlight_id": highlight_id},
                                                        on_conflict="user_id,highlight_id").execute()
        return {"kept": not kept, "keeps": self._keep_counts([highlight_id]).get(highlight_id, 0)}

    def report(self, user: dict, highlight_id: str, reason: str) -> None:
        if not self.get_public(highlight_id):
            raise PermissionError("Note not found")
        record = {"id": f"rep_{uuid.uuid4().hex[:12]}", "highlight_id": highlight_id,
                  "reporter_id": user["id"], "reason": reason.strip()[:500]}
        if is_sqlite_mode():
            db = get_db()
            db.execute("INSERT OR IGNORE INTO scholion_report(id, highlight_id, reporter_id, reason) "
                       "VALUES(:id,:highlight_id,:reporter_id,:reason)", record)
            db.commit()
        else:
            get_supabase().table("scholion_report").upsert(record, on_conflict="highlight_id,reporter_id",
                                                          ignore_duplicates=True).execute()

    def open_reports(self) -> list[dict]:
        if is_sqlite_mode():
            return [dict(row) for row in get_db().execute(
                """SELECT r.id, r.highlight_id, r.reason, r.created_at, h.book_id, h.page_number,
                          h.selected_text, a.text note, u.username
                   FROM scholion_report r JOIN highlights h ON h.id = r.highlight_id
                   LEFT JOIN annotations a ON a.highlight_id = h.id JOIN users u ON u.id = h.user_id
                   WHERE r.status = 'open' ORDER BY r.created_at""")]
        rows = get_supabase().table("scholion_report").select(
            "id,highlight_id,reason,created_at,highlights(book_id,page_number,selected_text,annotations(text),users(username))"
        ).eq("status", "open").order("created_at").limit(200).execute().data or []
        out = []
        for row in rows:
            highlight = row.pop("highlights", None) or {}
            note = highlight.pop("annotations", None)
            if isinstance(note, list):
                note = note[0] if note else None
            out.append({**row, **{k: highlight.get(k) for k in ("book_id", "page_number", "selected_text")},
                        "note": (note or {}).get("text"), "username": (highlight.get("users") or {}).get("username")})
        return out

    def resolve(self, highlight_id: str, hide: bool) -> None:
        status = "hidden" if hide else "dismissed"
        if is_sqlite_mode():
            db = get_db()
            if hide:
                db.execute("UPDATE highlights SET hidden_at=CURRENT_TIMESTAMP, visibility='private' WHERE id=?", (highlight_id,))
            db.execute("UPDATE scholion_report SET status=? WHERE highlight_id=? AND status='open'", (status, highlight_id))
            db.commit()
            return
        client = get_supabase()
        if hide:
            client.table("highlights").update({"hidden_at": _iso(_now()), "visibility": "private"}).eq("id", highlight_id).execute()
        client.table("scholion_report").update({"status": status}).eq("highlight_id", highlight_id).eq("status", "open").execute()
