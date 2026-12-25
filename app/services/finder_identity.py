"""Title identity for the source finder: spelling variants, token folding, edition kinds.

The finder used to compare raw ASCII tokens, so "Qur'an" never matched "Quran",
"Koran" was a different book, and an archive file named TheHolyQuranYusufAli.pdf
looked like it had no title at all. This module makes those comparisons
spelling-tolerant and says what kind of edition a result is (complete text,
part, commentary, summary), so a reader can tell a full translation from a
tafsir or a single surah without opening every PDF.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Works that are routinely spelled, transliterated or titled in several ways.
# Each group is one work; any phrase in it found in a request expands to all the
# others. Phrases are compared folded, but kept as written so catalog queries can
# use the spelling a cataloguer would have typed ("Qur'an").
VARIANT_GROUPS: tuple[tuple[str, ...], ...] = (
    ("quran", "qur'an", "koran", "holy quran", "noble quran", "al-qur'an", "alquran", "glorious quran"),
    ("bhagavad gita", "bhagavadgita", "bhagavad-gita", "song celestial"),
    ("tao te ching", "daodejing", "dao de jing", "tao teh king", "tao teh ching"),
    ("i ching", "yijing", "book of changes"),
    ("analects", "lunyu", "analects of confucius"),
    ("zhuangzi", "chuang tzu", "chuang tse"),
    ("art of war", "sunzi bingfa", "sun tzu on the art of war"),
    ("upanishads", "upanisads", "upanishad"),
    ("dhammapada", "dhamapada"),
    ("mahabharata", "mahabharatha"),
    ("ramayana", "ramayan"),
    ("epic of gilgamesh", "gilgamesh"),
    ("tanakh", "hebrew bible", "jewish bible"),
    ("holy bible", "king james bible", "king james version"),
    ("guru granth sahib", "adi granth", "sri guru granth sahib"),
    ("zend avesta", "avesta"),
    ("egyptian book of the dead", "book of the dead", "papyrus of ani"),
    ("thousand and one nights", "one thousand and one nights", "arabian nights", "1001 nights"),
    ("rubaiyat of omar khayyam", "rubaiyat"),
    ("masnavi", "mathnawi", "masnavi i manavi"),
    ("divine comedy", "divina commedia"),
    ("popol vuh", "popol wuj"),
    ("hadith of bukhari", "sahih bukhari", "sahih al bukhari"),
)

# Phrases that mean a result is not the complete work itself. Matched as whole
# words on folded text; ignored when the request asks for that phrase.
COMMENTARY_TERMS = (
    "tafsir", "tafseer", "tafsiir", "commentary", "commentaries", "exegesis", "explanation of",
    "notes on", "companion to", "introduction to", "a guide to", "readers guide", "critical essays",
    "interpretation of", "lectures on", "sharh",
)
PART_TERMS = (
    "surah", "sura", "surat", "juz", "juzz", "para", "parah", "selections", "selected", "extracts",
    "excerpts", "abridged", "chapter", "chapters", "verses from",
)
PART_PATTERNS = (
    r"\b(?:vol|volume|part|tome|band|book)\s*(?:[0-9]+|[ivx]+)\b",
    r"\b(?:juz|para|parah|part)\s*(?:[0-9]+)\b",
    r"\b[0-9]+\s*of\s*[0-9]+\b",
)
SUMMARY_TERMS = ("summary", "study guide", "cliffsnotes", "sparknotes", "book notes", "quiz")
# A book about the work rather than the work: reference aids, scholarship, primers.
ABOUT_TERMS = (
    "concordance", "bibliography", "dictionary", "vocabulary", "grammar", "lexicon", "index to", "rules of",
    "tajweed rules", "origins of", "in context", "reading of", "through the", "history of", "studies in",
    "investigations", "learn", "learning", "teaching", "how to read", "reader for", "handbook",
    "science", "sciences", "guide to", "and modern", "approach to", "secrets of", "miracles of", "stories of",
    "encyclopedia", "encyclopaedia", "companion", "themes",
)
COLLECTION_PATTERNS = (
    r"\b(?:all|many|[0-9]+)\s+languages\b", r"\bin about [0-9]+ languages\b", r"\blanguages? of the world\b", r"\bcollection of\b",
)
# Words a catalog title can carry around the work's name without changing what it is.
NEUTRAL_TITLE_WORDS = {
    "the", "a", "an", "of", "in", "and", "with", "by", "to", "into", "from", "pdf", "ebook", "book", "text",
    "translation", "translated", "translations", "english", "meaning", "meanings", "interpretation", "version",
    "complete", "full", "edition", "new", "revised", "holy", "noble", "glorious", "sacred", "al", "rendered",
    "original", "transliteration", "translit", "parallel", "bilingual", "arabic", "s", "its", "verse",
}

ARTICLES = ("the ", "a ", "an ", "al ", "el ")

LANGUAGE_NAMES = {
    "eng": "English", "english": "English", "ara": "Arabic", "arabic": "Arabic", "urd": "Urdu", "urdu": "Urdu",
    "fre": "French", "fra": "French", "french": "French", "ger": "German", "deu": "German", "german": "German",
    "spa": "Spanish", "spanish": "Spanish", "per": "Persian", "fas": "Persian", "persian": "Persian",
    "tur": "Turkish", "turkish": "Turkish", "ind": "Indonesian", "may": "Malay", "msa": "Malay",
    "hin": "Hindi", "hindi": "Hindi", "ben": "Bengali", "bengali": "Bengali", "san": "Sanskrit", "sanskrit": "Sanskrit",
    "chi": "Chinese", "zho": "Chinese", "chinese": "Chinese", "lat": "Latin", "latin": "Latin",
    "grc": "Ancient Greek", "gre": "Greek", "ell": "Greek", "greek": "Greek", "heb": "Hebrew", "hebrew": "Hebrew",
    "ita": "Italian", "italian": "Italian", "rus": "Russian", "russian": "Russian", "por": "Portuguese",
    "portuguese": "Portuguese", "portugues": "Portuguese", "tam": "Tamil", "tamil": "Tamil", "tel": "Telugu", "telugu": "Telugu",
    "malayalam": "Malayalam", "gujarati": "Gujarati", "punjabi": "Punjabi", "pashto": "Pashto", "sindhi": "Sindhi",
    "kurdish": "Kurdish", "somali": "Somali", "swahili": "Swahili", "hausa": "Hausa", "bosnian": "Bosnian",
    "albanian": "Albanian", "japanese": "Japanese", "korean": "Korean", "thai": "Thai", "vietnamese": "Vietnamese",
    "dutch": "Dutch", "polish": "Polish", "indonesian": "Indonesian", "malay": "Malay", "bangla": "Bengali",
    "farsi": "Persian", "kannada": "Kannada", "marathi": "Marathi", "uzbek": "Uzbek", "azeri": "Azerbaijani",
}


def fold(text: str) -> str:
    """Lowercase, strip diacritics and apostrophes, split camelCase and file separators.

    "Qur'ān" -> "quran"; "TheHolyQuran_YusufAli.pdf" -> "the holy quran yusuf ali pdf".
    """
    if not text:
        return ""
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z]{2})(?=[0-9])|(?<=[0-9])(?=[A-Za-z]{2})", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    # Apostrophes, ayn/hamza marks and similar join the word they sit in.
    text = re.sub(r"[\u0027\u2018\u2019\u02bc\u02be\u02bf\u02b9\u02bb\u00b4\u0060]", "", text)
    text = text.casefold()
    text = re.sub(r"[^0-9a-z\u0600-\u06ff\u0590-\u05ff\u0900-\u097f\u4e00-\u9fff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> list[str]:
    return fold(text).split()


def _strip_article(phrase: str) -> str:
    for article in ARTICLES:
        if phrase.startswith(article) and len(phrase) > len(article) + 2:
            return phrase[len(article):]
    return phrase


def _matched_group(folded_title: str) -> tuple[str, tuple[str, ...]] | None:
    padded = f" {folded_title} "
    best: tuple[str, tuple[str, ...]] | None = None
    for group in VARIANT_GROUPS:
        for phrase in group:
            folded = fold(phrase)
            if f" {folded} " in padded and (best is None or len(folded) > len(best[0])):
                best = (folded, group)
    return best


def title_variants(title: str) -> list[str]:
    """The request plus known spellings of the same work, folded, most faithful first."""
    folded = fold(title)
    variants: list[str] = []

    def add(value: str) -> None:
        value = re.sub(r"\s+", " ", value).strip()
        if value and value not in variants:
            variants.append(value)

    add(folded)
    add(_strip_article(folded))
    matched = _matched_group(folded)
    if matched:
        phrase, group = matched
        padded = f" {folded} "
        for other in group:
            add(_strip_article(padded.replace(f" {phrase} ", f" {fold(other)} ").strip()))
    return variants[:12]


def search_phrases(title: str) -> list[str]:
    """Phrases for a catalog or web query: the request as typed, then its other spellings.

    When the request is the work's name itself ("The Quran"), the group's spellings are
    used as written, apostrophes included, since that is how catalogs store them.
    """
    title = re.sub(r"[\"()]", " ", title).strip()
    title = re.sub(r"\s+", " ", title)
    phrases: list[str] = [title]
    def key(value: str) -> str:
        return re.sub(r"[\s-]+", "", _strip_article(value.casefold()))

    seen = {key(title)}
    folded = fold(title)
    matched = _matched_group(folded)
    if matched:
        phrase, group = matched
        whole = _strip_article(folded) == phrase or folded == phrase
        candidates = list(group) if whole else [
            _strip_article(f" {folded} ".replace(f" {phrase} ", f" {fold(other)} ").strip()) for other in group
        ]
        for candidate in candidates:
            if key(candidate) not in seen:
                seen.add(key(candidate))
                phrases.append(candidate.strip())
    return phrases[:7]


def token_overlap(needle: str, haystack: str) -> float:
    """Share of the needle's meaningful words found in the haystack.

    A word also counts when it sits inside a run-together filename token
    ("quran" in "theholyquranyusufali"), which archive uploads use constantly.
    """
    wanted = {token for token in tokens(needle) if len(token) > 2}
    if not wanted:
        return 0.0
    folded = fold(haystack)
    present = set(folded.split())
    squashed = folded.replace(" ", "")
    found = sum(1 for token in wanted if token in present or (len(token) >= 4 and token in squashed))
    return found / len(wanted)


def best_title_overlap(title: str, haystack: str) -> float:
    return max((token_overlap(variant, haystack) for variant in title_variants(title)), default=0.0)


def _has_phrase(folded: str, phrase: str) -> bool:
    return f" {phrase} " in f" {folded} "


def edition_kind(book: dict[str, str], text: str, page_count: int | None = None) -> dict[str, Any]:
    """Classify what a result most likely is, from its title, filename and length.

    Returns kind (complete | part | commentary | summary), a reader-facing label,
    a score adjustment, and the phrase that triggered it.
    """
    asked = fold(book.get("title", ""))
    folded = fold(text)
    for term in SUMMARY_TERMS:
        if _has_phrase(folded, term) and not _has_phrase(asked, term):
            return {"kind": "summary", "label": "summary or study guide", "adjust": -30, "evidence": term}
    for pattern in COLLECTION_PATTERNS:
        match = re.search(pattern, folded)
        if match and not re.search(pattern, asked):
            return {"kind": "collection", "label": "a collection, not one edition", "adjust": -22, "evidence": match.group(0)}
    for variant in title_variants(book.get("title", "")):
        work = _strip_article(variant)
        # "Jerusalem in the Quran", "Science and the Bible": the work is the topic, not the book.
        match = re.search(rf"\b(?:in|on|about|and|versus|vs) (?:the )?{re.escape(work)}\b", folded)
        if work and match and not re.search(rf"\b(?:in|on|about|and|versus|vs) (?:the )?{re.escape(work)}\b", asked):
            return {"kind": "about", "label": "a book about it, not the text", "adjust": -24, "evidence": match.group(0)}
    for term in ABOUT_TERMS:
        if _has_phrase(folded, term) and not _has_phrase(asked, term):
            return {"kind": "about", "label": "a book about it, not the text", "adjust": -24, "evidence": term}
    for term in COMMENTARY_TERMS:
        if _has_phrase(folded, term) and not _has_phrase(asked, term):
            return {"kind": "commentary", "label": "commentary, not the text alone", "adjust": -18, "evidence": term}
    for term in PART_TERMS:
        if _has_phrase(folded, term) and not _has_phrase(asked, term):
            return {"kind": "part", "label": "part of the work", "adjust": -16, "evidence": term}
    for pattern in PART_PATTERNS:
        match = re.search(pattern, folded)
        if match and not re.search(pattern, asked):
            return {"kind": "part", "label": "one volume or part", "adjust": -12, "evidence": match.group(0)}
    if page_count and page_count < 40:
        return {"kind": "part", "label": "too short to be the whole work", "adjust": -10, "evidence": f"{page_count} pages"}
    return {"kind": "complete", "label": "", "adjust": 0, "evidence": ""}


def named_languages(text: str) -> list[str]:
    """Languages a title names outright ("... in Urdu", "Tamil.pdf", "Terjemah")."""
    folded = f" {fold(text)} "
    names: list[str] = []
    for word, name in LANGUAGE_NAMES.items():
        if len(word) > 3 and f" {word} " in folded and name not in names:
            names.append(name)
    for word, name in (("terjemah", "Indonesian"), ("terjemahan", "Indonesian"), ("lengkap", "Indonesian"),
                       ("tarjuma", "Urdu"), ("tarjama", "Urdu"), ("jilid", "Indonesian")):
        if f" {word} " in folded and name not in names:
            names.append(name)
    return names


def catalog_rank(book: dict[str, str], item_title: str, creator: str, downloads: int) -> tuple:
    """Sort key for catalog items before any file is fetched: the edition itself first.

    An item whose title is the work's name plus neutral words ("The Holy Qur'an,
    translated by ...") beats a popular upload whose title is about something else
    ("Tajweed Rules of the Quran", "Holy Quran Books in all Languages").
    """
    kind = edition_kind(book, item_title)
    wanted = request_language(book)
    named = named_languages(item_title)
    foreign = bool(named) and wanted not in named
    request_tokens = set()
    for variant in title_variants(book.get("title", "")):
        request_tokens.update(variant.split())
    creator_tokens = set(tokens(creator)) | set(tokens(book.get("author", "")))
    leftover = [token for token in tokens(item_title)
                if token not in request_tokens and token not in NEUTRAL_TITLE_WORDS and token not in creator_tokens
                and not token.isdigit() and len(token) > 1]
    matched = best_title_overlap(book.get("title", ""), item_title) >= 0.75
    kind_order = {"complete": 0, "part": 2, "commentary": 2, "about": 3, "collection": 3, "summary": 4}[kind["kind"]]
    # A named translator or editor marks a real edition ("... by Pickthall"); anonymous
    # uploads called "Quran English" or "Quran Translations" are often bundles.
    credited = bool(translator_from(item_title)) or plausible_person(creator.split(";")[0])
    return (not matched, kind_order, foreign, min(len(leftover), 6) > 1, not credited, min(len(leftover), 6), -downloads)


def plausible_person(creator: str) -> bool:
    """Catalog creators are often uploader handles ("tmtariq", "free_islamic_books")."""
    creator = creator.strip()
    if not creator or re.search(r"[@_]|www\.|\.com|\d{3,}|^none$", creator, flags=re.IGNORECASE):
        return False
    words = re.findall(r"[^\W\d_]{2,}", creator)
    return len(words) >= 2 and len(creator) <= 80


def language_names(raw: Any) -> list[str]:
    values = raw if isinstance(raw, list) else re.split(r"[;,/]", str(raw or ""))
    names: list[str] = []
    for value in values:
        name = LANGUAGE_NAMES.get(str(value).strip().casefold())
        if name and name not in names:
            names.append(name)
    return names


def request_language(book: dict[str, str]) -> str:
    """A Latin-script request is taken as a request for an English-readable edition."""
    title = book.get("title", "")
    if re.search(r"[\u0600-\u06ff]", title):
        return "Arabic"
    if re.search(r"[\u0590-\u05ff]", title):
        return "Hebrew"
    if re.search(r"[\u4e00-\u9fff]", title):
        return "Chinese"
    if re.search(r"[\u0900-\u097f]", title):
        return "Hindi"
    return "English"


def translator_from(*texts: str) -> str:
    """Pull a translator's name out of catalog text like 'translated by M. Pickthall'."""
    for text in texts:
        if not text:
            continue
        match = re.search(r"(?:translated|translation|trans\.|tr\.|rendered into english)\s+(?:by|from[^,;]*?by)\s+([A-Z][\w.'\- ]{2,60}?)(?:[,;(\[]|\s+-|\s+pdf\b|$)", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" .")
        match = re.search(r"\bby\s+((?:[A-Z][\w.'\-]+\s?){2,5}?)(?:\s+pdf\b|[,;(\[]|\s+-|$)", text)
        if match:
            return match.group(1).strip(" .")
    return ""
