"""Who may open a book without an account.

The catalog carries no rights data of its own (every row says
``curated_free_source``), so "public domain" here is judged from the author.
The bar is death before 1931: such an author's texts are out of copyright both
in life-plus-70 countries and in the United States (published before 1931).
Orwell (d. 1950) is out of copyright in the UK and EU but not in the US, so he
does not pass. None of this covers a modern translation or a modern edition's
notes, which can still be under copyright. The setting is
``OPEN_READING``: ``off`` (members only), ``public_domain`` or ``all``.
"""

from __future__ import annotations

import re
import unicodedata

from ..config import settings

# Canonical author name (casefolded, punctuation squeezed) -> year of death.
# Only authors whose death year is beyond doubt; extend as the catalog is cleaned.
PUBLIC_DOMAIN_AUTHORS: dict[str, int] = {
    "adam smith": 1790,
    "alexis de tocqueville": 1859,
    "aristotle": -322,
    "baltasar gracian": 1658,
    "bram stoker": 1912,
    "dostoevsky": 1881,
    "epictetus": 135,
    "friedrich nietzsche": 1900,
    "fyodor dostoevsky": 1881,
    "fyodor dostoyevsky": 1881,
    "george eliot": 1880,
    "hegel": 1831,
    "herman melville": 1891,
    "homer": -700,
    "jane austen": 1817,
    "johannes de silentio": 1855,
    "john locke": 1704,
    "john milton": 1674,
    "john stuart mill": 1873,
    "kafka": 1924,
    "karl marx": 1883,
    "karl marx friedrich engels": 1895,
    "kierkegaard": 1855,
    "leo tolstoy": 1910,
    "locke": 1704,
    "machiavelli": 1527,
    "marcus aurelius": 180,
    "mary shelley": 1851,
    "melville": 1891,
    "niccolo machiavelli": 1527,
    "nietzsche": 1900,
    "plato": -348,
    "rousseau": 1778,
    "seneca": 65,
    "soren kierkegaard": 1855,
    "spinoza": 1677,
    "st augustine": 430,
    "sun tzu": -496,
    "thomas hobbes": 1679,
    "virgil": -19,
    "william james": 1910,
    "yamamoto tsunetomo": 1719,
    "zhuangzi": -286,
}

# Editions known to be modern translations or editions, so still under copyright
# even though the author passes. Matched against the casefolded title.
MODERN_EDITION_TITLES = (
    "bloom",                      # Allan Bloom's Republic (1968)
    "zhuangzi the complete writings",  # Brook Ziporyn (2020)
    "science of logic",           # di Giovanni translation (2010)
    "enhanced edition",
)

_MODES = {"off", "public_domain", "all"}
PUBLIC_DOMAIN_DEATH_BEFORE = 1931


def _author_key(author: str) -> str:
    folded = unicodedata.normalize("NFKD", (author or "").casefold())
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z]+", folded))


def open_reading_mode() -> str:
    mode = (settings.OPEN_READING or "off").strip().lower()
    return mode if mode in _MODES else "off"


def public_domain_text(book: dict) -> bool:
    """True when the book's original text is out of copyright (author died before 1931)."""
    title = (book.get("title") or "").casefold()
    if any(marker in title for marker in MODERN_EDITION_TITLES):
        return False
    died = PUBLIC_DOMAIN_AUTHORS.get(_author_key(book.get("author") or ""))
    return died is not None and died < PUBLIC_DOMAIN_DEATH_BEFORE


def open_to_guests(book: dict) -> bool:
    """Can a visitor without an account open this book in the reader?"""
    if book.get("submission_id") or book.get("availability") == "external_link":
        return False
    mode = open_reading_mode()
    if mode == "all":
        return True
    if mode == "public_domain":
        return public_domain_text(book)
    return False


def can_read(book: dict, user: dict | None) -> bool:
    return bool(user) or open_to_guests(book)
