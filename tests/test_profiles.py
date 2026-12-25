"""Public profiles: nothing shows until the reader adds it, and one switch hides it all."""

import pytest

from app.config import settings
from app.services.catalog_service import CatalogService
from test_library_app import _register, _switch_reader, client  # noqa: F401
from test_scholia import NOTE, _note, _publish


@pytest.fixture()
def reader(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "PROFILES_ENABLED", True)
    monkeypatch.setattr(settings, "SCHOLIA_ENABLED", True)
    _register(client)
    client.post("/account", data={"display_name": "Reader", "username": "reader.one"})
    return client


def _as_stranger(client, path="/u/reader.one"):  # noqa: F811
    kept = dict(client.cookies)
    client.cookies.clear()
    response = client.get(path)
    for name, value in kept.items():
        client.cookies.set(name, value)
    return response


def test_an_empty_page_exists_only_for_its_owner(reader):
    assert _as_stranger(reader).status_code == 404
    assert "nobody else can see it yet" in reader.get("/u/reader.one").text


def test_a_private_note_never_reaches_the_page(reader):
    note = _note(reader)
    assert "Publish the note first" in reader.post("/account/profile/pin", data={"note": note, "on": "true"}).text
    assert _as_stranger(reader).status_code == 404
    _publish(reader, note)
    reader.post("/account/profile/pin", data={"note": note, "on": "true"})
    page = _as_stranger(reader).text
    assert NOTE in page and "Pinned notes" in page and "reader@example.com" not in page
    _publish(reader, note, False)
    assert _as_stranger(reader).status_code == 404


def test_recommendations_link_library_books_and_can_be_withdrawn(reader):
    work = CatalogService().get_works()[0]
    assert "10 to 400" in reader.post("/account/profile/recommend", data={"title": work["title"], "reason": "Good"}).text
    reader.post("/account/profile/recommend", data={"title": work["title"], "author": work["author"],
                                                    "after_title": "Walden", "reason": "It argues back on every page."})
    page = _as_stranger(reader).text
    assert "After Walden, read" in page and "/library/book/" in page
    editor = reader.get("/account/profile").text
    made = editor.split('name="recommendation" value="')[1].split('"')[0]
    _switch_reader(reader, "other@example.com")
    reader.post("/account/profile/withdraw", data={"recommendation": made})
    assert _as_stranger(reader).status_code == 200                 # not theirs to remove


def test_hiding_removes_the_page_and_photo(reader):
    reader.post("/account/profile", data={"reading_for": "Why empires end"})
    assert "Why empires end" in _as_stranger(reader).text
    reader.post("/account/profile", data={"reading_for": "Why empires end", "hidden": "true"})
    assert _as_stranger(reader).status_code == 404
    assert _as_stranger(reader, "/u/reader.one/photo").status_code == 404
    assert "Only you can see" in reader.get("/u/reader.one").text


def test_pins_have_a_limit(reader):
    notes = [_note(reader, page=n + 1) for n in range(7)]
    for note in notes:
        _publish(reader, note)
        last = reader.post("/account/profile/pin", data={"note": note, "on": "true"})
    assert "Unpin one" in last.text


def test_dark_until_the_flag_is_on(client):  # noqa: F811
    _register(client)
    assert client.get("/account/profile").status_code == 404
    assert "/account/profile" not in client.get("/account").text


def test_the_kept_ten_carries_its_shield_and_preview_image(reader, monkeypatch):
    from app.services.name_ten import store
    from test_name_ten_profile import _ten

    monkeypatch.setattr(settings, "NAME_TEN_ENABLED", True)
    monkeypatch.setattr(settings, "SEALS_ENABLED", True)
    play = reader.post("/ten/play", json={"game_id": 0, "items": _ten("K")}).json()
    reader.post(f"/ten/play/{play['play_id']}/judge")
    if not store.get_play(play["play_id"]).get("verdict_json"):
        pytest.fail("the play was not judged")
    assert _as_stranger(reader, "/u/reader.one/emblem.png").status_code == 404
    reader.post(f"/ten/play/{play['play_id']}/keep")
    assert "The shield of this ten" in _as_stranger(reader).text
    assert _as_stranger(reader, "/u/reader.one/emblem.png").content.startswith(b"\x89PNG")
