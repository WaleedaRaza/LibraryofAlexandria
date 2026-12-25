"""Name Ten persistence, in SQLite (local and tests) and Supabase (production)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

from ...db.database import get_db, get_supabase, is_sqlite_mode


class AlreadyPlayed(ValueError):
    pass


def _placeholders(values: list) -> str:
    return ",".join("?" for _ in values)


def game_for(day: date) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT * FROM ten_game WHERE opens_on = ?", (day.isoformat(),)).fetchone()
        return dict(row) if row else None
    rows = get_supabase().table("ten_game").select("*").eq("opens_on", day.isoformat()).limit(1).execute().data
    return rows[0] if rows else None


def get_game(game_id: int) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT * FROM ten_game WHERE id = ?", (game_id,)).fetchone()
        return dict(row) if row else None
    rows = get_supabase().table("ten_game").select("*").eq("id", game_id).limit(1).execute().data
    return rows[0] if rows else None


def add_game(game_id: int, prompt: str, opens_on: date) -> None:
    record = {"id": game_id, "kind": "daily", "prompt": prompt, "opens_on": opens_on.isoformat()}
    if is_sqlite_mode():
        db = get_db()
        db.execute("INSERT INTO ten_game(id,kind,prompt,opens_on) VALUES(:id,:kind,:prompt,:opens_on)", record)
        db.commit()
    else:
        get_supabase().table("ten_game").insert(record).execute()


def list_count() -> int:
    if is_sqlite_mode():
        return get_db().execute("SELECT count(*) FROM ten_play").fetchone()[0]
    return get_supabase().table("ten_play").select("id", count="exact").limit(1).execute().count or 0


def work_stats(keys: list[str]) -> tuple[dict[str, int], dict[str, float | None]]:
    if not keys:
        return {}, {}
    if is_sqlite_mode():
        rows = [dict(row) for row in get_db().execute(
            f"SELECT work_key,list_count,prior_popularity FROM ten_work_stat WHERE work_key IN ({_placeholders(keys)})",
            keys,
        )]
    else:
        rows = get_supabase().table("ten_work_stat").select("work_key,list_count,prior_popularity").in_(
            "work_key", keys
        ).execute().data or []
    return ({row["work_key"]: row["list_count"] for row in rows},
            {row["work_key"]: row["prior_popularity"] for row in rows})


def pair_counts(keys: list[str]) -> dict[tuple[str, str], int]:
    if is_sqlite_mode():
        rows = get_db().execute(
            f"SELECT work_a,work_b,list_count FROM ten_pair_stat "
            f"WHERE work_a IN ({_placeholders(keys)}) AND work_b IN ({_placeholders(keys)})",
            keys + keys,
        ).fetchall()
        rows = [dict(row) for row in rows]
    else:
        rows = get_supabase().rpc("ten_pair_counts", {"keys": keys}).execute().data or []
    return {(row["work_a"], row["work_b"]): row["list_count"] for row in rows}


def co_named(keys: list[str], limit: int = 400) -> list[tuple[str, str, int]]:
    if is_sqlite_mode():
        marks = _placeholders(keys)
        rows = get_db().execute(
            f"SELECT work_a,work_b,list_count FROM ten_pair_stat "
            f"WHERE (work_a IN ({marks})) <> (work_b IN ({marks})) ORDER BY list_count DESC LIMIT ?",
            keys + keys + [limit],
        ).fetchall()
        rows = [dict(row) for row in rows]
    else:
        rows = get_supabase().rpc("ten_co_named", {"keys": keys, "lim": limit}).execute().data or []
    return [(row["work_a"], row["work_b"], row["list_count"]) for row in rows]


def closest_overlap(keys: list[str]) -> tuple[str | None, int]:
    if is_sqlite_mode():
        row = get_db().execute(
            f"SELECT play_id, count(*) shared FROM ten_play_item WHERE work_key IN ({_placeholders(keys)}) "
            "GROUP BY play_id ORDER BY shared DESC, play_id LIMIT 1",
            keys,
        ).fetchone()
        return (row["play_id"], row["shared"]) if row else (None, 0)
    rows = get_supabase().rpc("ten_closest_play", {"keys": keys}).execute().data or []
    return (rows[0]["play_id"], rows[0]["shared"]) if rows else (None, 0)


def plays_in_game(game_id: int) -> int:
    if is_sqlite_mode():
        return get_db().execute("SELECT count(*) FROM ten_play WHERE game_id = ?", (game_id,)).fetchone()[0]
    return get_supabase().table("ten_play").select("id", count="exact").eq("game_id", game_id).limit(1).execute().count or 0


def rank_counts(raw: float, game_id: int | None) -> tuple[int, int, int]:
    """(below, equal, total) among earlier plays of one game, or all plays when game_id is None."""
    if is_sqlite_mode():
        where, params = ("WHERE game_id = ?", [game_id]) if game_id is not None else ("", [])
        row = get_db().execute(
            f"SELECT count(*) total, sum(raw_score < ?) below, sum(raw_score = ?) equal FROM ten_play {where}",
            [raw, raw] + params,
        ).fetchone()
        return row["below"] or 0, row["equal"] or 0, row["total"] or 0

    def count(op: str | None) -> int:
        query = get_supabase().table("ten_play").select("id", count="exact")
        if game_id is not None:
            query = query.eq("game_id", game_id)
        if op == "lt":
            query = query.lt("raw_score", raw)
        elif op == "eq":
            query = query.eq("raw_score", raw)
        return query.limit(1).execute().count or 0

    return count("lt"), count("eq"), count(None)


def save_play(play: dict, items: list[dict]) -> None:
    """Insert the play and its items, then bump the counters it contributes."""
    record = {**play, "findings_json": play["findings_json"], "badges_json": play.get("badges_json", [])}
    keys = [item["work_key"] for item in items]
    if is_sqlite_mode():
        db = get_db()
        try:
            with db:
                db.execute(
                    "INSERT INTO ten_play(id,game_id,user_id,anon_id,combo_hash,raw_score,score,max_overlap,"
                    "findings_json,badges_json) VALUES(:id,:game_id,:user_id,:anon_id,:combo_hash,:raw_score,"
                    ":score,:max_overlap,:findings_json,:badges_json)",
                    {**record, "findings_json": json.dumps(record["findings_json"]),
                     "badges_json": json.dumps(record["badges_json"])},
                )
                db.executemany(
                    "INSERT INTO ten_play_item(play_id,position,work_key,title,author,book_id,status) "
                    "VALUES(:play_id,:position,:work_key,:title,:author,:book_id,:status)",
                    [{**item, "play_id": play["id"]} for item in items],
                )
                db.executemany(
                    "INSERT INTO ten_work_stat(work_key,title,author,list_count) VALUES(?,?,?,1) "
                    "ON CONFLICT(work_key) DO UPDATE SET list_count = list_count + 1",
                    [(item["work_key"], item["title"], item["author"]) for item in items],
                )
                ordered = sorted(keys)
                db.executemany(
                    "INSERT INTO ten_pair_stat(work_a,work_b,list_count) VALUES(?,?,1) "
                    "ON CONFLICT(work_a,work_b) DO UPDATE SET list_count = list_count + 1",
                    [(a, b) for i, a in enumerate(ordered) for b in ordered[i + 1:]],
                )
        except sqlite3.IntegrityError as exc:
            if "ten_play.game_id, ten_play.user_id" in str(exc) or "idx_ten_one_daily_play" in str(exc):
                raise AlreadyPlayed("You already named your ten for today's game.") from exc
            raise
        return
    database = get_supabase()
    try:
        database.table("ten_play").insert(record).execute()
    except Exception as exc:
        if "idx_ten_one_daily_play" in str(exc) or "duplicate key" in str(exc):
            raise AlreadyPlayed("You already named your ten for today's game.") from exc
        raise
    try:
        database.table("ten_play_item").insert([{**item, "play_id": play["id"]} for item in items]).execute()
    except Exception:
        database.table("ten_play").delete().eq("id", play["id"]).execute()
        raise
    database.rpc("ten_record_list", {
        "keys": keys,
        "titles": [item["title"] for item in items],
        "authors": [item["author"] for item in items],
    }).execute()


def get_play(play_id: str) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT * FROM ten_play WHERE id = ?", (play_id,)).fetchone()
        if not row:
            return None
        play = dict(row)
        for field in ("findings_json", "verdict_json", "badges_json"):
            if isinstance(play.get(field), str):
                play[field] = json.loads(play[field])
        items = [dict(item) for item in get_db().execute(
            "SELECT * FROM ten_play_item WHERE play_id = ? ORDER BY position", (play_id,)
        )]
    else:
        rows = get_supabase().table("ten_play").select("*").eq("id", play_id).limit(1).execute().data
        if not rows:
            return None
        play = rows[0]
        items = get_supabase().table("ten_play_item").select("*").eq("play_id", play_id).order(
            "position"
        ).execute().data or []
    play["items"] = items
    return play


def set_popularity(rows: list[dict]) -> None:
    """Record Open Library popularity for books, without touching their list counts."""
    rows = [{key: row[key] for key in ("work_key", "title", "author", "prior_popularity")}
            for row in rows if row.get("prior_popularity") is not None]
    if not rows:
        return
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.executemany(
                "INSERT INTO ten_work_stat(work_key,title,author,list_count,prior_popularity) "
                "VALUES(:work_key,:title,:author,0,:prior_popularity) "
                "ON CONFLICT(work_key) DO UPDATE SET prior_popularity = excluded.prior_popularity",
                rows,
            )
        return
    get_supabase().table("ten_work_stat").upsert(rows, on_conflict="work_key").execute()


def claim_anonymous(anon_id: str, user_id: str) -> int:
    """Move plays made before signing in onto the account. A second play of the
    same daily game stays anonymous, so the one-ranked-play rule holds."""
    if is_sqlite_mode():
        db = get_db()
        with db:
            cursor = db.execute(
                "UPDATE OR IGNORE ten_play SET user_id = ?, anon_id = NULL WHERE anon_id = ? AND user_id IS NULL",
                (user_id, anon_id),
            )
        return cursor.rowcount
    database = get_supabase()
    plays = database.table("ten_play").select("id").eq("anon_id", anon_id).is_("user_id", "null").execute().data or []
    moved = 0
    for play in plays:
        try:
            database.table("ten_play").update({"user_id": user_id, "anon_id": None}).eq("id", play["id"]).execute()
            moved += 1
        except Exception as exc:
            if "duplicate key" not in str(exc) and "idx_ten_one_daily_play" not in str(exc):
                raise
    return moved


def played(game_id: int, user_id: str) -> str | None:
    """The id of this reader's ranked play of a daily game, if they made one."""
    if is_sqlite_mode():
        row = get_db().execute("SELECT id FROM ten_play WHERE game_id = ? AND user_id = ? LIMIT 1",
                               (game_id, user_id)).fetchone()
        return row[0] if row else None
    rows = get_supabase().table("ten_play").select("id").eq("game_id", game_id).eq("user_id", user_id).limit(
        1).execute().data
    return rows[0]["id"] if rows else None


def save_verdict(play_id: str, verdict: dict, badges: list[dict], user_id: str | None) -> None:
    """Store the judge's words and the badges; signed-in players also keep the badges on their profile."""
    keys = [badge["key"] for badge in badges]
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("UPDATE ten_play SET verdict_json = ?, badges_json = ? WHERE id = ?",
                       (json.dumps(verdict), json.dumps(badges), play_id))
            if user_id:
                db.executemany("INSERT OR IGNORE INTO user_badge(user_id, badge_key, play_id) VALUES(?,?,?)",
                               [(user_id, key, play_id) for key in keys])
        return
    database = get_supabase()
    database.table("ten_play").update({"verdict_json": verdict, "badges_json": badges}).eq("id", play_id).execute()
    if user_id and keys:
        database.table("user_badge").insert(
            [{"user_id": user_id, "badge_key": key, "play_id": play_id} for key in keys]
        ).execute()


def share_slug(play_id: str, slug: str) -> str:
    """Give a play its public slug once; later calls return the slug it already has."""
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("UPDATE ten_play SET share_slug = ? WHERE id = ? AND share_slug IS NULL", (slug, play_id))
        return db.execute("SELECT share_slug FROM ten_play WHERE id = ?", (play_id,)).fetchone()[0]
    database = get_supabase()
    database.table("ten_play").update({"share_slug": slug}).eq("id", play_id).is_("share_slug", "null").execute()
    rows = database.table("ten_play").select("share_slug").eq("id", play_id).limit(1).execute().data
    return rows[0]["share_slug"]


def play_by_slug(slug: str) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT id FROM ten_play WHERE share_slug = ?", (slug,)).fetchone()
        return get_play(row[0]) if row else None
    rows = get_supabase().table("ten_play").select("id").eq("share_slug", slug).limit(1).execute().data
    return get_play(rows[0]["id"]) if rows else None


SHELF_FIELDS = ("position", "work_key", "title", "author", "book_id")


def keep_ten(user_id: str, items: list[dict]) -> None:
    """Make a list the reader's ten, replacing the one they had."""
    rows = [{"user_id": user_id, **{field: item.get(field) for field in SHELF_FIELDS}} for item in items]
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("DELETE FROM shelf_item WHERE user_id = ?", (user_id,))
            db.executemany(
                "INSERT INTO shelf_item(user_id,position,work_key,title,author,book_id) "
                "VALUES(:user_id,:position,:work_key,:title,:author,:book_id)", rows)
        return
    database = get_supabase()
    database.table("shelf_item").delete().eq("user_id", user_id).execute()
    database.table("shelf_item").insert(rows).execute()


def get_ten(user_id: str) -> list[dict]:
    if is_sqlite_mode():
        return [dict(row) for row in get_db().execute(
            "SELECT * FROM shelf_item WHERE user_id = ? ORDER BY position", (user_id,))]
    return get_supabase().table("shelf_item").select("*").eq("user_id", user_id).order("position").execute().data or []


def blazon_of(user_id: str, combo_hash: str) -> dict | None:
    """The blazon judged for this exact ten, from the reader's latest play of it."""
    if is_sqlite_mode():
        row = get_db().execute("SELECT verdict_json FROM ten_play WHERE user_id = ? AND combo_hash = ? "
                               "AND verdict_json IS NOT NULL ORDER BY created_at DESC LIMIT 1", (user_id, combo_hash)).fetchone()
        verdict = json.loads(row[0]) if row else {}
    else:
        rows = get_supabase().table("ten_play").select("verdict_json").eq("user_id", user_id).eq(
            "combo_hash", combo_hash).not_.is_("verdict_json", "null").order("created_at", desc=True).limit(1).execute().data
        verdict = rows[0]["verdict_json"] if rows else {}
    return (verdict or {}).get("shield")


def badge_counts(user_id: str) -> dict[str, int]:
    if is_sqlite_mode():
        rows = get_db().execute("SELECT badge_key, count(*) AS n FROM user_badge WHERE user_id = ? GROUP BY badge_key",
                                (user_id,)).fetchall()
        return {row[0]: row[1] for row in rows}
    rows = get_supabase().table("user_badge").select("badge_key").eq("user_id", user_id).execute().data or []
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["badge_key"]] = counts.get(row["badge_key"], 0) + 1
    return counts


def user_by_username(username: str) -> dict | None:
    fields = "id,display_name,username,avatar_key"
    if is_sqlite_mode():
        row = get_db().execute(f"SELECT {fields} FROM users WHERE lower(username) = lower(?)", (username,)).fetchone()
        return dict(row) if row else None
    rows = get_supabase().table("users").select(fields).eq("username", username).limit(1).execute().data
    return rows[0] if rows else None


# --- petitions and seals ------------------------------------------------------

def get_reading(combo_hash: str) -> dict | None:
    if is_sqlite_mode():
        row = get_db().execute("SELECT reading_json FROM ten_reading WHERE combo_hash = ?", (combo_hash,)).fetchone()
        return json.loads(row[0]) if row else None
    rows = get_supabase().table("ten_reading").select("reading_json").eq("combo_hash", combo_hash).limit(1).execute().data
    return rows[0]["reading_json"] if rows else None


def save_reading(combo_hash: str, reading: dict) -> None:
    """The first reading of a list stands; a later one never replaces it."""
    if is_sqlite_mode():
        db = get_db()
        with db:
            db.execute("INSERT OR IGNORE INTO ten_reading(combo_hash, reading_json) VALUES(?,?)",
                       (combo_hash, json.dumps(reading)))
        return
    get_supabase().table("ten_reading").upsert({"combo_hash": combo_hash, "reading_json": reading},
                                               on_conflict="combo_hash", ignore_duplicates=True).execute()


def open_petition(play_id: str, petitioner: str, day: date) -> bool:
    """Take today's petition before any model is asked. False when it is already taken."""
    stale = datetime.now(timezone.utc) - timedelta(minutes=3)  # a weighing that never finished
    if is_sqlite_mode():
        db = get_db()
        try:
            with db:
                db.execute("DELETE FROM ten_petition WHERE petitioner = ? AND outcome_json IS NULL AND created_at < ?",
                           (petitioner, stale.strftime("%Y-%m-%d %H:%M:%S")))
                db.execute("INSERT INTO ten_petition(play_id, petitioner, petition_day) VALUES(?,?,?)",
                           (play_id, petitioner, day.isoformat()))
            return True
        except sqlite3.IntegrityError:
            return False
    table = get_supabase().table("ten_petition")
    table.delete().eq("petitioner", petitioner).is_("outcome_json", "null").lt("created_at", stale.isoformat()).execute()
    try:
        get_supabase().table("ten_petition").insert(
            {"play_id": play_id, "petitioner": petitioner, "petition_day": day.isoformat()}).execute()
        return True
    except Exception as exc:
        if "duplicate key" in str(exc):
            return False
        raise


def close_petition(play_id: str, outcome: dict | None) -> None:
    """Record the outcome, or give the petition back when there is none."""
    if is_sqlite_mode():
        db = get_db()
        with db:
            if outcome is None:
                db.execute("DELETE FROM ten_petition WHERE play_id = ? AND outcome_json IS NULL", (play_id,))
            else:
                db.execute("UPDATE ten_petition SET outcome_json = ? WHERE play_id = ?", (json.dumps(outcome), play_id))
        return
    table = get_supabase().table("ten_petition")
    if outcome is None:
        table.delete().eq("play_id", play_id).is_("outcome_json", "null").execute()
    else:
        table.update({"outcome_json": outcome}).eq("play_id", play_id).execute()


def get_petition(play_id: str) -> dict | None:
    """The outcome for a play, once there is one."""
    if is_sqlite_mode():
        row = get_db().execute("SELECT outcome_json FROM ten_petition WHERE play_id = ?", (play_id,)).fetchone()
        return json.loads(row[0]) if row and row[0] else None
    rows = get_supabase().table("ten_petition").select("outcome_json").eq("play_id", play_id).limit(1).execute().data
    return rows[0]["outcome_json"] if rows else None


def seals_of(user_id: str) -> list[dict]:
    """Every seal this reader has been given, newest first, with the work keys that draw it."""
    if is_sqlite_mode():
        rows = [dict(row) for row in get_db().execute(
            "SELECT t.play_id, t.outcome_json, t.petition_day FROM ten_petition t JOIN ten_play p ON p.id = t.play_id "
            "WHERE p.user_id = ? AND t.outcome_json IS NOT NULL ORDER BY t.created_at DESC", (user_id,))]
        for row in rows:
            row["outcome_json"] = json.loads(row["outcome_json"])
            row["keys"] = [item[0] for item in get_db().execute(
                "SELECT work_key FROM ten_play_item WHERE play_id = ?", (row["play_id"],))]
    else:
        rows = get_supabase().table("ten_petition").select(
            "play_id,outcome_json,petition_day,ten_play!inner(user_id,ten_play_item(work_key))"
        ).eq("ten_play.user_id", user_id).not_.is_("outcome_json", "null").order("created_at", desc=True).execute().data or []
        for row in rows:
            row["keys"] = [item["work_key"] for item in row.pop("ten_play")["ten_play_item"]]
    return [row for row in rows if row["outcome_json"].get("god")]
