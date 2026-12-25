"""Build a JPEG cover for every PDF in the catalog.

The app serves library/covers/{book_id}.jpg straight from disk when the file
exists; without it, a catalog card falls back to a drawn placeholder. The
covers are committed, so they ship inside the container and need no storage
call. For each book, in order:

1. the PDF's own first page, when it looks like a cover (colour or a large
   inked area; a plain title page or a page of text does not count);
2. otherwise the Open Library cover for the best matching work, accepted only
   when its title agrees with ours;
3. otherwise no file, and the app draws its placeholder.

library/covers/sources.json records where each cover came from.

    python admin/build_covers.py                 # render missing covers
    python admin/build_covers.py --force ID ...  # re-render specific books
    python admin/build_covers.py --fetch-images  # download Open Library covers
                                                 # that could not be fetched before

PDFs are read from LOCAL_PDF_ROOT when the file is there, otherwise downloaded
from the public bucket (GCS_LIBRARY_BUCKET, default libxndr-library).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import pymupdf
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CATALOG = ROOT / "library" / "catalog.json"
COVERS = ROOT / "library" / "covers"
WIDTH = 480          # cards show covers at ~240 css px; 2x for sharp screens
MAX_HEIGHT = 760     # long scroll-shaped first pages get cropped from the top
QUALITY = 78
PAGES_TO_TRY = 4     # skip blank fly-leaves and scanner white pages
SOURCES = COVERS / "sources.json"
USER_AGENT = "LibXNDR cover builder (https://libxndr.com)"
_ol_lock = threading.Lock()
_ol_last = [0.0]


def _pdf_bytes(book: dict) -> bytes:
    local_root = os.getenv("LOCAL_PDF_ROOT")
    if local_root:
        candidate = Path(local_root) / book["source_filename"]
        if candidate.is_file():
            return candidate.read_bytes()
    bucket = os.getenv("GCS_LIBRARY_BUCKET", "libxndr-library")
    url = f"https://storage.googleapis.com/{bucket}/{quote(book['asset_key'], safe='/')}"
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def _ink_and_colour(image: Image.Image) -> tuple[float, float]:
    small = image.convert("RGB").resize((60, 90))
    hsv = small.convert("HSV")
    pixels = list(zip(small.getdata(), hsv.getdata()))
    ink = sum(1 for (r, g, b), _ in pixels if (r + g + b) / 3 < 185) / len(pixels)
    colour = sum(1 for _, (_h, s, v) in pixels if s > 60 and v > 50) / len(pixels)
    return ink, colour


def _is_blank(image: Image.Image) -> bool:
    return ImageStat.Stat(image.convert("L").resize((64, 96))).stddev[0] < 6


def looks_like_cover(image: Image.Image) -> bool:
    ink, colour = _ink_and_colour(image)
    return colour > 0.04 or ink > 0.35


def _jpeg(image: Image.Image) -> bytes:
    image = image.convert("RGB")
    if image.width > WIDTH:
        image = image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.LANCZOS)
    if image.height > MAX_HEIGHT:
        image = image.crop((0, 0, image.width, MAX_HEIGHT))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=QUALITY, progressive=True)
    return out.getvalue()


def first_page(data: bytes) -> Image.Image | None:
    """The first page that is not blank, rendered WIDTH pixels wide."""
    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        for index in range(min(PAGES_TO_TRY, document.page_count)):
            page = document[index]
            zoom = WIDTH / max(page.rect.width, 1)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            if not _is_blank(image):
                return image
        return None
    finally:
        document.close()


_STOP = {"the", "a", "an", "of", "and", "in", "on", "to", "for", "vol", "volume", "edition", "pdf"}


def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()
    return {w for w in re.findall(r"[a-z0-9]+", plain) if w not in _STOP and len(w) > 1}


def _open_library_get(url: str, timeout: int = 30, attempts: int = 4) -> bytes:
    with _ol_lock:  # Open Library asks clients to stay near one request a second
        wait = _ol_last[0] + 1.0 - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _ol_last[0] = time.monotonic()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(5 * (attempt + 1))  # Open Library drops connections under load
    raise AssertionError("unreachable")


def open_library_cover_id(title: str, author: str) -> int | None:
    """The cover id of the Open Library work whose title agrees with ours."""
    ours = _words(title)
    if not ours:
        return None
    searches = []
    if author and author.casefold() != "unknown":
        searches.append(({"title": title, "author": author}, 0.5))
    # Catalog authors are often wrong (file-name metadata), so also try the
    # title alone, but then demand that the titles match almost word for word.
    searches.append(({"title": title}, 0.75))
    for params, need_ours in searches:
        # Most-published works first: relevance order puts anthologies and
        # companions ahead of the book itself.
        query = urllib.parse.urlencode({**params, "limit": "20", "sort": "editions", "fields": "title,cover_i"})
        docs = json.loads(_open_library_get("https://openlibrary.org/search.json?" + query))["docs"]
        for doc in docs:
            theirs = _words(doc.get("title", ""))
            if not doc.get("cover_i") or not theirs:
                continue
            shared = len(ours & theirs)
            if shared / len(theirs) >= 0.75 and shared / len(ours) >= need_ours:
                return int(doc["cover_i"])
    return None


def open_library_image(cover_id: int) -> Image.Image | None:
    """Download the cover. Open Library serves many from archive.org hosts; if
    those are unreachable here the app redirects browsers to Open Library."""
    try:
        data = _open_library_get(f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg?default=false", 60, attempts=1)
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception:
        return None
    return image if image.width >= 120 else None


_sources_lock = threading.Lock()


def _save_sources(sources: dict) -> None:
    with _sources_lock:
        tmp = SOURCES.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(sorted(sources.items())), indent=1) + "\n", encoding="utf-8")
        tmp.replace(SOURCES)


def build(book: dict, force: bool, sources: dict, fetch_images: bool = False) -> tuple[str, str]:
    from app.services.catalog_normalization import canonicalize_book

    target = COVERS / f"{book['id']}.jpg"
    known = sources.get(book["id"])
    if known and not force:
        # An Open Library cover recorded without its image: try the download again.
        if fetch_images and known.startswith("openlibrary:") and not target.exists():
            image = open_library_image(int(known.split(":")[1]))
            if image is not None:
                _write(target, _jpeg(image))
                return book["id"], f"{known} downloaded"
        return book["id"], "kept"
    try:
        page = first_page(_pdf_bytes(book))
        jpeg = None
        if page is not None and looks_like_cover(page):
            jpeg, source = _jpeg(page), "pdf"
        else:
            clean = canonicalize_book(book)
            cover_id = open_library_cover_id(clean.get("title", ""), clean.get("author", ""))
            source = f"openlibrary:{cover_id}" if cover_id else "none"
            image = open_library_image(cover_id) if cover_id else None
            jpeg = _jpeg(image) if image is not None else None
    except Exception as exc:  # one bad PDF must not stop the batch
        return book["id"], f"failed: {type(exc).__name__}: {exc}"
    if jpeg is None:
        target.unlink(missing_ok=True)
    else:
        _write(target, jpeg)
    with _sources_lock:
        sources[book["id"]] = source
    _save_sources(sources)
    return book["id"], source if jpeg or source == "none" else f"{source} (image not downloaded)"


def _write(target: Path, jpeg: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=COVERS, delete=False, suffix=".tmp") as handle:
        handle.write(jpeg)
    Path(handle.name).replace(target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ids", nargs="*", help="only these book ids")
    parser.add_argument("--force", action="store_true", help="re-render covers that already exist")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--fetch-images", action="store_true",
                        help="download Open Library covers recorded earlier without their image")
    args = parser.parse_args()

    books = [b for b in json.loads(CATALOG.read_text(encoding="utf-8"))["books"] if b.get("asset_key")]
    if args.ids:
        wanted = set(args.ids)
        books = [b for b in books if b["id"] in wanted]
    COVERS.mkdir(parents=True, exist_ok=True)
    sources = json.loads(SOURCES.read_text(encoding="utf-8")) if SOURCES.exists() else {}

    failed = 0
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for done, (book_id, status) in enumerate(pool.map(lambda b: build(b, args.force, sources, args.fetch_images), books), 1):
                if status.startswith("failed"):
                    failed += 1
                if status != "kept":
                    print(f"[{done}/{len(books)}] {book_id}: {status}", flush=True)
    finally:
        _save_sources(sources)
    counts: dict[str, int] = {}
    for source in sources.values():
        counts[source.split(":")[0]] = counts.get(source.split(":")[0], 0) + 1
    print(f"sources: {counts}; {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
