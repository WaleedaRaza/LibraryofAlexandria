"""The judgment: whether an Egyptian god bestows a seal on a list of ten, and which one.

A model reads the books and reports facts about them (check_reading). It never
picks a god. The rules below decide, so the same reading always gets the same
answer and a refusal can always say truthfully what was missing.

First the scale, after Book of the Dead 125 and heart spell 30B: the heart has
to balance against the feather, not outshine anyone. Then the gods, each of
whom looks for the one thing their own myths are about. If three or more want
the same list, Amun, the hidden one, takes it. Pure functions only.
"""

from __future__ import annotations

from collections import Counter

FIELDS = {"philosophy", "religion", "history", "politics", "economics", "law", "science", "mathematics", "medicine",
          "technology", "psychology", "society", "language", "literature", "poetry", "drama", "music", "art",
          "travel", "life_story"}
# Broad on purpose: Greece and Rome are one tradition here, so range has to be real.
TRADITIONS = {"ancient_near_east", "greek_roman", "western_european", "eastern_european", "north_american",
              "latin_american_caribbean", "arabic_persian_turkic", "jewish", "african", "south_asian", "east_asian",
              "southeast_asian_pacific", "indigenous_american"}
# Each mark is a fact about the book, not an opinion of it.
MARKS = {
    "making": "teaches how something is made, or is a maker's own account of the work",
    "death": "its central matter is death, grief, or a life remade after ruin",
    "wound": "its central matter is war, violence, plague or illness",
    "healing": "its central matter is medicine, recovery or repair",
    "joy": "its central matter is music, dance, love, play or laughter",
    "rule": "its central matter is who holds power and by what right",
    "heresy": "was banned, burned, tried or condemned, or its author punished for it",
}

MIN_REAL = 8          # books a catalogue can confirm
MIN_HEAVY = 6         # books of weight 2 or 3
MAX_ONE_AUTHOR = 3

GODS = {
    "thoth": ("Thoth", "scribe of the gods, reckoner of all knowledge"),
    "seshat": ("Seshat", "keeper of the library of the gods"),
    "ptah": ("Ptah", "maker of the world by heart and tongue, patron of craftsmen"),
    "isis": ("Isis", "who gathered what was scattered"),
    "osiris": ("Osiris", "who died and was remade"),
    "sekhmet": ("Sekhmet", "bringer of plague, patron of physicians"),
    "hathor": ("Hathor", "lady of music, love and joy"),
    "horus": ("Horus", "who contested the throne and won it"),
    "set": ("Set", "lord of disorder, who guards the sun's boat"),
    "amun": ("Amun", "the hidden one"),
}

REFUSALS = {
    "unknown": "Some of these books could not be found, and the scale only weighs what is there.",
    "heart": "Your heart was asked about {asked}, and its answer could have been about any book.",
    "light": "The pan was too light. More of the ten need to be books that ask something of you.",
    "one_voice": "One author fills too much of the pan.",
    "no_counterweight": "All ten lean the same way. The scale needs a book that argues with the others.",
    "unclaimed": "Your heart balanced against the feather, but no god stepped forward.",
}


def check_reading(raw: dict, size: int = 10) -> dict | None:
    """Keep only well-formed facts from the model; None when the reading is unusable."""
    if not isinstance(raw, dict) or not isinstance(raw.get("books"), list) or len(raw["books"]) != size:
        return None
    books = []
    for entry in raw["books"]:
        if not isinstance(entry, dict) or type(entry.get("weight")) is not int or not 0 <= entry["weight"] <= 3:
            return None
        lists = {key: entry.get(key) if isinstance(entry.get(key), list) else [] for key in ("fields", "marks")}
        sacred = entry.get("sacred") is True
        books.append({
            "fields": sorted({f for f in lists["fields"] if isinstance(f, str)} & FIELDS),
            "marks": sorted({m for m in lists["marks"] if isinstance(m, str)} & set(MARKS)),
            "tradition": entry["tradition"] if isinstance(entry.get("tradition"), str) and entry["tradition"] in TRADITIONS else "",
            "sacred": sacred,
            "weight": 3 if sacred else entry["weight"],  # scripture is never graded
        })

    def pairs(key):
        found = set()
        for pair in raw.get(key) if isinstance(raw.get(key), list) else []:
            if isinstance(pair, list) and len(pair) == 2 and all(type(i) is int and 0 <= i < size for i in pair) \
                    and pair[0] != pair[1]:
                found.add(tuple(pair))
        return sorted(found)

    return {"books": books, "answers": pairs("answers"), "opposes": pairs("opposes")}


def longest_line(answers: list[tuple[int, int]]) -> int:
    """Most books in one line of descent, where (a, b) means book a answers book b."""
    after: dict[int, list[int]] = {}
    for a, b in answers:
        after.setdefault(a, []).append(b)

    def walk(node: int, seen: frozenset) -> int:
        return 1 + max((walk(n, seen | {n}) for n in after.get(node, []) if n not in seen), default=0)

    return max((walk(node, frozenset({node})) for node in after), default=0)


def scale(items: list[dict], reading: dict, heart_true: bool) -> str | None:
    """The first thing that keeps the heart from balancing, or None when it balances."""
    if sum(item["status"] != "unverified" for item in items) < MIN_REAL:
        return "unknown"
    if not heart_true:
        return "heart"
    if sum(book["weight"] >= 2 for book in reading["books"]) < MIN_HEAVY:
        return "light"
    authors = Counter(item["author"].strip().casefold() for item, book in zip(items, reading["books"])
                      if item.get("author", "").strip() and not book["sacred"])
    if authors and max(authors.values()) > MAX_ONE_AUTHOR:
        return "one_voice"
    if not reading["opposes"]:
        return "no_counterweight"
    return None


def claims(reading: dict) -> dict[str, float]:
    """How strongly each god wants the list. 1.0 is exactly enough; below that they stay seated."""
    books = reading["books"]
    marks = Counter(mark for book in books for mark in book["marks"])
    fields = {field for book in books for field in book["fields"]}
    traditions = {book["tradition"] for book in books if book["tradition"]}
    numbers = fields & {"mathematics", "science"}
    words = fields & {"language", "literature", "poetry", "drama"}
    return {
        "thoth": len(fields) / 9 if numbers and words else 0.0,
        "seshat": longest_line(reading["answers"]) / 4,
        "ptah": marks["making"] / 4,
        "isis": len(traditions) / 5,
        "osiris": marks["death"] / 4,
        "sekhmet": min(marks["wound"] / 3, marks["healing"] / 2),
        "hathor": marks["joy"] / 4,
        "horus": marks["rule"] / 5,
        "set": marks["heresy"] / 5,
    }


def judge(items: list[dict], reading: dict, heart_true: bool, asked: str = "") -> dict:
    """The outcome: a god, or a true reason for the refusal and the god who came closest."""
    failed = scale(items, reading, heart_true)
    wanted = claims(reading)
    ranked = sorted(wanted, key=lambda god: -wanted[god])  # ties keep the order above
    standing = [god for god in ranked if wanted[god] >= 1]
    if failed or not standing:
        reason = failed or "unclaimed"
        return {"god": None, "reason": reason, "line": REFUSALS[reason].format(asked=asked or "one of them"),
                "nearest": ranked[0] if reason == "unclaimed" and wanted[ranked[0]] >= 0.5 else None}
    god = "amun" if len(standing) >= 3 else standing[0]
    return {"god": god, "reason": "chosen", "line": f"{GODS[god][0]}, {GODS[god][1]}, has chosen your ten.",
            "nearest": None}
