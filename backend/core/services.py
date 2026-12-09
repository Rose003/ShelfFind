"""Calls to external sources: Open Library; geocoding (Nominatim, Open-Meteo, optional Geoapify); libraries (Overpass, Nominatim, optional Geoapify)."""
import hashlib
import math
import time

import requests
from django.conf import settings

try:
    # Use the OS certificate store. Needed on corporate networks that inspect HTTPS
    # (otherwise Python rejects the company's certificate with an SSLError). Harmless elsewhere.
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass
from django.core.cache import cache


class SourceError(Exception):
    """An external source failed. `source` names it so the UI can show a clear message."""

    def __init__(self, source: str, detail: str):
        self.source = source
        self.detail = detail
        super().__init__(f"{source}: {detail}")


def _get(source: str, url: str, params: dict, method: str = "GET"):
    headers = {"User-Agent": settings.USER_AGENT, "Accept": "application/json"}
    try:
        if method == "POST":
            resp = requests.post(url, data=params, headers=headers, timeout=settings.HTTP_TIMEOUT_SECONDS)
        else:
            resp = requests.get(url, params=params, headers=headers, timeout=settings.HTTP_TIMEOUT_SECONDS)
    except requests.Timeout:
        raise SourceError(source, f"no response within {settings.HTTP_TIMEOUT_SECONDS:g}s (timeout)")
    except requests.RequestException as exc:
        raise SourceError(source, f"could not connect ({exc.__class__.__name__})")
    if resp.status_code != 200:
        raise SourceError(source, f"HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError:
        raise SourceError(source, "response was not valid JSON")


def _cache_key(prefix: str, *parts) -> str:
    raw = "|".join(str(p) for p in parts)
    return f"{prefix}:{hashlib.sha1(raw.encode()).hexdigest()}"


# ---------- Task 1: Open Library ----------

COVERS = "https://covers.openlibrary.org/b"


def cover_url(cover_id, isbn=None, size="M"):
    """Real cover image hosted by Open Library: by cover ID, else by ISBN (404s if none, so the UI can fall back)."""
    if cover_id:
        return f"{COVERS}/id/{cover_id}-{size}.jpg"
    if isbn:
        return f"{COVERS}/isbn/{isbn}-{size}.jpg?default=false"
    return None


def search_books(query: str = "", isbn: str = "", simulate_failure: bool = False) -> list[dict]:
    url = settings.OPEN_LIBRARY_SEARCH_URL
    if simulate_failure:
        # A real request to a non-existent endpoint, so the genuine error path runs.
        url = url.replace("search.json", "search-simulated-failure.json")

    params = {"limit": 5, "fields": "key,title,author_name,first_publish_year,isbn,cover_i"}
    if isbn:
        params["isbn"] = isbn
    else:
        params["q"] = query

    key = _cache_key("ol", url, sorted(params.items()))
    cached = cache.get(key)
    if cached is not None:
        return cached

    data = _get("Open Library", url, params)
    results = []
    for doc in (data.get("docs") or [])[:5]:
        isbns = doc.get("isbn") or []
        isbn13 = next((i for i in isbns if len(i) == 13), None) or (isbns[0] if isbns else None)
        results.append(
            {
                "key": doc.get("key"),
                "title": doc.get("title"),
                "authors": doc.get("author_name") or [],
                "first_publish_year": doc.get("first_publish_year"),  # None if the source doesn't return it
                "isbn": isbn13,
                "cover_url": cover_url(doc.get("cover_i"), isbn13),
                "source_url": f"https://openlibrary.org{doc['key']}" if doc.get("key") else None,
            }
        )
    cache.set(key, results, 600)
    return results


def search_works(query: str) -> list[dict]:
    """Wider Open Library search used to identify a cover: more results, plus edition counts for ranking."""
    # No ISBN lists here: they are large and identification doesn't need them.
    params = {"q": query, "limit": 8, "fields": "key,title,author_name,first_publish_year,cover_i,edition_count"}
    key = _cache_key("olw", sorted(params.items()))
    cached = cache.get(key)
    if cached is not None:
        return [dict(b) for b in cached]
    data = _get("Open Library", settings.OPEN_LIBRARY_SEARCH_URL, params)
    results = []
    for doc in data.get("docs") or []:
        if not doc.get("key") or not doc.get("title"):
            continue
        results.append({
            "key": doc["key"],
            "title": doc["title"],
            "authors": doc.get("author_name") or [],
            "first_publish_year": doc.get("first_publish_year"),
            "cover_url": cover_url(doc.get("cover_i")),
            "source_url": f"https://openlibrary.org{doc['key']}",
            "edition_count": doc.get("edition_count") or 0,
        })
    cache.set(key, results, 86400)
    return [dict(b) for b in results]


# ---------- Task 2: geocoding + libraries ----------
# Each step tries several providers in order, so one blocked or overloaded public service doesn't break the page:
#   geocoding:  Geoapify (only if GEOAPIFY_API_KEY is set) -> Nominatim -> Open-Meteo
#   libraries:  Geoapify (only if key) -> Overpass (each configured endpoint) -> Nominatim area search
# All of them are OpenStreetMap-derived, real data. Nothing is ever invented if every provider fails.

LOCATION_SERVICE = "The location service"
LIBRARY_DIRECTORY = "The library directory (OpenStreetMap)"

_last_nominatim_call = 0.0


def _nominatim(params: dict):
    """Nominatim allows at most 1 request/second; space our calls out."""
    global _last_nominatim_call
    wait = 1.05 - (time.monotonic() - _last_nominatim_call)
    if wait > 0:
        time.sleep(wait)
    try:
        return _get("Nominatim (OpenStreetMap)", settings.NOMINATIM_URL, params)
    finally:
        _last_nominatim_call = time.monotonic()


def _geocode_geoapify(location):
    data = _get("Geoapify", "https://api.geoapify.com/v1/geocode/search",
                {"text": location, "format": "json", "limit": 1, "apiKey": settings.GEOAPIFY_API_KEY})
    r = (data.get("results") or [None])[0]
    return {"lat": float(r["lat"]), "lon": float(r["lon"]), "label": r.get("formatted") or location} if r else None


def _geocode_nominatim(location):
    data = _nominatim({"q": location, "format": "json", "limit": 1})
    return {"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]),
            "label": data[0].get("display_name", location)} if data else None


def _geocode_open_meteo(location):
    # Open-Meteo matches place names only ("Westlands"), so search the first part and use the rest
    # ("Nairobi", "Kenya") to pick between same-named places.
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if not parts:
        return None
    data = _get("Open-Meteo geocoding", settings.OPEN_METEO_GEOCODING_URL,
                {"name": parts[0], "count": 10, "language": "en", "format": "json"})
    results = data.get("results") or []
    if not results:
        return None
    hints = [h.lower() for h in parts[1:]]

    def score(r):
        fields = " ".join(str(r.get(k, "")) for k in ("admin1", "admin2", "admin3", "country", "country_code")).lower()
        return sum(h in fields for h in hints)

    best = max(results, key=score) if hints else results[0]
    label = ", ".join(filter(None, [best.get("name"), best.get("admin1"), best.get("country")]))
    return {"lat": float(best["latitude"]), "lon": float(best["longitude"]), "label": label}


def geocode(location: str) -> dict | None:
    """Returns {lat, lon, label}, None if no provider recognises the place, or raises SourceError if all failed."""
    key = _cache_key("geo", location.lower().strip())
    cached = cache.get(key)
    if cached is not None:
        return cached
    providers = ([_geocode_geoapify] if settings.GEOAPIFY_API_KEY else []) + [_geocode_nominatim, _geocode_open_meteo]
    errors, answered = [], False
    for provider in providers:
        try:
            place = provider(location)
        except (SourceError, KeyError, ValueError, TypeError) as exc:
            errors.append(str(exc))
            continue
        answered = True
        if place:
            cache.set(key, place, 3600)
            return place
    if not answered:
        raise SourceError(LOCATION_SERVICE, "; ".join(errors))
    return None


def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    r = 3958.7613  # Earth radius in miles
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _library(osm_id, name, lat, lon, address, website=None, source_url=None):
    return {
        "osm_id": osm_id,
        "name": name or "Unnamed library",
        "address": address or None,  # None = not recorded in the source
        "latitude": float(lat),
        "longitude": float(lon),
        "website": website,
        "source_url": source_url or f"https://www.openstreetmap.org/{osm_id}",
    }


def _libraries_overpass(url, lat, lon, radius_m):
    query = f"""
    [out:json][timeout:20];
    (
      node["amenity"="library"](around:{radius_m},{lat},{lon});
      way["amenity"="library"](around:{radius_m},{lat},{lon});
      relation["amenity"="library"](around:{radius_m},{lat},{lon});
    );
    out center tags;
    """
    data = _get(LIBRARY_DIRECTORY, url, {"data": query}, method="POST")
    if "elements" not in data:
        raise SourceError(LIBRARY_DIRECTORY, "unexpected response")
    out = []
    for el in data["elements"]:
        el_lat = el.get("lat") or (el.get("center") or {}).get("lat")
        el_lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if el_lat is None or el_lon is None:
            continue
        tags = el.get("tags", {})
        street = " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")]))
        address = ", ".join(filter(None, [tags.get("addr:full") or street or None, tags.get("addr:suburb"), tags.get("addr:city")]))
        out.append(_library(f"{el['type']}/{el['id']}", tags.get("name") or tags.get("name:en"), el_lat, el_lon,
                            address, tags.get("website") or tags.get("contact:website")))
    return out


def _libraries_nominatim(lat, lon, radius_miles):
    dlat = radius_miles / 69.0
    dlon = radius_miles / (69.0 * max(0.01, math.cos(math.radians(lat))))
    data = _nominatim({
        "q": "library", "format": "jsonv2", "limit": 40, "bounded": 1, "addressdetails": 1,
        "viewbox": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}",
    })
    out = []
    for r in data:
        if r.get("category") != "amenity" or r.get("type") != "library":
            continue  # skip shops/buildings that merely contain the word "library"
        a = r.get("address") or {}
        street = " ".join(filter(None, [a.get("house_number"), a.get("road")]))
        address = ", ".join(filter(None, [street or None, a.get("suburb"), a.get("city") or a.get("town")]))
        out.append(_library(f"{r['osm_type']}/{r['osm_id']}", r.get("name"), r["lat"], r["lon"], address))
    return out


def _libraries_geoapify(lat, lon, radius_m):
    data = _get("Geoapify", "https://api.geoapify.com/v2/places", {
        "categories": "education.library", "filter": f"circle:{lon},{lat},{radius_m}",
        "bias": f"proximity:{lon},{lat}", "limit": 100, "apiKey": settings.GEOAPIFY_API_KEY,
    })
    out = []
    for f in data.get("features") or []:
        pr = f.get("properties") or {}
        raw = (pr.get("datasource") or {}).get("raw") or {}
        kind = {"n": "node", "w": "way", "r": "relation", "node": "node", "way": "way", "relation": "relation"}.get(str(raw.get("osm_type", "")))
        if kind and raw.get("osm_id"):
            osm_id = f"{kind}/{abs(int(raw['osm_id']))}"
            source = None
        else:  # no OSM reference in this record: link to the point on OpenStreetMap instead
            osm_id = "place/" + hashlib.sha1(str(pr.get("place_id", f"{pr.get('lat')},{pr.get('lon')}")).encode()).hexdigest()[:16]
            source = f"https://www.openstreetmap.org/?mlat={pr.get('lat')}&mlon={pr.get('lon')}#map=18/{pr.get('lat')}/{pr.get('lon')}"
        address = pr.get("address_line2") or pr.get("formatted")
        out.append(_library(osm_id, pr.get("name"), pr["lat"], pr["lon"], address, pr.get("website"), source))
    return out


def find_libraries(lat: float, lon: float, radius_miles: float, simulate_failure: bool = False) -> list[dict]:
    radius_m = int(radius_miles * 1609.344) + 1
    if simulate_failure:
        # Demo control: a real request to an invalid endpoint, and no fallbacks, so the error path is shown.
        _get(LIBRARY_DIRECTORY, settings.OVERPASS_URLS[0].replace("/interpreter", "/simulated-failure"), {}, method="POST")

    key = _cache_key("libraries", round(lat, 4), round(lon, 4), radius_m)
    found = cache.get(key)
    if found is None:
        attempts = []
        if settings.GEOAPIFY_API_KEY:
            attempts.append(lambda: _libraries_geoapify(lat, lon, radius_m))
        attempts += [lambda u=u: _libraries_overpass(u, lat, lon, radius_m) for u in settings.OVERPASS_URLS]
        attempts.append(lambda: _libraries_nominatim(lat, lon, radius_miles))
        errors = []
        for attempt in attempts:
            try:
                found = attempt()
                break
            except (SourceError, KeyError, ValueError, TypeError) as exc:
                errors.append(str(exc))
        if found is None:
            raise SourceError(LIBRARY_DIRECTORY, "; ".join(errors))
        cache.set(key, found, 3600)

    libraries, seen = [], set()
    for lib in found:
        distance = haversine_miles(lat, lon, lib["latitude"], lib["longitude"])
        if distance > radius_miles:  # providers search approximately; enforce the exact 5-mile limit
            continue
        dedupe = (lib["name"].lower(), round(lib["latitude"], 3), round(lib["longitude"], 3))
        if dedupe in seen:  # OSM sometimes maps one library as both a point and a building
            continue
        seen.add(dedupe)
        libraries.append({**lib, "distance_miles": round(distance, 2), "distance_km": round(distance * 1.609344, 2)})
    libraries.sort(key=lambda l: l["distance_miles"])
    return libraries


# ---------- Catalogue availability ----------
# Only catalogues that publicly permit machine access are queried (see core/catalogues.py).
# Existence of a library is NEVER used to infer stock; any failure degrades to Unknown.


def catalogue_availability(library: dict, book_key: str) -> dict:
    from . import catalogues  # local import: catalogues imports this module

    try:
        result = catalogues.check_availability(library, book_key)
    except Exception:  # noqa: BLE001 - a failed check must degrade to Unknown, not to a guess
        result = {"status": "Unknown", "source": None, "basis": "The library catalogue check didn't respond."}
    if result is None:
        return {"status": "Unknown", "source": None, "basis": "This library's catalogue isn't publicly available to check."}
    return result
