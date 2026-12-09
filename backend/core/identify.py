"""Identify a book from the text read off its cover.

OCR on a cover gives several lines (title, author, publisher, quotes, award banners) and no reliable
way to know which one is the title: authors are often printed larger, titles are often split across
lines, and OCR drops or swaps letters. So instead of guessing a title, we:

1. drop lines that are almost certainly not the title or author (quotes, "bestseller", publishers);
2. search Open Library with a few combinations of the remaining lines, in parallel;
3. score every returned work by how much of its title, and its author's surname, appear anywhere
   in the cover text (with one-letter OCR slips tolerated);
4. return the best matches with a confidence, for the reader to confirm.

Nothing here is invented: every candidate is an Open Library record.
"""
import math
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from . import services

MAX_LINES = 12
MAX_QUERIES = 6

NOISE = re.compile(
    r"\b(best[- ]?sell\w*|winner|won|prize|award\w*|shortlist\w*|longlist\w*|a novel|novel by|the classic|classics?"
    r"|author of|from the|now a major|motion picture|series|edition|introduction|foreword|translated|copies sold"
    r"|penguin|heinemann|vintage|anchor|harper\w*|faber|bloomsbury|random house|picador|knopf|doubleday|scribner"
    r"|new york times|washington post|the guardian|sunday times|financial times|the observer|the independent|telegraph"
    r"|magazine|book review|stunning|remarkable|brilliant|masterpiece"
    r"|debut|powerful|gripping|unforgettable|extraordinary)\b",
    re.I,
)
STOP = {"the", "a", "an", "of", "and", "in", "on", "to", "for", "at", "by", "with", "from", "or"}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def tokens(text: str) -> list[str]:
    # Apostrophes vary (' ’ ʼ ʾ): drop them all so "Thiong'o" and "Thiongʼo" both become "thiongo".
    return re.findall(r"[a-z0-9]+", re.sub(r"['\u2018\u2019\u02bc\u02be\u0060\u00b4]", "", _fold(text)))


def _close(a: str, b: str) -> bool:
    """Equal, or one OCR slip apart (substitution, missing or extra letter) for words of 5+ letters."""
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    # Levenshtein distance <= 1
    if len(a) > len(b):
        a, b = b, a
    i = j = edits = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        edits += 1
        if edits > 1:
            return False
        if len(a) == len(b):
            i += 1
        j += 1
    return edits + (len(b) - j) + (len(a) - i) <= 1


def _found(word: str, pool: set[str]) -> bool:
    return word in pool or any(_close(word, p) for p in pool)


def _num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def clean_lines(lines: list[dict]) -> list[dict]:
    """Keep lines that could be a title or an author, largest first; drop blurbs, banners and publishers."""
    kept = []
    tallest = max((_num(l.get("height")) for l in lines[:40]), default=0)
    for line in lines[:40]:
        text = re.sub(r"\s+", " ", str(line.get("text") or "")).strip()[:120]
        words = tokens(text)
        letters = sum(len(w) for w in words if not w.isdigit())
        height, y = _num(line.get("height")), _num(line.get("y"))
        # The tallest line is kept even if it looks like a banner: it is usually the title.
        if letters < 3 or len(words) > 10 or (NOISE.search(text) and height < tallest):
            continue
        kept.append({"text": text, "height": height, "y": y})
    kept.sort(key=lambda l: -l["height"])
    return kept[:MAX_LINES]


def build_queries(lines: list[dict]) -> list[str]:
    """A few searches that between them almost always contain the title: each large line on its own,
    and runs of 2-3 lines in reading order (titles are often split: "HALF OF A / YELLOW / SUN")."""
    by_size = lines[:4]
    in_order = sorted(by_size, key=lambda l: l["y"])
    queries: list[str] = []

    def add(q):
        q = " ".join(q.split())
        if len(re.sub(r"[^A-Za-z]", "", q)) >= 3 and q.lower() not in (x.lower() for x in queries):
            queries.append(q)

    for n in (3, 2):
        for i in range(len(in_order) - n + 1):
            add(" ".join(l["text"] for l in in_order[i:i + n]))
    runs = list(queries)
    # Each line on its own too, so one misread word elsewhere can't sink every search. A lone word
    # ("SUN", "Child") is too vague to search for by itself unless it is the only text we have.
    singles = [l["text"] for l in by_size if len(tokens(l["text"])) >= 2 or not runs]
    for q in singles:
        add(q)
    singles = [q for q in queries if q not in runs]
    return (runs[: max(0, MAX_QUERIES - len(singles))] + singles)[:MAX_QUERIES]


def score(book: dict, pool: set[str], edition_count: int = 0) -> tuple[float, dict]:
    title_words = [w for w in tokens(book.get("title") or "")]
    content = [w for w in title_words if w not in STOP] or title_words
    if not content:
        return 0.0, {}
    hits = [w for w in content if _found(w, pool)]
    coverage = len(hits) / len(content)
    surnames = {tokens(a)[-1] for a in book.get("authors") or [] if tokens(a)}
    author = any(_found(s, pool) for s in surnames if len(s) >= 3)
    value = coverage + 0.04 * len(hits) + (0.35 if author else 0) + 0.05 * min(1.0, math.log10(edition_count + 1) / 3)
    return value, {"title_coverage": round(coverage, 2), "author_match": author}


def _author(book: dict) -> str:
    names = book.get("authors") or []
    return " ".join(tokens(names[0])) if names else ""


def identify(lines: list[dict]) -> dict:
    kept = clean_lines(lines)
    if not kept:
        return {"candidates": [], "confidence": "none", "queries": []}
    pool = {w for l in kept for w in tokens(l["text"])}
    queries = build_queries(kept)

    def run(q):
        try:
            return services.search_works(q)
        except services.SourceError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=len(queries)) as pool_exec:
        outcomes = list(pool_exec.map(run, queries))
    errors = [o for o in outcomes if isinstance(o, services.SourceError)]
    if len(errors) == len(outcomes):
        raise errors[0]

    best: dict[str, dict] = {}
    for docs in outcomes:
        if isinstance(docs, services.SourceError):
            continue
        for book in docs:
            value, why = score(book, pool, book.pop("edition_count", 0) or 0)
            if why.get("title_coverage", 0) < 0.6:
                continue
            key = book.get("key")
            if key and (key not in best or best[key]["score"] < value):
                best[key] = {**book, "score": round(value, 3), "match": why}

    ranked, seen = [], set()
    for b in sorted(best.values(), key=lambda b: -b["score"]):
        title = " ".join(tokens(b["title"]))
        # The same title twice is only worth showing when it's a different author's book.
        if (title, "") in seen or (title, _author(b)) in seen or (not _author(b) and any(t == title for t, _ in seen)):
            continue
        seen.add((title, _author(b)))
        ranked.append(b)
        if len(ranked) == 4:
            break
    confidence = "none"
    if ranked:
        top = ranked[0]
        full = top["match"]["title_coverage"] == 1
        margin = top["score"] - (ranked[1]["score"] if len(ranked) > 1 else 0)
        if full and (top["match"]["author_match"] or margin >= 0.3):
            confidence = "high"
        elif full or top["match"]["author_match"]:
            confidence = "medium"
        else:
            confidence = "low"
    return {"candidates": ranked, "confidence": confidence, "queries": queries}
