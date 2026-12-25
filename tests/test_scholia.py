"""Scholia: private by default, published on purpose, readable by everyone, removable by a reviewer."""

import pytest

from app.config import settings
from app.db.database import get_db
from app.services import scholia_service
from app.services.catalog_service import CatalogService
from test_library_app import _register, _submission, _switch_reader, client  # noqa: F401

NOTE = "He is describing a habit, not a feeling."


@pytest.fixture()
def board(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "SCHOLIA_ENABLED", True)
    _register(client)
    return client


def _book():
    return CatalogService().get_books()[0]["id"]


def _note(client, text="A short passage.", note=NOTE, page=3, book_id=None):  # noqa: F811
    book_id = book_id or _book()
    made = client.post(f"/read/{book_id}/highlights", json={"page_number": page, "selected_text": text}).json()["highlight"]["id"]
    client.post(f"/read/{book_id}/highlights/{made}/note", json={"text": note})
    return made


def _publish(client, note_id, public=True):  # noqa: F811
    return client.post(f"/scholia/note/{note_id}/publish", json={"public": public})


def _beside(client, page=3):  # noqa: F811
    return client.get(f"/scholia/book/{_book()}", params={"page": page}).json()["scholia"]


def test_dark_until_the_flag_is_on(client):  # noqa: F811
    assert client.get("/scholia").status_code == 404
    assert 'href="/scholia"' not in client.get("/library").text


def test_a_note_is_private_until_published_and_again_after(board):
    note = _note(board)
    assert _beside(board) == [] and NOTE not in board.get("/scholia").text
    assert _publish(board, note).json()["visibility"] == "public"
    board.cookies.clear()                                            # a visitor with no account
    shown = _beside(board)
    assert shown[0]["note"] == NOTE and "user_id" not in shown[0]
    assert _beside(board, page=4) == [] and NOTE in board.get("/scholia").text
    assert board.post(f"/scholia/{note}/keep").status_code in (401, 303)


def test_taking_a_note_back_removes_it(board):
    note = _note(board)
    _publish(board, note)
    assert _publish(board, note, False).json() == {"visibility": "private"}
    assert _beside(board) == []


def test_publishing_rules(board, monkeypatch):
    assert "comments, not bare quotes" in _publish(board, _note(board, note="")).json()["detail"]
    long_quote = _note(board, text="word " * 76)
    assert _publish(board, long_quote).status_code == 400
    monkeypatch.setattr(scholia_service, "is_public_domain", lambda book: True)
    assert _publish(board, long_quote).status_code == 200
    monkeypatch.setattr(scholia_service, "DAILY_LIMIT", 1)
    assert "tomorrow" in _publish(board, _note(board)).json()["detail"]


def test_only_the_writer_can_publish_and_private_copies_stay_private(board):
    mine = _note(board)
    source = _submission(board)
    private = [row[0] for row in get_db().execute("SELECT id FROM book_submissions WHERE id=?", (source["id"],))]
    get_db().execute("INSERT INTO highlights(id,user_id,book_id,page_number,selected_text) SELECT 'hl_p', id, ?, 1, 'x' FROM users", private)
    get_db().execute("INSERT INTO annotations(id,highlight_id,text) VALUES('an_p','hl_p',?)", (NOTE,))
    get_db().commit()
    assert "private to you" in _publish(board, "hl_p").json()["detail"]
    _switch_reader(board, "other@example.com")
    assert _publish(board, mine).status_code == 404


def test_keeping_counts_and_collects(board):
    note = _note(board)
    _publish(board, note)
    assert board.post(f"/scholia/{note}/keep").status_code == 400     # your own
    _switch_reader(board, "other@example.com")
    assert board.post(f"/scholia/{note}/keep").json() == {"kept": True, "keeps": 1}
    assert NOTE in board.get("/scholia?kept=1").text
    assert board.post(f"/scholia/{note}/keep").json() == {"kept": False, "keeps": 0}
    assert NOTE not in board.get("/scholia?kept=1").text


def test_a_reviewer_can_hide_a_reported_note_for_good(board):
    note = _note(board)
    _publish(board, note)
    _switch_reader(board, "other@example.com")
    assert board.post(f"/scholia/{note}/report", json={"reason": "rude"}).status_code == 200
    assert board.get("/scholia/reports").status_code == 403
    get_db().execute("UPDATE users SET role='admin' WHERE email='other@example.com'")
    get_db().commit()
    assert "rude" in board.get("/scholia/reports").text
    assert board.post(f"/scholia/{note}/resolve", json={"hide": True}).status_code == 200
    assert _beside(board) == [] and "rude" not in board.get("/scholia/reports").text
    get_db().execute("UPDATE highlights SET user_id=(SELECT id FROM users WHERE email='other@example.com')")
    get_db().commit()
    assert "hidden after a report" in _publish(board, note).json()["detail"]


def test_notes_are_escaped_and_the_reader_loads_the_margin(board):
    _publish(board, _note(board, note="<script>alert(1)</script> and more"))
    page = board.get("/scholia").text
    assert "<script>alert(1)" not in page and "&lt;script&gt;" in page
    assert "/static/js/scholia.js" in board.get(f"/read/{_book()}").text
