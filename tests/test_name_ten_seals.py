"""The judgment, the petition and the art: rules first, then the route with a fake model."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.agents import llm_provider
from app.config import settings
from app.services.name_ten import judgment, petition, seals, store
from eval.judgment_samples import LISTS, reading, run
from test_library_app import _register, client  # noqa: F401
from test_name_ten_play import ANON, _ten, ten  # noqa: F401

ANSWER = "It made me put the lamp down and call my brother."


def _book(**extra):
    return {"fields": ["history"], "tradition": "greek_roman", "sacred": False, "weight": 3, "marks": [], **extra}


def _raw(marks=("death",) * 4, **extra):
    books = [_book(marks=[mark]) for mark in marks] + [_book() for _ in range(10 - len(marks))]
    return {"books": books, "answers": [], "opposes": [[0, 1]], **extra}


def _items(authors=None):
    return [{"title": f"B{i}", "author": (authors or [str(n) for n in range(10)])[i], "status": "finder"} for i in range(10)]


def _judge(raw, items=None, heart=True):
    return judgment.judge(items or _items(), judgment.check_reading(raw), heart, "B3")


def test_each_side_of_the_scale_refuses_for_its_own_reason():
    assert _judge(_raw())["god"] == "osiris"
    assert _judge(_raw(), heart=False)["reason"] == "heart"
    assert "B3" in _judge(_raw(), heart=False)["line"]
    assert _judge(_raw(opposes=[]))["reason"] == "no_counterweight"
    assert _judge(_raw(), _items(["Same"] * 4 + list("abcdef")))["reason"] == "one_voice"
    light = _raw()
    for book in light["books"][:5]:
        book["weight"] = 1
    assert _judge(light)["reason"] == "light"
    lost = _items()
    for item in lost[:3]:
        item["status"] = "unverified"
    assert _judge(_raw(), lost)["reason"] == "unknown"


def test_near_misses_name_the_god_and_three_claims_bring_amun():
    near = _judge(_raw(marks=("joy",) * 3))
    assert near["god"] is None and near["reason"] == "unclaimed" and near["nearest"] == "hathor"
    crowded = _raw(marks=())
    for book in crowded["books"][:5]:
        book["marks"] = ["death", "joy", "heresy"]
    assert _judge(crowded)["god"] == "amun"


def test_scripture_is_never_graded_or_counted_as_one_author():
    raw = _raw()
    for book in raw["books"][:5]:
        book.update(sacred=True, weight=0)
    assert _judge(raw, _items(["Unknown"] * 5 + list("abcde")))["god"] == "osiris"


@pytest.mark.parametrize("bad", [None, [], {"books": []}, {"books": [_book()] * 9},
                                 {"books": [_book(weight="3")] * 10}, {"books": [_book(weight=9)] * 10}])
def test_unusable_readings_are_refused(bad):
    assert judgment.check_reading(bad) is None


def test_invented_facts_are_dropped_from_a_reading():
    kept = judgment.check_reading({"books": [_book(fields=["gossip", "law", 3], marks=["great"], tradition=["x"])] * 10,
                                   "answers": [[0, 0], [0, 99], ["a", 1], [2, 1]], "opposes": "all"})
    assert kept["books"][0] == {"fields": ["law"], "marks": [], "tradition": "", "sacred": False, "weight": 3}
    assert kept["answers"] == [(2, 1)] and kept["opposes"] == []
    assert judgment.longest_line([(0, 1), (1, 2), (2, 0)]) == 3   # a circle still ends


def test_sample_tens_are_told_apart():
    results = run()
    for refused in ("Hustle shelf", "Teen fantasy", "Mixed casual", "Russian novels"):
        assert results[refused]["god"] is None
    assert results["Programmer"]["god"] == "ptah" and results["Music and love"]["god"] == "hathor"
    assert len({row["god"] for row in results.values() if row["god"]}) >= 7
    assert reading(LISTS["Seeker"].split())["books"][0]["sacred"]


def test_art_is_stable_and_differs_by_list_and_god():
    keys, other = [f"k{i}" for i in range(10)], [f"k{i}" for i in range(1, 11)]
    pictures = {god: seals.seal(god, keys).tobytes() for god in judgment.GODS}
    assert set(seals.GOD_ART) == set(judgment.GODS) and len(set(pictures.values())) == 10
    assert seals.seal("thoth", keys[::-1]).tobytes() == pictures["thoth"] != seals.seal("thoth", other).tobytes()
    for n in range(40):
        blazon = seals.fallback_blazon([f"{n}-{i}" for i in range(10)])
        assert seals.check_blazon(blazon) == blazon and seals.shield(blazon, keys).size == (64, 64)
    assert seals.blazon_text({"division": "per_bend", "field": ["sable", "gules"], "charges": ["flame"],
                              "tincture": "or"}) == "Per bend sable and gules, a flame Or"
    assert seals.check_blazon({"division": "plain", "field": [["x"]], "charges": ["eye"], "tincture": "or"}) is None


class Model:
    def __init__(self, raw=None, heart=True, broken=False):
        self.raw, self.heart, self.broken, self.calls = raw or _raw(), heart, broken, []

    def call(self, agent_name, **kwargs):
        self.calls.append(agent_name)
        if agent_name == "NameTenJudge":
            return {"epithet": "The Reader", "verdict": "Fine.", "shield": {
                "division": "plain", "field": ["azure"], "charges": ["tower"], "tincture": "or"}}
        if self.broken:
            raise RuntimeError("down")
        return self.raw if agent_name == "NameTenReader" else {"true": self.heart}


@pytest.fixture()
def hall(ten, monkeypatch):  # noqa: F811
    model = Model()
    monkeypatch.setattr(settings, "SEALS_ENABLED", True)
    monkeypatch.setattr(settings, "USE_MOCK_AGENTS", False)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test")
    monkeypatch.setattr(llm_provider, "get_llm_provider", lambda: model)
    from app.routes import name_ten as route

    async def confirm(title, author):
        return {"work_key": title, "title": title, "author": author, "popularity": 5}

    monkeypatch.setattr(route.lookup, "confirm", confirm)
    ten.model = model
    return ten


def _play(client: TestClient, name="S", anon=ANON):  # noqa: F811
    items = [{"title": f"{name} Book {i}", "author": f"Author {i}"} for i in range(10)]
    return client.post("/ten/play", json={"game_id": 0, "anon_id": anon, "items": items}).json()


def _ask(client: TestClient, play, answer=ANSWER, anon=ANON):  # noqa: F811
    return client.post(f"/ten/play/{play['play_id']}/petition", json={"anon_id": anon, "answer": answer})


def test_a_chosen_ten_gets_a_seal_on_its_page_card_and_profile(hall):
    _register(hall)
    hall.post("/account", data={"display_name": "Reader", "username": "reader.one"})
    play = _play(hall)
    assert play["shield"]["line"] == "Azure, a tower Or" and play["petition"]["asked"].startswith("S Book")
    shared = hall.post(f"/ten/play/{play['play_id']}/share", json={}).json()["url"].split("/ten")[1]
    before = hall.get(f"/ten{shared}/card.png").content
    answer = _ask(hall, play).json()
    assert answer["chosen"] and answer["seal"]["god"] == "Osiris"
    assert answer["seal"]["image"].startswith("data:image/png;base64,")
    assert "Chosen by Osiris" in hall.get(f"/ten{shared}").text
    after = hall.get(f"/ten{shared}/card.png").content
    assert after != before and Image.open(io.BytesIO(after)).size == (1200, 630)
    hall.post(f"/ten/play/{play['play_id']}/keep")
    assert "Chosen by Osiris" in hall.get("/u/reader.one").text


def test_one_petition_a_day_and_a_settled_answer_repeats(hall):
    play = _play(hall)
    first = _ask(hall, play).json()
    assert _ask(hall, play).json() == first                      # asking again changes nothing
    assert hall.model.calls.count("NameTenReader") == 1
    assert _ask(hall, _play(hall, "Other")).status_code == 409


def test_same_ten_is_read_once_for_everyone(hall):
    second = ANON[:-1] + ("0" if ANON[-1] != "0" else "1")
    _ask(hall, _play(hall))
    hall.model.raw = _raw(marks=("joy",) * 4)
    assert _ask(hall, _play(hall, anon=second), anon=second).json()["seal"]["god"] == "Osiris"


def test_refusal_says_why_and_never_leaks_the_thresholds(hall):
    hall.model.heart = False
    data = _ask(hall, _play(hall)).json()
    assert not data["chosen"] and data["seal"] is None and "could have been about any book" in data["line"]
    assert set(data) == {"chosen", "line", "seal", "nearest"}


def test_a_broken_model_gives_the_petition_back(hall):
    play = _play(hall)
    hall.model.broken = True
    assert _ask(hall, play).status_code == 503
    hall.model.broken = False
    assert _ask(hall, play).json()["chosen"]


def test_petitions_are_private_to_the_player_and_need_an_answer(hall):
    play = _play(hall)
    stranger = ANON[:-1] + ("0" if ANON[-1] != "0" else "1")
    assert _ask(hall, play, anon=stranger).status_code == 404
    assert _ask(hall, play, answer="good book").status_code == 400
    assert store.get_petition(play["play_id"]) is None


def test_seals_are_dark_until_the_flag_and_a_real_model_are_on(ten):  # noqa: F811
    play = ten.post("/ten/play", json={"game_id": 0, "anon_id": ANON, "items": _ten("D")}).json()
    assert play["shield"] is None and play["petition"] is None
    assert _ask(ten, play).status_code == 404
    assert not petition.available()
