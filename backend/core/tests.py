import re
import json
import os
from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from . import services
from .models import AvailabilityRequest, Contribution, Notification

OL_RESPONSE = {
    "docs": [
        {"key": "/works/OL891786W", "title": "Things Fall Apart", "author_name": ["Chinua Achebe"],
         "first_publish_year": 1958, "cover_i": 12816943},
        {"key": "/works/OL2W", "title": "Things Fall Apart (study guide)", "isbn": ["0435905252", "9780435905255"]},
    ] + [{"key": f"/works/OL{i}W", "title": f"Extra {i}"} for i in range(10, 20)]
}
ORIGIN = {"lat": -1.2864, "lon": 36.8172, "label": "Nairobi"}
OVERPASS_RESPONSE = {
    "elements": [
        {"type": "node", "id": 1, "lat": -1.2900, "lon": 36.8220,
         "tags": {"name": "Near Library", "addr:street": "Moi Avenue", "addr:city": "Nairobi"}},
        {"type": "way", "id": 2, "center": {"lat": -1.1400, "lon": 36.8172}, "tags": {"name": "Far Library"}},
    ]
}
BOOK = {"key": "/works/OL891786W", "title": "Things Fall Apart", "authors": ["Chinua Achebe"],
        "first_publish_year": 1958, "cover_url": "https://covers.openlibrary.org/b/id/12816943-M.jpg",
        "source_url": "https://openlibrary.org/works/OL891786W"}
LIBRARY = {"osm_id": "node/1", "name": "Near Library", "address": "Moi Avenue, Nairobi", "latitude": -1.29,
           "longitude": 36.822, "source_url": "https://www.openstreetmap.org/node/1"}


def fake_response(status_code=200, json_data=None):
    r = mock.Mock()
    r.status_code = status_code
    r.json.return_value = json_data
    return r


TEST_USERS = {  # username: (first, last, role)
    "amina": ("Amina", "Wanjiru", "requester"),
    "brian": ("Brian", "Otieno", "requester"),
    "joy": ("Joy", "Achieng", "contributor"),
    "daniel": ("Daniel", "Kiprop", "reviewer"),
}
TEST_PASSWORD = "Shelf-finder-2026!"


def make_user(username):
    from django.contrib.auth.models import User
    from .models import Profile
    first, last, role = TEST_USERS[username]
    email = f"{username}@example.com"
    user = User.objects.filter(username=email).first()
    if user is None:
        user = User.objects.create_user(username=email, email=email, password=TEST_PASSWORD, first_name=first, last_name=last)
        Profile.objects.create(user=user, role=role, is_demo=False)
    return user


def client_as(username=None):
    c = APIClient()
    if username:
        make_user(username)
        res = c.post("/api/auth/signin", {"email": f"{username}@example.com", "password": TEST_PASSWORD}, format="json")
        assert res.status_code == 200, res.data
    return c


class BookSearchTests(TestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("core.services.requests.get")
    def test_returns_at_most_five_parsed_results_from_the_api(self, get):
        get.return_value = fake_response(json_data=OL_RESPONSE)
        res = client_as().get("/api/books", {"q": "Things Fall Apart"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["results"]), 5)
        first = res.data["results"][0]
        self.assertEqual((first["authors"], first["first_publish_year"]), (["Chinua Achebe"], 1958))
        self.assertEqual(first["source_url"], "https://openlibrary.org/works/OL891786W")
        self.assertEqual(res.data["results"][1]["authors"], [])  # not invented
        self.assertIsNone(res.data["results"][1]["first_publish_year"])
        self.assertEqual(first["cover_url"], "https://covers.openlibrary.org/b/id/12816943-M.jpg")
        # No cover ID -> Open Library cover by ISBN; no ISBN either -> no image (UI shows a placeholder).
        self.assertEqual(res.data["results"][1]["cover_url"], "https://covers.openlibrary.org/b/isbn/9780435905255-M.jpg?default=false")
        self.assertIsNone(res.data["results"][2]["cover_url"])

    @mock.patch("core.services.requests.get")
    def test_api_failure_is_reported_not_faked(self, get):
        get.return_value = fake_response(status_code=503)
        res = client_as().get("/api/books", {"q": "Things Fall Apart"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("couldn't retrieve book information", res.data["error"])
        self.assertNotIn("results", res.data)

    @mock.patch("core.services.requests.get", side_effect=requests.Timeout())
    def test_timeout(self, _get):
        self.assertIn("timeout", client_as().get("/api/books", {"q": "Things"}).data["error"])

    @mock.patch("core.services.requests.get")
    def test_outage_simulation_uses_invalid_endpoint(self, get):
        get.return_value = fake_response(status_code=404)
        res = client_as().get("/api/books", {"q": "Things", "simulate_outage": "1"})
        self.assertEqual(res.status_code, 502)
        self.assertTrue(res.data["simulated_outage"])
        self.assertIn("simulated-failure", get.call_args.args[0])

    def test_short_query_rejected(self):
        self.assertEqual(client_as().get("/api/books", {"q": "ab"}).status_code, 400)


class LibraryTests(TestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("core.services.geocode", return_value=ORIGIN)
    @mock.patch("core.services.requests.post")
    def test_distance_filter_and_unknown_by_default(self, post, _geo):
        post.return_value = fake_response(json_data=OVERPASS_RESPONSE)
        res = client_as().get("/api/libraries", {"location": "Nairobi", "book_key": BOOK["key"]})
        self.assertEqual([l["name"] for l in res.data["libraries"]], ["Near Library"])
        lib = res.data["libraries"][0]
        self.assertLessEqual(lib["distance_miles"], 5)
        self.assertEqual(lib["address"], "Moi Avenue, Nairobi")
        self.assertEqual(lib["availability"]["status"], "Unknown")
        self.assertEqual(lib["source_url"], "https://www.openstreetmap.org/node/1")

    @mock.patch("core.services.geocode", return_value=None)
    def test_unknown_location(self, _geo):
        self.assertEqual(client_as().get("/api/libraries", {"location": "zzzz"}).status_code, 404)

    @mock.patch("core.services.time.sleep")
    @mock.patch("core.services.geocode", return_value=ORIGIN)
    @mock.patch("core.services.requests.get", return_value=fake_response(status_code=403))
    @mock.patch("core.services.requests.post")
    def test_directory_failure(self, post, _get, _geo, _sleep):
        post.return_value = fake_response(status_code=504)
        res = client_as().get("/api/libraries", {"location": "Nairobi"})
        self.assertEqual(res.status_code, 502)

    def test_haversine(self):
        self.assertTrue(7 < services.haversine_miles(-1.2864, 36.8172, -1.3192, 36.9278) < 10)


class AccessControlTests(TestCase):
    def test_anonymous_cannot_create_request(self):
        self.assertEqual(client_as().post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json").status_code, 403)

    def test_csrf_enforced_on_session_writes(self):
        make_user("amina")
        c = APIClient(enforce_csrf_checks=True)
        c.get("/api/auth/me")
        token = c.cookies["csrftoken"].value
        self.assertEqual(c.post("/api/auth/signin", {"email": "amina@example.com", "password": TEST_PASSWORD},
                                format="json", HTTP_X_CSRFTOKEN=token).status_code, 200)
        token = c.cookies["csrftoken"].value  # rotated on login
        self.assertEqual(c.post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json").status_code, 403)
        ok = c.post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(ok.status_code, 201)

    def test_role_checks_are_server_side(self):
        ref = client_as("amina").post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json").data["reference"]
        report = {"reported_availability": "Available", "evidence_type": "staff", "evidence_notes": "Demo: staff said yes."}
        self.assertEqual(client_as("amina").post(f"/api/requests/{ref}/contributions", report, format="json").status_code, 403)
        client_as("joy").post(f"/api/requests/{ref}/contributions", report, format="json")
        cid = Contribution.objects.get().pk
        for who in ("amina", "joy"):
            self.assertEqual(client_as(who).post(f"/api/reviews/{cid}/approve").status_code, 403)
            self.assertEqual(client_as(who).get("/api/reviews").status_code, 403)
        self.assertEqual(Contribution.objects.get().review_status, "Pending")

    def test_reader_cannot_see_someone_elses_request(self):
        ref = client_as("amina").post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json").data["reference"]
        self.assertEqual(client_as("brian").get(f"/api/requests/{ref}").status_code, 403)

    def test_invalid_input_rejected(self):
        bad = dict(BOOK, source_url="https://evil.example/x")
        res = client_as("amina").post("/api/requests", {"book": bad, "library": LIBRARY}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Open Library", res.data["error"])


class WorkflowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.reader, self.contributor, self.reviewer = client_as("amina"), client_as("joy"), client_as("daniel")

    def _libraries(self, client):
        with mock.patch("core.services.geocode", return_value=ORIGIN), \
             mock.patch("core.services.requests.post", return_value=fake_response(json_data=OVERPASS_RESPONSE)):
            return client.get("/api/libraries", {"location": "Nairobi", "book_key": BOOK["key"]}).data["libraries"][0]

    def _report(self, ref, availability="Available"):
        return self.contributor.post(f"/api/requests/{ref}/contributions", {
            "reported_availability": availability, "evidence_type": "shelf_check",
            "evidence_notes": "DEMO EVIDENCE: fictional shelf check, call no. 823.914 ACH"}, format="json")

    def test_request_pending_contribution_then_approval_and_notification(self):
        created = self.reader.post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["status"], "Pending")
        self.assertRegex(created.data["reference"], r"^AVR-[A-Z2-9]{6}$")
        ref = created.data["reference"]
        self.assertEqual([r["reference"] for r in self.reader.get("/api/requests/mine").data], [ref])

        # Duplicate submission is refused.
        dup = self.reader.post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json")
        self.assertEqual(dup.status_code, 409)

        self.assertEqual(self._report(ref).status_code, 201)
        self.assertEqual(self._report(ref).status_code, 409)  # no double report
        self.assertEqual(AvailabilityRequest.objects.get().status, "Pending")
        lib = self._libraries(self.reader)
        self.assertEqual(lib["availability"]["status"], "Unknown")  # unapproved never shown as confirmed
        self.assertEqual(lib["my_pending_request"], ref)
        self.assertFalse(Notification.objects.exists())

        queue = self.reviewer.get("/api/reviews").data
        self.assertEqual(len(queue), 1)
        self.assertTrue(queue[0]["is_demo_evidence"])
        res = self.reviewer.post(f"/api/reviews/{queue[0]['id']}/approve", {"note": "ok"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["request"]["status"], "Approved")
        self.assertEqual(res.data["request"]["confirmed_availability"], "Available")
        c = Contribution.objects.get()
        self.assertEqual((c.review_status, c.reviewed_by.username), ("Approved", "daniel@example.com"))
        self.assertIsNotNone(c.reviewed_at)

        notes = self.reader.get("/api/notifications").data
        self.assertEqual(notes["unread"], 1)
        self.assertIn(ref, notes["items"][0]["message"])
        self.assertIn("contributor reported", notes["items"][0]["message"])
        self.assertEqual(self.contributor.get("/api/notifications").data["unread"], 0)  # goes to requester only

        lib = self._libraries(client_as("brian"))
        self.assertEqual((lib["availability"]["status"], lib["availability"]["source"]), ("Available", "contributor"))

        # Approving twice is refused.
        self.assertEqual(self.reviewer.post(f"/api/reviews/{c.pk}/approve").status_code, 409)
        self.reader.post(f"/api/notifications/{notes['items'][0]['id']}/read")
        self.assertEqual(self.reader.get("/api/notifications").data["unread"], 0)

    def test_rejection_keeps_request_pending_and_sends_no_notification(self):
        ref = self.reader.post("/api/requests", {"book": BOOK, "library": LIBRARY}, format="json").data["reference"]
        self._report(ref, "Unavailable")
        cid = Contribution.objects.get().pk
        res = self.reviewer.post(f"/api/reviews/{cid}/reject", {"note": "Evidence unclear"}, format="json")
        self.assertEqual(res.data["review_status"], "Rejected")
        r = AvailabilityRequest.objects.get()
        self.assertEqual((r.status, r.confirmed_availability), ("Pending", ""))
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self._libraries(self.reader)["availability"]["status"], "Unknown")
        self.assertEqual(self._report(ref).status_code, 201)  # can be reported again after rejection


class ProviderFallbackTests(TestCase):
    """Real-world failure modes: Nominatim 403 (blocked network), Overpass at capacity (502/504)."""

    NOMINATIM_LIBS = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures_nominatim_libraries_nairobi.json")))
    OPEN_METEO = {"results": [
        {"name": "Westlands", "latitude": 53.0, "longitude": -2.2, "country": "United Kingdom", "admin1": "England"},
        {"name": "Westlands", "latitude": -1.26683, "longitude": 36.80806, "country": "Kenya", "admin1": "Nairobi County"},
    ]}

    def setUp(self):
        cache.clear()
        services._last_nominatim_call = 0.0
        patcher = mock.patch("core.services.time.sleep")  # skip the 1 req/s politeness wait in tests
        patcher.start()
        self.addCleanup(patcher.stop)

    def _get(self, nominatim_geocode=403, nominatim_libs=200, open_meteo=200):
        def fake(url, params=None, **kw):
            if "nominatim" in url and params.get("q") == "library":
                return fake_response(nominatim_libs, self.NOMINATIM_LIBS)
            if "nominatim" in url:
                return fake_response(nominatim_geocode, [{"lat": "-1.2465", "lon": "36.786", "display_name": "Westlands, Nairobi"}])
            if "open-meteo" in url:
                return fake_response(open_meteo, self.OPEN_METEO)
            raise AssertionError(url)
        return fake

    def test_geocode_falls_back_to_open_meteo_and_uses_hints(self):
        with mock.patch("core.services.requests.get", side_effect=self._get(nominatim_geocode=403)):
            place = services.geocode("Westlands, Nairobi")
        self.assertAlmostEqual(place["lat"], -1.26683)  # Kenya, not the UK Westlands
        self.assertIn("Kenya", place["label"])

    def test_libraries_fall_back_to_nominatim_when_overpass_is_overloaded(self):
        with mock.patch("core.services.requests.get", side_effect=self._get(nominatim_geocode=403)), \
             mock.patch("core.services.requests.post", return_value=fake_response(502)):
            res = client_as().get("/api/libraries", {"location": "Westlands, Nairobi"})
        self.assertEqual(res.status_code, 200)
        names = [l["name"] for l in res.data["libraries"]]
        self.assertIn("McMillan Library", names)
        self.assertEqual(names.count("McMillan Library"), 1)  # node + building deduplicated
        self.assertNotIn("Library", names)  # building=yes rows are not libraries
        self.assertTrue(all(l["distance_miles"] <= 5 for l in res.data["libraries"]))
        self.assertTrue(all(l["availability"]["status"] == "Unknown" for l in res.data["libraries"]))

    def test_all_location_services_down_gives_helpful_error(self):
        with mock.patch("core.services.requests.get", side_effect=self._get(nominatim_geocode=403, open_meteo=503)):
            res = client_as().get("/api/libraries", {"location": "Westlands, Nairobi"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("Use my current location", res.data["error"])

    def test_all_library_sources_down_gives_helpful_error(self):
        with mock.patch("core.services.requests.get", side_effect=self._get(nominatim_libs=403)), \
             mock.patch("core.services.requests.post", return_value=fake_response(504)):
            res = client_as().get("/api/libraries", {"lat": "-1.2668", "lon": "36.8080"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("library directory", res.data["error"])
        self.assertNotIn("libraries", res.data)


class CatalogueTests(TestCase):
    """Live catalogue availability, driven by real responses recorded from Strathmore and Open Library (2026-12-09)."""

    FIX = os.path.join(os.path.dirname(__file__), "fixtures")
    STRATHMORE = {"osm_id": "way/105267066", "name": "Strathmore University Library", "latitude": -1.3097, "longitude": 36.8141}
    KNLS_BURUBURU = {"osm_id": "node/5616466749", "name": "Kenya National Library Services-Buruburu", "latitude": -1.28, "longitude": 36.88}
    BOOK_KEY = "/works/OL891786W"

    def setUp(self):
        cache.clear()
        self.work = json.load(open(os.path.join(self.FIX, "openlibrary_work_isbns.json")))
        self.rss = open(os.path.join(self.FIX, "strathmore_search.rss")).read()
        self.items = json.load(open(os.path.join(self.FIX, "strathmore_items.json")))
        self.calls = []

    def _fake_get(self, items_override=None, catalogue_status=200):
        items = {**self.items, **(items_override or {})}

        def fake(url, params=None, **kw):
            self.calls.append(url)
            if "openlibrary" in url:
                return fake_response(200, self.work)
            if "opac-search.pl" in url:
                r = fake_response(catalogue_status)
                r.text = self.rss
                return r
            m = re.search(r"/public/biblios/(\d+)/items", url)
            if m:
                if catalogue_status != 200:
                    return fake_response(catalogue_status)
                return fake_response(200, items.get(m.group(1), []))
            raise AssertionError(url)
        return fake

    def test_isbn10_to_13(self):
        from . import catalogues
        self.assertEqual(catalogues.isbn13("0385474547"), "9780385474542")
        self.assertEqual(catalogues.isbn13("996646363-1"), "9789966463630")

    def test_matching_uses_isbn_or_exact_title_and_author(self):
        from . import catalogues
        with mock.patch("core.catalogues.requests.get", side_effect=self._fake_get()), \
             mock.patch("core.services.requests.get", side_effect=self._fake_get()):
            cat, _ = catalogues.match_catalogue(self.STRATHMORE)
            work = catalogues.open_library_work(self.BOOK_KEY)
            ids = {r["biblio_id"] for r in catalogues.matching_records(catalogues.search_records(cat, work["title"]), work)}
        self.assertEqual(ids, {171, 3450, 52659, 192979})  # not the critical study, the World Bank report, or the Iraq book

    def test_live_available_at_strathmore(self):
        with mock.patch("core.catalogues.requests.get", side_effect=self._fake_get()), \
             mock.patch("core.services.requests.get", side_effect=self._fake_get()):
            a = services.catalogue_availability(self.STRATHMORE, self.BOOK_KEY)
        self.assertEqual((a["status"], a["source"]), ("Available", "catalogue"))
        self.assertEqual(a["copies"]["available"], 2)
        self.assertIn("live catalogue", a["basis"])
        self.assertRegex(a["record_url"], r"opac-detail\.pl\?biblionumber=(3450|52659)$")

    def test_all_copies_on_loan_is_unavailable(self):
        on_loan = {k: [dict(v[0], checked_out_date="2026-12-01")] for k, v in self.items.items()}
        with mock.patch("core.catalogues.requests.get", side_effect=self._fake_get(on_loan)), \
             mock.patch("core.services.requests.get", side_effect=self._fake_get(on_loan)):
            a = services.catalogue_availability(self.STRATHMORE, self.BOOK_KEY)
        self.assertEqual(a["status"], "Unavailable")
        self.assertIn("on loan", a["basis"])

    def test_catalogue_down_is_unknown_not_a_guess(self):
        with mock.patch("core.catalogues.requests.get", side_effect=self._fake_get(catalogue_status=503)), \
             mock.patch("core.services.requests.get", side_effect=self._fake_get(catalogue_status=503)):
            a = services.catalogue_availability(self.STRATHMORE, self.BOOK_KEY)
        self.assertEqual(a["status"], "Unknown")
        self.assertIn("didn't respond", a["basis"])

    def test_knls_search_blocked_gives_reasoned_unknown_without_requests(self):
        with mock.patch("core.catalogues.requests.get", side_effect=AssertionError("no call expected")), \
             mock.patch("core.services.requests.get", side_effect=AssertionError("no call expected")):
            a = services.catalogue_availability(self.KNLS_BURUBURU, self.BOOK_KEY)
        self.assertEqual(a["status"], "Unknown")
        self.assertIn("KNLS", a["basis"])

    def test_library_without_catalogue_is_unknown(self):
        a = services.catalogue_availability({"osm_id": "node/1", "name": "Westlands Community Library"}, self.BOOK_KEY)
        self.assertEqual(a["status"], "Unknown")

    @mock.patch("core.services.geocode", return_value=ORIGIN)
    @mock.patch("core.services.requests.post")
    def test_libraries_endpoint_shows_live_catalogue_status(self, post, _geo):
        post.return_value = fake_response(json_data={"elements": [
            {"type": "way", "id": 105267066, "center": {"lat": -1.3097, "lon": 36.8141}, "tags": {"name": "Strathmore University Library"}},
            {"type": "node", "id": 1, "lat": -1.2900, "lon": 36.8220, "tags": {"name": "Near Library"}},
        ]})
        with mock.patch("core.catalogues.requests.get", side_effect=self._fake_get()), \
             mock.patch("core.services.requests.get", side_effect=self._fake_get()):
            libs = {l["name"]: l for l in client_as().get("/api/libraries", {"location": "Nairobi", "book_key": self.BOOK_KEY}).data["libraries"]}
        self.assertEqual(libs["Strathmore University Library"]["availability"]["status"], "Available")
        self.assertEqual(libs["Near Library"]["availability"]["status"], "Unknown")



class AccountTests(TestCase):
    def setUp(self):
        cache.clear()

    def _signup(self, c=None, **over):
        body = {"name": "Wanjiku Kamau", "email": "Wanjiku@Example.com", "password": "Bookworm-Nairobi-77", "role": "requester"}
        body.update(over)
        return (c or APIClient()).post("/api/auth/signup", body, format="json")

    def test_signup_signs_in_with_role_and_normalised_email(self):
        c = APIClient()
        res = self._signup(c)
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual((res.data["user"]["role"], res.data["user"]["name"]), ("requester", "Wanjiku Kamau"))
        me = c.get("/api/auth/me").data["user"]
        self.assertEqual(me["username"], "wanjiku@example.com")

    def test_password_is_hashed_and_signin_works(self):
        from django.contrib.auth.models import User
        self._signup()
        u = User.objects.get(username="wanjiku@example.com")
        self.assertNotEqual(u.password, "Bookworm-Nairobi-77")
        self.assertTrue(u.password.startswith(("pbkdf2_", "argon2", "bcrypt")))
        ok = APIClient().post("/api/auth/signin", {"email": "WANJIKU@example.com", "password": "Bookworm-Nairobi-77"}, format="json")
        self.assertEqual(ok.status_code, 200)
        bad = APIClient().post("/api/auth/signin", {"email": "wanjiku@example.com", "password": "wrong-password"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("don't match", bad.data["error"])

    def test_duplicate_email_and_weak_password_rejected(self):
        self._signup()
        dup = self._signup(email="wanjiku@example.com")
        self.assertEqual(dup.status_code, 400)
        self.assertIn("already exists", dup.data["error"])
        weak = self._signup(email="other@example.com", password="12345678")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("Password", weak.data["error"])

    def test_reviewer_needs_valid_access_code(self):
        with self.settings(REVIEWER_ACCESS_CODE="lib-review-2026"):
            no = self._signup(role="reviewer", access_code="guess")
            self.assertEqual(no.status_code, 400)
            self.assertIn("access code", no.data["error"])
            yes = self._signup(role="reviewer", access_code="lib-review-2026")
            self.assertEqual(yes.data["user"]["role"], "reviewer")
        with self.settings(REVIEWER_ACCESS_CODE=""):
            off = self._signup(email="x@example.com", role="reviewer", access_code="anything")
            self.assertIn("isn't enabled", off.data["error"])

    def test_contributor_signup_is_open(self):
        self.assertEqual(self._signup(role="contributor").data["user"]["role"], "contributor")

    def test_signout(self):
        c = APIClient()
        self._signup(c)
        c.post("/api/auth/signout")
        self.assertIsNone(c.get("/api/auth/me").data["user"])

    def test_signin_attempts_are_rate_limited(self):
        c = APIClient()
        codes = [c.post("/api/auth/signin", {"email": "a@example.com", "password": "nope"}, format="json").status_code for _ in range(25)]
        self.assertIn(429, codes)


# ---------- cover identification ----------

IDENTIFY_FIX = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "openlibrary_identify.json")))


def _ol_from_fixture(url, params=None, **kwargs):
    """Answer Open Library searches with real recorded responses (unknown searches find nothing)."""
    return fake_response(json_data={"docs": IDENTIFY_FIX.get((params or {}).get("q", "").lower(), [])})


def _lines(*rows):
    return [{"text": t, "height": h, "y": y} for t, h, y in rows]


class CoverIdentifyTests(TestCase):
    """Text lines as read by the in-browser OCR from real-looking cover photos (see e2e/covers)."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def identify(self, lines):
        with mock.patch("core.services.requests.get", side_effect=_ol_from_fixture) as get:
            res = self.client.post("/api/books/identify", {"lines": lines}, format="json")
        return res, get

    def test_author_printed_larger_than_title_is_not_taken_as_the_title(self):
        res, _ = self.identify(_lines(("CHINUA", 120, 90), ("ACHEBE", 118, 230), ("Things Fall Apart", 58, 520),
                                      ("The classic novel of Africa", 24, 700)))
        self.assertEqual(res.status_code, 200)
        top = res.data["candidates"][0]
        self.assertEqual(top["key"], "/works/OL891786W")
        self.assertEqual(top["authors"], ["Chinua Achebe"])
        self.assertEqual(res.data["confidence"], "high")

    def test_title_split_over_lines_is_joined(self):
        res, _ = self.identify(_lines(("HALF OF A", 60, 200), ("YELLOW", 100, 300), ("SUN", 100, 420)))
        self.assertEqual(res.data["candidates"][0]["key"], "/works/OL5731542W")
        self.assertIn("HALF OF A YELLOW SUN", res.data["queries"])

    def test_blurbs_are_ignored_and_ocr_slips_tolerated(self):
        res, get = self.identify(_lines(("A remarkable debut The Washington Post", 22, 40), ("PURPLE", 110, 300),
                                        ("HIBISCUS", 110, 420), ("Chimamanda Ngozi Adichi", 34, 800)))
        self.assertEqual(res.data["candidates"][0]["key"], "/works/OL5731538W")
        searched = [c.kwargs["params"]["q"] for c in get.call_args_list]
        self.assertFalse(any("Washington" in q for q in searched))

    def test_accented_author_and_apostrophes_match(self):
        res, _ = self.identify(_lines(("NGUGI WA THIONG'", 30, 150), ("Weep Not", 70, 380), ("Child", 70, 470)))
        top = res.data["candidates"][0]
        self.assertEqual(top["key"], "/works/OL10245W")
        self.assertTrue(top["match"]["author_match"])

    def test_title_only_cover_is_a_possible_match_with_alternatives(self):
        res, _ = self.identify(_lines(("The River", 80, 300), ("Between", 80, 400)))
        self.assertEqual(res.data["candidates"][0]["key"], "/works/OL10246W")
        self.assertEqual(res.data["confidence"], "medium")
        self.assertGreater(len(res.data["candidates"]), 1)

    def test_nothing_matching_returns_no_candidates(self):
        res, _ = self.identify(_lines(("Zqxv Wplm", 80, 300)))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["candidates"], [])
        self.assertEqual(res.data["confidence"], "none")

    def test_bad_input_is_rejected(self):
        for body in ({}, {"lines": []}, {"lines": "Things Fall Apart"}, {"lines": [{"height": 3}]}):
            res = self.client.post("/api/books/identify", body, format="json")
            self.assertEqual(res.status_code, 400, body)

    def test_open_library_down_is_a_clear_502(self):
        with mock.patch("core.services.requests.get", side_effect=requests.ConnectionError()):
            res = self.client.post("/api/books/identify", {"lines": _lines(("Things Fall Apart", 60, 100))}, format="json")
        self.assertEqual(res.status_code, 502)
        self.assertIn("Open Library", res.data["error"])
