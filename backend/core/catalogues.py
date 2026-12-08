"""Live availability from library catalogues that publicly permit machine access.

Only catalogues that expose these interfaces on purpose are used:
  * Koha's public REST API (/api/v1/public/...): the library has to enable anonymous public access, and
    returns live copy status (on loan, lost, withdrawn, reference only, which branch holds it).
  * Koha's OpenSearch/RSS results feed (opac-search.pl?format=rss), which the catalogue advertises for
    machine use, to find the record for a book. Used only where the library's search answers automated requests.
Requests identify the app (User-Agent with contact email), are cached, and run only for libraries within the
5-mile radius that belong to a configured catalogue. If anything is missing or fails, the answer is Unknown.

Checked 2026-12-09:
  * Strathmore University Library: public API on, OpenSearch feed on, no robots.txt restrictions. Fully automatic.
  * Kenya National Library Service: public API on, but catalogue search refuses all requests (HTTP 403, even from a
    normal browser), so records can't be looked up. Reported as Unknown, with that reason.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .services import SourceError, _cache_key, _get

# ---------- configuration ----------


@dataclass(frozen=True)
class Branch:
    codes: frozenset[str]              # Koha library_id values for this physical library
    label: str                         # human name, e.g. "Main Library"
    osm_ids: frozenset[str] = frozenset()   # OpenStreetMap features that are this library
    name_all: tuple[str, ...] = ()     # fallback: every word must appear in the OSM name (lower case)


@dataclass(frozen=True)
class KohaCatalogue:
    id: str
    name: str
    base_url: str
    search_allowed: bool
    search_note: str = ""
    branches: tuple[Branch, ...] = field(default_factory=tuple)

    @property
    def api_base(self) -> str:
        return settings.CATALOGUE_URL_OVERRIDES.get(self.id, self.base_url)

    def record_url(self, biblio_id: int) -> str:
        # Always the library's real public page, for people to open.
        return f"{self.base_url}/cgi-bin/koha/opac-detail.pl?biblionumber={biblio_id}"


CATALOGUES: tuple[KohaCatalogue, ...] = (
    KohaCatalogue(
        id="strathmore",
        name="Strathmore University Library",
        base_url="https://opac.library.strathmore.edu",
        search_allowed=True,
        branches=(
            Branch(codes=frozenset({"SUL"}), label="Strathmore University (Main Library)",
                   osm_ids=frozenset({"way/105267066"}), name_all=("strathmore", "library")),
        ),
    ),
    KohaCatalogue(
        id="knls",
        name="Kenya National Library Service",
        base_url="http://librarycatalog.knls.ac.ke:8011",
        search_allowed=False,
        search_note="KNLS's online catalogue is public, but its search currently refuses requests, "
                    "so this book can't be looked up there automatically.",
        branches=(
            Branch(codes=frozenset({"BBL"}), label="Buru Buru Library",
                   osm_ids=frozenset({"node/5616466749"}), name_all=("national library", "buru")),
            Branch(codes=frozenset({"NLK"}), label="National Library of Kenya",
                   osm_ids=frozenset({"way/1556854660"}), name_all=("national library", "head")),
        ),
    ),
)

ITEMS_TTL = 5 * 60          # live copy status: re-check every 5 minutes at most
SEARCH_TTL = 6 * 60 * 60    # which records exist rarely changes
WORK_TTL = 24 * 60 * 60

# ---------- helpers ----------


def match_catalogue(library: dict) -> tuple[KohaCatalogue, Branch] | None:
    name = (library.get("name") or "").lower()
    for cat in CATALOGUES:
        for branch in cat.branches:
            if library.get("osm_id") in branch.osm_ids:
                return cat, branch
    for cat in CATALOGUES:
        for branch in cat.branches:
            if branch.name_all and all(word in name for word in branch.name_all):
                return cat, branch
    return None


def isbn13(raw: str) -> str | None:
    digits = re.sub(r"[^0-9Xx]", "", raw or "").upper()
    if len(digits) == 13 and digits.isdigit():
        return digits
    if len(digits) == 10:
        core = "978" + digits[:9]
        total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(core))
        return core + str((10 - total % 10) % 10)
    return None


def norm_title(t: str) -> str:
    t = html.unescape(t or "").lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _get_text(source: str, url: str, params: dict) -> str:
    headers = {"User-Agent": settings.USER_AGENT, "Accept": "application/rss+xml, application/xml;q=0.9"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=settings.HTTP_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        raise SourceError(source, f"could not connect ({exc.__class__.__name__})")
    if resp.status_code != 200:
        raise SourceError(source, f"HTTP {resp.status_code}")
    return resp.text


# ---------- data fetching (all cached) ----------


def open_library_work(book_key: str) -> dict:
    """Title, authors and every ISBN Open Library lists for the work (used to match catalogue records)."""
    key = _cache_key("olwork", book_key)
    work = cache.get(key)
    if work is None:
        data = _get("Open Library", settings.OPEN_LIBRARY_SEARCH_URL,
                    {"q": f"key:{book_key}", "fields": "key,title,author_name,isbn", "limit": 1})
        doc = (data.get("docs") or [{}])[0]
        work = {
            "title": doc.get("title") or "",
            "authors": doc.get("author_name") or [],
            "isbns": sorted({i for i in (isbn13(x) for x in doc.get("isbn") or []) if i}),
        }
        cache.set(key, work, WORK_TTL)
    return work


DC = "{http://purl.org/dc/elements/1.1/}"


def search_records(cat: KohaCatalogue, title: str) -> list[dict]:
    key = _cache_key("kohasearch", cat.id, norm_title(title))
    records = cache.get(key)
    if records is None:
        text = _get_text(cat.name, f"{cat.api_base}/cgi-bin/koha/opac-search.pl",
                         {"idx": "ti", "q": title, "format": "rss", "count": 40})
        try:
            root = ET.fromstring(text.encode())
        except ET.ParseError:
            raise SourceError(cat.name, "search feed was not valid XML")
        records = []
        for item in root.iter("item"):
            link = (item.findtext("link") or "").strip()
            m = re.search(r"biblionumber=(\d+)", link)
            if not m:
                continue
            ident = item.findtext(f"{DC}identifier") or ""
            desc = re.sub(r"<[^>]+>", " ", html.unescape(item.findtext("description") or ""))
            author = re.search(r"By ([^.]+)", desc)
            records.append({
                "biblio_id": int(m.group(1)),
                "title": (item.findtext("title") or "").strip().rstrip("/").strip(),
                "isbns": [i for i in (isbn13(x) for x in re.split(r"[|,;]", ident.replace("ISBN:", ""))) if i],
                "author": author.group(1).strip() if author else "",
            })
        cache.set(key, records, SEARCH_TTL)
    return records


def record_items(cat: KohaCatalogue, biblio_id: int) -> list[dict]:
    key = _cache_key("kohaitems", cat.id, biblio_id)
    items = cache.get(key)
    if items is None:
        try:
            items = _get(cat.name, f"{cat.api_base}/api/v1/public/biblios/{biblio_id}/items", {})
        except SourceError as exc:
            if "HTTP 404" in exc.detail:   # record has no items / was removed
                items = []
            else:
                raise
        if not isinstance(items, list):
            raise SourceError(cat.name, "unexpected items response")
        cache.set(key, items, ITEMS_TTL)
    return items


def matching_records(records: list[dict], work: dict) -> list[dict]:
    want_title = norm_title(work["title"])
    surnames = {a.split()[-1].lower() for a in work["authors"] if a.split()}
    isbns = set(work["isbns"])
    out = []
    for r in records:
        if isbns & set(r["isbns"]):
            out.append(r)
        elif norm_title(r["title"]) == want_title and (
            not r["author"] or any(s in r["author"].lower() for s in surnames)
        ):
            out.append(r)
    return out


def classify(item: dict) -> str | None:
    if item.get("lost_status") or item.get("withdrawn"):
        return None  # not part of the collection any more
    if item.get("checked_out_date"):
        return "on_loan"
    if item.get("damaged_status"):
        return "unavailable"
    if item.get("effective_not_for_loan_status") or item.get("not_for_loan_status") or item.get("restricted_status"):
        return "reference"
    return "available"


# ---------- public entry point ----------


def check_availability(library: dict, book_key: str) -> dict | None:
    """None if the library isn't covered by a configured catalogue; otherwise an availability dict."""
    match = match_catalogue(library)
    if not match or not book_key:
        return None
    cat, branch = match
    base = {"source": None, "catalogue_name": cat.name, "catalogue_url": cat.base_url, "checked_at": timezone.now()}

    if not cat.search_allowed:
        return {**base, "status": "Unknown", "basis": cat.search_note}

    try:
        work = open_library_work(book_key)
        records = matching_records(search_records(cat, work["title"]), work)[:8]
        if not records:
            return {**base, "status": "Unknown",
                    "basis": f"No matching record found in {cat.name}'s online catalogue."}
        with ThreadPoolExecutor(max_workers=4) as pool:
            per_record = list(pool.map(lambda r: (r, record_items(cat, r["biblio_id"])), records))
    except SourceError:
        return {**base, "status": "Unknown", "basis": f"{cat.name}'s catalogue didn't respond, so availability is unknown."}

    counts = {"available": 0, "on_loan": 0, "reference": 0, "unavailable": 0}
    elsewhere = 0
    best_record = None
    for record, items in per_record:
        for it in items:
            state = classify(it)
            if state is None:
                continue
            if (it.get("holding_library_id") or it.get("home_library_id")) in branch.codes:
                counts[state] += 1
                if state == "available" and best_record is None:
                    best_record = record
            else:
                elsewhere += 1
    held = sum(counts.values())
    record = best_record or per_record[0][0]
    result = {**base, "source": "catalogue", "record_url": cat.record_url(record["biblio_id"]),
              "copies": {**counts, "total": held}}

    if counts["available"]:
        copies = "copy is" if counts["available"] == 1 else "copies are"
        return {**result, "status": "Available",
                "basis": f"{counts['available']} of {held} {copies} on the shelf, per {cat.name}'s live catalogue."}
    if counts["on_loan"]:
        return {**result, "status": "Unavailable",
                "basis": f"All {held} {'copy is' if held == 1 else 'copies are'} on loan right now, per {cat.name}'s live catalogue."}
    if counts["reference"]:
        return {**result, "status": "Unavailable",
                "basis": f"Reference copy only (can be read in the library, not borrowed), per {cat.name}'s catalogue."}
    if held:
        return {**result, "status": "Unavailable", "basis": f"The copy here is currently unavailable, per {cat.name}'s catalogue."}
    if elsewhere:
        return {**result, "status": "Unavailable",
                "basis": f"{cat.name} holds this book at its other branches, not at this one."}
    return {**base, "status": "Unknown", "basis": f"{cat.name}'s catalogue lists the book but no lendable copies."}
