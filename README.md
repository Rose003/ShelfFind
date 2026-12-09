# ShelfFinder: Book Discovery & Library Availability

Find a book by title or from a photo of its cover, see libraries within 5 miles, and when nobody knows whether a library has it, ask for a check. A contributor reports back, a reviewer approves or rejects the report, and the reader gets an in-app notification.

**Stack:** React 19 (Vite) · Django 5 + Django REST Framework · PostgreSQL (SQLite locally) · Tesseract.js OCR (self-hosted) · ZXing / BarcodeDetector for ISBN barcodes · Leaflet + OpenStreetMap tiles. Django serves the built React app, so it deploys as one service with one URL.

---

## What's live and what's demonstration data

| Area | Source | Status |
|---|---|---|
| Book search | **Open Library Search API** (`/search.json`) | **Live.** Every result comes from the API response, max 5. Missing authors or years show as "Not listed"; nothing is filled in. |
| Book cover images | **Open Library Covers** (`covers.openlibrary.org`, served via archive.org) | **Live image links.** Results use the cover ID from the search response, or the cover for the record's ISBN if there's no ID. The hero and the "start with one of these" picks show real covers of featured titles; clicking one runs a live search. Broken or missing links fall back to a plain placeholder, and no covers are generated. |
| Cover OCR | **Tesseract.js**, running in the browser (engine and English data bundled in `/static/ocr/`, so no CDN is needed) | **Live.** Photos never leave the device; only the text read from them is sent. That text is matched against Open Library (`POST /api/books/identify`) and the reader confirms the book ("Is this your book?"). An editable title is always offered as a fallback. |
| ISBN barcode | Native `BarcodeDetector` or ZXing | **Live.** Searches Open Library by ISBN. |
| Geocoding | **Nominatim** (OpenStreetMap) → **Open-Meteo** if Nominatim fails (optional **Geoapify** first, if a key is set) | **Live.** |
| Libraries | **Overpass API**, `amenity=library` (each configured server in turn) → **Nominatim** area search if Overpass is busy (optional **Geoapify** first, if a key is set) | **Live.** All OpenStreetMap data. Haversine distance, strictly filtered to ≤ 5.00 miles, duplicates merged, sorted by distance. Provider errors are logged to the server console. |
| Map | Esri basemaps via Leaflet ("Light" default, "Streets" switch) | **Live.** No key needed. OpenStreetMap's volunteer tile servers and CARTO both serve "blocked" / "API key required" images to apps like this, so they aren't used. |
| Catalogue availability | **Live from library catalogues that publicly permit machine access** (Koha public REST API + OpenSearch feed): see below | **Live** for Strathmore University Library. Everything else is **Unknown**, with the reason shown. |
| Contributor evidence | Contributor form | **Demonstration data.** Stored with `is_demo_evidence=true` and labelled "Demonstration data" everywhere it appears. |
| Accounts | Email + password sign-up and sign-in | **Real.** Hashed passwords (Django PBKDF2), password-strength rules, rate-limited sign-in, session cookies with CSRF protection; roles enforced on the server. |
| Outage simulation | Footer → "Demo: simulate a data-source outage" | **Demonstration control.** Sends the real request to an invalid endpoint so the genuine error path runs. Disable with `ALLOW_OUTAGE_SIMULATION=0`. |

### Live catalogue checks
For each library within 5 miles that belongs to a configured catalogue (`backend/core/catalogues.py`), the server:
1. gets every ISBN of the selected work from Open Library;
2. finds the library's records through its **OpenSearch/RSS search feed**, matching on ISBN, or on exact title plus author surname;
3. reads **live copy status** from Koha's **public REST API** (`/api/v1/public/biblios/{id}/items`): on loan, reference only, lost or withdrawn, and which branch holds each copy;
4. reports **Available** (N of M copies on the shelf), **Unavailable** (all on loan, reference only, or held at other branches), or **Unknown** (no matching record, or the catalogue didn't respond), with a link to the record.

Status is cached for 5 minutes, record lookups for 6 hours. A live catalogue answer takes priority over contributor reports, and the "Request availability confirmation" button only appears where availability is Unknown.

| Library (OpenStreetMap) | Catalogue | Status (checked 2026-12-09) |
|---|---|---|
| Strathmore University Library | opac.library.strathmore.edu (Koha) | Public API and search feed open, no robots restrictions → **live** |
| KNLS Buru Buru Library, KNLS Headquarters | librarycatalog.knls.ac.ke:8011 (Koha 23.05) | Public API open, but catalogue search refuses all requests (HTTP 403, including from a normal browser) → **Unknown**, with that reason |
| Others (McMillan, Jomo Kenyatta Memorial, community libraries…) | No public catalogue found | **Unknown** |
| WorldCat (OCLC) | Holdings by location | API limited to OCLC member institutions → not used |

Adding another Koha library is a config entry: base URL, branch codes, and which OpenStreetMap feature it is.

**Availability rules:** **Available** or **Unavailable** is shown only when a reviewer has approved a contributor report, and it's always labelled *contributor-reported*. Pending and rejected reports never change what the public sees.

### Accounts and roles
Create an account with **Sign up** (top right): name, email, password, and a role.

| Role | Who can choose it | Can |
|---|---|---|
| Reader | Anyone | Search, request availability checks, see My Requests and Notifications |
| Contributor | Anyone | Everything a reader can, plus **Contribute** (report availability on open requests). Reports are reviewed before anyone sees them. |
| Reviewer | Only with the **reviewer access code** | Everything a reader can, plus **Review** (approve or reject reports) |

The reviewer code is the `REVIEWER_ACCESS_CODE` setting. On Render it's generated for you: open the **shelffinder** service, then **Environment**. Locally it defaults to `local-reviewer-code`. Admins can also change anyone's role in `/admin`.

## Run locally

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Git Bash on Windows: source .venv/Scripts/activate · cmd: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate             # creates tables + demo accounts
python manage.py runserver           # http://127.0.0.1:8000 (serves the pre-built frontend)
```

For frontend development with hot reload (optional): `cd frontend && npm install && npm run dev` → http://localhost:5173 (proxies `/api` to :8000).

**Corporate networks:** set `CONTACT_EMAIL` to your real email (Nominatim can refuse placeholder contacts). If location lookups still fail with HTTP 403, your network's shared address is probably blocked by Nominatim; the app falls back to Open-Meteo, and a free `GEOAPIFY_API_KEY` adds another route. "Use my current location" skips place-name lookup entirely. If searches fail with `SSLError`, your network inspects HTTPS. `truststore` (in requirements) makes Python trust the Windows/macOS certificate store, so this should already be handled. If openlibrary.org itself is blocked, use another network or the deployed link.

## Tests

- **Unit/API tests (35):** `cd backend && python manage.py test core`. They cover parsing and the 5-record limit, API failure and timeout, the distance filter, Unknown by default, server-side role checks, CSRF, input validation, duplicate protection, the approve transaction, rejection keeping the request Pending, and notifications going only to the requester.
- **End-to-end (49 checks, scenarios A–H in a real browser):** `e2e/run_e2e.sh`. Needs `pip install playwright pillow && playwright install chromium`. It runs the real app against stand-in versions of the three external services (with the real Open Library response recorded on 2026-12-08), so it works offline. Screenshots are saved to `e2e/screenshots/`.

## Deploy (Render)

The app is one service (Django serves the built React app) plus a Postgres database. `render.yaml` describes both.

1. **Put the project on GitHub.** Create an empty repository, then from the `book-demo` folder run:
   ```bash
   git init && git add . && git commit -m "ShelfFinder"
   git branch -M main
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```
   The pre-built frontend (`backend/frontend_dist/`, including the OCR engine) is committed on purpose, so the deploy works even where Node isn't available.
2. **Create the services.** In Render, go to **New → Blueprint** and pick the repo. Render reads `render.yaml` and asks for:
   - `CONTACT_EMAIL`: your real email (OpenStreetMap services require a contact).
   - `GEOAPIFY_API_KEY`: optional; leave blank or paste a free key.

   Everything else is preset: Python 3.12.8, `DJANGO_DEBUG=0`, a generated `DJANGO_SECRET_KEY`, Postgres `DATABASE_URL`.
3. **Deploy.** `build.sh` installs dependencies, builds the frontend if Node is present, collects static files and runs migrations, which also create the demo accounts. Your link is `https://<service>.onrender.com`.
4. **Check it.** `https://<service>.onrender.com/api/health` should return `{"status": "ok"}`.

What production mode adds: HTTPS redirect and HSTS, secure session and CSRF cookies, `nosniff`, no framing, long-term caching for hashed assets, and the app refusing to start without a secret key. `python manage.py check --deploy` passes.

Free-tier notes: the service sleeps after inactivity (the first visit takes about a minute to wake it), so open the link before a demo. Check Render's current limits for free Postgres.

## Demonstration script
1. **Search (A):** type *Things Fall Apart*. Results appear live; the first shows Chinua Achebe, 1958, with an Open Library link. Click a cover for details.
2. **Cover photo (B):** Upload, or tap **Scan** and point the camera at the whole cover (front or back). The app reads every line of text on the cover (title, author, blurbs), the server matches it against Open Library, and you get **Is this your book?** with the cover, author and year → **Yes, this one** (or **No, show others**). If nothing matches, the text read is offered as an editable title. A barcode, if visible, is used directly. Try **Replace photo** with a blank image to see the "couldn't read any text" message.
3. **Failure handling (H):** footer → *Demo: simulate a data-source outage* → search → clear error and **Try again** button, no results shown. Turn it off and retry. Search nonsense to see the no-results state.
4. **Libraries (C):** **Find nearby** → enter *Westlands, Nairobi* → list and map, each library **Unknown**. Try a remote place to see "No libraries within 5 miles".
5. **Request (D):** sign up as a Reader → **Request availability confirmation** → confirmation with request ID and **Pending** → it appears under **My Requests**.
6. **Contribute (E):** sign out, then sign up as a Contributor → **Contribute** → *Report availability* → "Use sample demonstration evidence" → submit. Readers still see Unknown.
7. **Review (F/H):** sign up as a Reviewer (with the access code) → **Review** → **Reject** one report (the request stays Pending, no notification). Have the contributor report again, then **Approve**.
8. **Notification (G):** sign back in as the Reader → the bell shows 1 → open it → **View request** → Approved, "Reported available · contributor-reported". The library list now shows the same.

## Project layout
```
backend/   Django project (config/) and app (core/): models, services (external APIs), views, permissions, tests, migrations
frontend/  React app: pages/ (Discover, FindLibraries, MyRequests, RequestDetail, Notifications, Contribute, Review),
           components/ (Navbar, CoverReader, CameraScanner, LibraryMap, ui), ocr.js, api.js
e2e/       Browser end-to-end suite + stand-in external services
```

## Known limitations
- **Catalogue coverage is limited** to libraries whose catalogues permit automated access (currently Strathmore). Unknown is the honest default everywhere else.
- **OCR on stylised covers can misread:** the app doesn't guess which line is the title. It searches Open Library with several combinations of the lines read (each search tolerates one-letter slips), scores the works it finds by how much of their title *and* author's surname appear on the cover, and asks the reader to confirm. Covers printed with the author larger than the title, titles split over lines and pale text on mid-tone covers are covered by tests (`CoverIdentifyTests`, E2E scenario B, recorded real Open Library responses). If no match is found, the editable title, the "also on the cover" chips and the ISBN barcode route remain.
- **Corporate networks** must allow `covers.openlibrary.org` and `archive.org` for cover images (pages still work without them; placeholders show).
- **OpenStreetMap coverage varies:** some libraries have no address recorded ("Address not listed"), and some may be missing entirely.
- **Public OpenStreetMap servers are shared:** Overpass is often at capacity, which is why there are fallbacks. Nominatim allows about 1 request/second, and the app spaces its calls accordingly. Results are cached (geocoding 1 h, libraries 1 h, books 10 min) to stay well within limits.
- **No email verification or password reset yet:** accounts work straight away. A production version would add both.
- **Notifications poll** every 15 s rather than using WebSockets.
