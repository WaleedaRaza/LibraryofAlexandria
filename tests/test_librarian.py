"""The librarian: interview, editable card, advice that answers to the card, allowance, and readers' own keys."""

from urllib.parse import parse_qs, urlsplit

import pytest

from app.agents import llm_provider
from app.config import settings
from app.db.database import get_db
from app.services import librarian, librarian_store as store, reader_key
from app.services.catalog_service import CatalogService
from test_library_app import _register, _switch_reader, client  # noqa: F401
from test_scholia import _note

ANSWERS = ["To understand grief", "Beloved. I forgave my mother.", "The Alchemist, on page ten",
           "At night, on the bus", "Argue about politics, leave my faith alone", "Three hours"]


class Model:
    """Stands in for the model and remembers what it was sent."""

    def __init__(self):
        self.calls, self.reply, self.error = [], {"answer": "Read slowly."}, None

    def call(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        if "interviewing" in request["system_prompt"]:
            return {"question": "You said grief. Which book got closest?"}
        if "into their reader card" in request["system_prompt"]:
            return {key: f"You said: {key}" for key in librarian.LABELS}
        return self.reply


@pytest.fixture()
def model(monkeypatch):
    fake = Model()
    monkeypatch.setattr(settings, "USE_MOCK_AGENTS", False)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "house")
    monkeypatch.setattr(llm_provider, "get_llm_provider", lambda: fake)
    return fake


@pytest.fixture()
def desk(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "LIBRARIAN_ENABLED", True)
    _register(client)
    return client


def _interview(desk):
    for number, answer in enumerate(ANSWERS, 1):
        desk.post("/librarian/interview", data={"answer": answer, "number": number})


def _ask(desk, question="What next?"):
    return desk.post("/librarian/ask", json={"question": question})


def _user_id():
    return get_db().execute("SELECT id FROM users WHERE email = 'reader@example.com'").fetchone()[0]


def test_dark_until_the_flag_is_on(client):  # noqa: F811
    _register(client)
    assert client.get("/librarian").status_code == 404
    assert 'href="/librarian"' not in client.get("/library").text


def test_the_interview_works_with_no_model_and_keeps_the_readers_words(desk):
    assert "Question 1 of 6" in desk.get("/librarian").text
    _interview(desk)
    page = desk.get("/librarian").text
    assert "Your reader card" in page and "I forgave my mother" in page
    away = _ask(desk)
    assert away.status_code == 503 and "away from the desk" in away.json()["detail"]
    assert store.used(_user_id(), "ask") == 0


def test_questions_follow_the_answers_and_a_double_click_counts_once(desk, model):
    desk.post("/librarian/interview", data={"answer": ANSWERS[0], "number": 1})
    desk.post("/librarian/interview", data={"answer": ANSWERS[0], "number": 1})
    page = desk.get("/librarian").text
    assert "Question 2 of 6" in page and "Which book got closest?" in page


def test_advice_must_answer_a_line_of_the_card(desk, model):
    _interview(desk)
    work = CatalogService().get_works()[0]
    model.reply = {"answer": "Two books.", "books": [
        {"title": work["title"], "author": work["author"], "why": "It stays with loss.", "answers_to": "aims"},
        {"title": "Season of Migration to the North", "author": "Tayeb Salih", "why": "It answers Conrad.", "answers_to": "push"},
        {"title": "A Vague Book", "author": "Nobody", "why": "It is good.", "answers_to": "vibes"}]}
    html = _ask(desk).json()["html"]
    assert "/library/book/" in html and "You said: aims" in html and "Find me a copy" in html
    assert "A Vague Book" not in html


def test_books_the_reader_has_are_not_recommended(desk, model):
    _interview(desk)
    work = CatalogService().get_works()[0]
    from app.services.user_service import UserService
    UserService().save_book(_user_id(), work["representative"]["id"])
    model.reply = {"answer": "Here.", "books": [{"title": work["title"], "author": work["author"], "why": "Good.", "answers_to": "aims"}]}
    assert "profile-recs" not in _ask(desk).json()["html"]


def test_invented_quotations_are_cut_and_real_ones_stay(desk, model):
    _interview(desk)
    _note(desk, text="The mind is furnished with ideas by experience alone.")
    model.reply = {"answer": "You kept “furnished with ideas by experience alone” but not “the soul remembers what it never learned”.",
                   "source_numbers": [1, 9]}
    html = _ask(desk).json()["html"]
    assert "furnished with ideas by experience alone" in html and "soul remembers" not in html
    assert "quote removed" in html and html.count("#highlight-") == 1


def test_every_fifth_answer_pushes_back(desk, model):
    _interview(desk)
    pushed = ["PUSHING BACK" in _ask(desk).json()["html"] for _ in range(5)]
    assert pushed == [False] * 4 + [True]


def test_the_daily_limit_and_failures_that_do_not_count(desk, model, monkeypatch):
    monkeypatch.setattr(librarian, "DAILY_TURNS", 2)
    _interview(desk)
    model.error = RuntimeError("down")
    assert _ask(desk).status_code == 503
    model.error = None
    assert [_ask(desk).status_code for _ in range(3)] == [200, 200, 400]
    desk.post("/librarian/forget")
    _interview(desk)
    assert _ask(desk).status_code == 400                           # starting over does not refill the day


def test_the_weekly_review_uses_this_week_and_runs_once(desk, model):
    _interview(desk)
    assert desk.post("/librarian/review").status_code == 400
    old, fresh = _note(desk, text="An old passage."), [_note(desk, text=f"Fresh passage {n}.") for n in range(2)]
    get_db().execute("UPDATE highlights SET created_at = '2020-01-01 00:00:00' WHERE id = ?", (old,))
    get_db().commit()
    assert fresh and "Review my week" in desk.get("/librarian").text
    assert desk.post("/librarian/review").status_code == 200
    assert "Fresh passage 1" in model.calls[-1]["user_prompt"] and "An old passage" not in model.calls[-1]["user_prompt"]
    assert desk.post("/librarian/review").status_code == 400


def test_another_reader_sees_nothing_of_it(desk, model):
    _interview(desk)
    _ask(desk, "My private question")
    message = store.messages(_user_id())[-1]["id"]
    _switch_reader(desk, "other@example.com")
    assert "Question 1 of 6" in desk.get("/librarian").text
    assert desk.post("/librarian/find", data={"message": message, "book": 0}).status_code == 404


def test_editing_the_card_changes_what_the_model_sees(desk, model):
    _interview(desk)
    desk.post("/librarian/card", data={"aims": "Only sea stories"})
    _ask(desk)
    assert "Only sea stories" in model.calls[-1]["user_prompt"] and "You said: aims" not in model.calls[-1]["user_prompt"]


# ---- the reader's own key -----------------------------------------------------------------
KEY = "sk-or-v1-secret-abcd"


@pytest.fixture()
def keyed(desk, monkeypatch):
    """KMS replaced by a stand-in that, like KMS, refuses ciphertext bound to someone else."""
    monkeypatch.setattr(settings, "OWN_KEY_ENABLED", True)
    monkeypatch.setattr(settings, "KMS_KEY_NAME", "projects/p/locations/l/keyRings/r/cryptoKeys/k")

    def kms(action, body):
        if action == "encrypt":
            return {"ciphertext": body["additionalAuthenticatedData"] + "." + body["plaintext"][::-1]}
        bound, _, text = body["ciphertext"].partition(".")
        if bound != body["additionalAuthenticatedData"]:
            raise ValueError("wrong reader")
        return {"plaintext": text[::-1]}

    monkeypatch.setattr(reader_key, "_kms", kms)
    return desk


def _connect(keyed, monkeypatch, state=None):
    sent = {}

    class Reply:
        status_code = 200

        @staticmethod
        def json():
            return {"key": KEY}

    monkeypatch.setattr(reader_key.httpx, "post", lambda url, **kwargs: sent.update(kwargs["json"]) or Reply())
    start = keyed.get("/librarian/key/connect", follow_redirects=False)
    query = {key: value[0] for key, value in parse_qs(urlsplit(start.headers["location"]).query).items()}
    done = keyed.get("/librarian/key/callback", params={"code": "c1", "state": state or query["state"]})
    return query, sent, done


def test_connecting_a_key_stores_only_ciphertext(keyed, monkeypatch):
    import hashlib
    from base64 import urlsafe_b64encode

    _interview(keyed)
    query, sent, done = _connect(keyed, monkeypatch)
    digest = hashlib.sha256(sent["code_verifier"].encode()).digest()
    assert urlsafe_b64encode(digest).rstrip(b"=").decode() == query["code_challenge"]
    row = dict(get_db().execute("SELECT * FROM user_llm_credential").fetchone())
    assert KEY not in str(row) and row["last_four"] == "abcd"
    assert "ending abcd" in done.text and KEY not in done.text
    assert reader_key.decrypt(_user_id(), row["ciphertext"]) == KEY
    with pytest.raises(ValueError):
        reader_key.decrypt("someone-else", row["ciphertext"])
    keyed.post("/librarian/key/remove")
    assert get_db().execute("SELECT count(*) FROM user_llm_credential").fetchone()[0] == 0


def test_a_forged_or_foreign_state_is_refused(keyed, monkeypatch):
    query, _, _ = _connect(keyed, monkeypatch)
    keyed.post("/librarian/key/remove")
    _switch_reader(keyed, "other@example.com")
    for state in (query["state"], "junk", "a.b.c", "a.99999999999.é"):
        _, sent, done = _connect(keyed, monkeypatch, state=state)
        assert done.status_code == 400 and not sent
    assert get_db().execute("SELECT count(*) FROM user_llm_credential").fetchone()[0] == 0


def test_own_key_has_no_daily_limit_and_a_refused_key_never_falls_back(keyed, model, monkeypatch):
    monkeypatch.setattr(librarian, "DAILY_TURNS", 1)
    _interview(keyed)
    _connect(keyed, monkeypatch)
    own, made = Model(), {}
    monkeypatch.setattr(llm_provider, "LLMProvider", lambda **kwargs: made.update(kwargs) or own)
    house = len(model.calls)
    assert [_ask(keyed).status_code for _ in range(3)] == [200] * 3
    assert made["api_key"] == KEY and made["base_url"] == reader_key.BASE_URL
    own.error = type("Refused", (Exception,), {"status_code": 402})()
    refused = _ask(keyed)
    assert refused.status_code == 503 and "refused your key" in refused.json()["detail"]
    assert len(model.calls) == house


def test_keys_stay_dark_without_kms(desk, monkeypatch):
    monkeypatch.setattr(settings, "OWN_KEY_ENABLED", True)
    assert desk.get("/librarian/key/connect").status_code == 404
