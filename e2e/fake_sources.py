"""Stand-in for the external services during the E2E run (the sandbox has no internet).
Recorded real responses: Open Library search (2026-12-08) and Nominatim's library search for central Nairobi (2026-12-09).
Reproduces the failures seen on 2026-12-09: Nominatim geocoding -> 403, Overpass -> 502 "at capacity".
Geocoding therefore falls back to Open-Meteo and library search to Nominatim's area search."""
import json, math, os, re
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend", "core", "fixtures")
OL_WORK = json.load(open(os.path.join(FIX, "openlibrary_work_isbns.json")))
STRATHMORE_RSS = open(os.path.join(FIX, "strathmore_search.rss")).read()
STRATHMORE_ITEMS = json.load(open(os.path.join(FIX, "strathmore_items.json")))
OL_IDENTIFY = json.load(open(os.path.join(FIX, "openlibrary_identify.json")))  # real responses, recorded 2026-12-09
NOMINATIM_LIBS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "nominatim_libraries_nairobi.json")))
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

OL_REAL = {"numFound": 434, "docs": [
 {"author_name": ["Chinua Achebe"], "cover_i": 12816943, "first_publish_year": 1958, "key": "/works/OL891786W", "title": "Things Fall Apart"},
 {"author_name": ["John Chua"], "cover_i": 8372106, "first_publish_year": 1996, "key": "/works/OL2408076W", "title": "Things Fall Apart, notes"},
 {"author_name": ["Pema Chödrön"], "cover_i": 12661533, "first_publish_year": 2016, "key": "/works/OL19724337W", "title": "When things fall apart"},
 {"author_name": ["Pema Chödrön"], "cover_i": 817114, "first_publish_year": 1997, "key": "/works/OL263676W", "title": "When Things Fall Apart"},
 {"author_name": ["Spark Publishing"], "cover_i": 14533250, "first_publish_year": 2007, "key": "/works/OL26311534W", "title": "Things Fall Apart -- Chinua Achebe"}]}
# Open-Meteo-style records (recorded Westlands values).
PLACES = {"westlands": {"name": "Westlands", "latitude": -1.26683, "longitude": 36.80806, "admin1": "Nairobi County", "country": "Kenya"},
          "lake turkana": {"name": "Lake Turkana", "latitude": 3.59, "longitude": 36.1, "admin1": "Turkana", "country": "Kenya"}}
_UNUSED_LIBS = [  # offsets (deg) from Westlands; last one is ~6.5 mi away and must be filtered out
 ("Westlands Test Library", 0.004, 0.006, {"addr:street": "Woodvale Grove", "addr:city": "Nairobi"}),
 ("Parklands Test Library", 0.012, 0.018, {}),
 ("City Centre Test Library", -0.019, 0.010, {"addr:street": "Moi Avenue", "addr:city": "Nairobi"}),
 ("Far Away Test Library", -0.094, 0.0, {}),
]

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/search.json" and (q.get("q") or "").startswith("key:"):
            return self.send(200, OL_WORK)  # all ISBNs of the work (recorded)
        if u.path == "/strathmore/cgi-bin/koha/opac-search.pl":
            body = STRATHMORE_RSS.encode()
            self.send_response(200); self.send_header("Content-Type", "text/xml"); self.end_headers(); self.wfile.write(body); return
        m = re.match(r"^/strathmore/api/v1/public/biblios/(\d+)/items$", u.path)
        if m:
            return self.send(200, STRATHMORE_ITEMS.get(m.group(1), []))
        if u.path == "/search.json" and q.get("limit") == "8":  # cover identification searches
            return self.send(200, {"docs": OL_IDENTIFY.get((q.get("q") or "").lower(), [])})
        if u.path == "/search.json":
            text = (q.get("q") or "").lower()
            if q.get("isbn") == "9780385474542" or "fall apart" in text or "achebe" in text:
                return self.send(200, OL_REAL)
            return self.send(200, {"numFound": 0, "docs": []})
        if u.path == "/nominatim/search":
            if q.get("q") == "library":  # area search for libraries: recorded real data for central Nairobi
                x1, y1, x2, y2 = map(float, q["viewbox"].split(","))
                rows = [r for r in NOMINATIM_LIBS if x1 <= float(r["lon"]) <= x2 and y1 <= float(r["lat"]) <= y2]
                return self.send(200, rows)
            return self.send(403, {"error": "Access blocked"})  # as seen from the user's network
        if u.path == "/open-meteo/search":
            name = (q.get("name") or "").lower()
            hits = [v for k, v in PLACES.items() if k in name]
            return self.send(200, {"results": hits} if hits else {})
        self.send(404, {"error": "not found"})
    def do_POST(self):
        # Every Overpass endpoint is "at capacity", as on 2026-12-09.
        self.send(502, {"error": "This Overpass API server is currently at capacity."})

HTTPServer(("127.0.0.1", 8099), H).serve_forever()
