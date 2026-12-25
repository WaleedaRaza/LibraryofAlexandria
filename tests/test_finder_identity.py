from app.services import reading_desk
from app.services.finder_identity import (
    best_title_overlap,
    edition_kind,
    fold,
    search_phrases,
    title_variants,
    translator_from,
)
from app.services.reading_desk import _archive_item_files, _initial_candidate, assess_edition


QURAN = {"title": "The Quran", "author": ""}


def test_fold_joins_apostrophes_strips_marks_and_splits_filenames():
    assert fold("Qur'ān") == "quran"
    assert fold("Al-Qurʾān") == "al quran"
    assert fold("TheHolyQuran_YusufAli.pdf") == "the holy quran yusuf ali pdf"


def test_spelling_variants_cover_the_common_transliterations():
    variants = title_variants("The Quran")
    assert {"quran", "koran", "holy quran"} <= set(variants)
    phrases = search_phrases("Koran")
    assert phrases[0] == "Koran"
    assert "quran" in phrases and "qur'an" in phrases
    assert search_phrases("Dune") == ["Dune"]


def test_title_match_survives_spelling_and_run_together_filenames():
    assert best_title_overlap("Quran", "The Koran, translated by J. M. Rodwell") == 1.0
    assert best_title_overlap("The Quran", "TheHolyQuranYusufAli.pdf") == 1.0
    assert best_title_overlap("The Quran", "The Meaning of the Glorious Qur'an") == 1.0
    assert best_title_overlap("Tao Te Ching", "daodejing-legge.pdf") == 1.0


def test_edition_kind_separates_text_from_tafsir_surah_and_parts():
    assert edition_kind(QURAN, "Tafsir Ibn Kathir Volume 1")["kind"] == "commentary"
    assert edition_kind(QURAN, "Surah Yasin with translation")["kind"] == "part"
    assert edition_kind(QURAN, "Holy Quran Juz 30")["kind"] == "part"
    assert edition_kind(QURAN, "The Holy Quran - Pickthall translation", 690)["kind"] == "complete"
    assert edition_kind(QURAN, "The Quran", 22)["kind"] == "part"
    # A request that names the commentary is not penalized for it.
    assert edition_kind({"title": "Tafsir Ibn Kathir"}, "Tafsir Ibn Kathir")["kind"] == "complete"


def test_translator_is_read_from_catalog_text():
    assert translator_from("The Meaning of the Glorious Koran, translated by Marmaduke Pickthall") == "Marmaduke Pickthall"


def test_full_translation_outranks_tafsir_and_single_surah():
    def candidate(title, href):
        return _initial_candidate({"title": title, "href": href, "body": "Internet Archive item"}, QURAN, "q", 3)

    full = candidate("The Koran — koran-rodwell.pdf", "https://archive.org/download/koranrodwell/koran-rodwell.pdf")
    tafsir = candidate("Tafsir Ibn Kathir — tafsir-vol1.pdf", "https://archive.org/download/tafsir/tafsir-vol1.pdf")
    surah = candidate("Surah Al-Kahf — kahf.pdf", "https://archive.org/download/kahf/kahf.pdf")
    assert "title missing from link" not in full["reasons"]  # "Koran" is the Quran
    assert full["score"] > tafsir["score"] + 10
    assert full["score"] > surah["score"] + 10
    assert tafsir["edition_kind"] == "commentary" and surah["edition_kind"] == "part"


def test_arabic_only_upload_ranks_below_english_translation_for_latin_request():
    english = {"url": "https://archive.org/download/a/quran-english.pdf", "title": "The Holy Quran", "viewable": True,
               "page_count": 680, "score": 70, "reasons": [], "languages": ["English", "Arabic"]}
    arabic = {"url": "https://archive.org/download/b/quran.pdf", "title": "Quran", "viewable": True,
              "page_count": 610, "score": 74, "reasons": [], "languages": ["Arabic"]}
    assess_edition(QURAN, english, None)
    assess_edition(QURAN, arabic, None)
    assert english["score"] > arabic["score"]
    assert arabic["language_note"] == "Arabic only"


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class _FakeClient:
    def __init__(self, records):
        self.records = records

    def get(self, url, **_):
        return _FakeResponse(self.records[url.rsplit("/", 1)[-1]])


def test_archive_lending_items_are_skipped_and_translators_kept():
    client = _FakeClient({
        "borrowed": {"metadata": {"access-restricted-item": "true", "title": "The Koran"},
                     "files": [{"name": "koran.pdf", "format": "Text PDF", "size": "9000000"}]},
        "pickthall": {"metadata": {"title": "The Meaning of the Glorious Koran", "creator": "Pickthall, Marmaduke",
                                   "language": "eng"},
                      "files": [{"name": "glorious.pdf", "format": "Text PDF", "size": "9000000"},
                                {"name": "glorious_bw.pdf", "format": "Text PDF", "size": "9000000"}]},
    })
    assert _archive_item_files(client, {"identifier": "borrowed"}, QURAN) == []
    files = _archive_item_files(client, {"identifier": "pickthall", "downloads": 5000}, QURAN)
    assert [row["href"].rsplit("/", 1)[-1] for row in files] == ["glorious.pdf"]
    assert files[0]["translator"] == "Pickthall, Marmaduke"
    assert files[0]["languages"] == ["English"]


def test_archive_query_searches_every_spelling_and_an_english_pass():
    query = reading_desk._archive_query(QURAN, english_only=True)
    assert '"koran"' in query and "\"qur'an\"" in query and "language:(eng" in query


def test_books_about_the_work_are_named_as_such():
    assert edition_kind(QURAN, "Jerusalem in the Quran")["kind"] == "about"
    assert edition_kind(QURAN, "The Quran - An Encyclopedia")["kind"] == "about"
    assert edition_kind(QURAN, "The Quran (English Translation)")["kind"] == "complete"
    assert edition_kind(QURAN, "Translation of the Meanings of the Noble Quran")["kind"] == "complete"


def test_bare_title_prefers_a_credited_edition_over_an_anonymous_bundle():
    from app.services.finder_identity import catalog_rank

    bare = {"title": "Quran", "author": ""}
    credited = catalog_rank(bare, "Holy Quran By Muhammad Marmaduke Pickthall Pdf", "Muhammad Marmaduke Pickthall", 41000)
    bundle = catalog_rank(bare, "Quran Translations", "tmtariq", 450000)
    about = catalog_rank(bare, "Tajweed Rules Of The Quran P 3", "", 54000)
    assert credited < bundle < about
