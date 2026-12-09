"""End-to-end walk through scenarios A–H in headless Chromium against the running app."""
import io, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
from playwright.sync_api import sync_playwright, expect
from PIL import Image

BASE = "http://127.0.0.1:8001/"
SHOTS = os.path.join(HERE, "screenshots")
os.makedirs(SHOTS, exist_ok=True)
results = []


def ok(name, cond=True, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def cover_png(url):
    n = int(re.search(r"/id/(\d+)", url).group(1)) if "/id/" in url else 0
    colours = ["#2f4858", "#c8323c", "#6b8f71", "#d9a441", "#8a5a2b"]
    b = io.BytesIO(); Image.new("RGB", (180, 270), colours[n % 5]).save(b, "PNG"); return b.getvalue()


def tile():
    b = io.BytesIO(); Image.new("RGB", (256, 256), "#e8e3d9").save(b, "PNG"); return b.getvalue()


ACCOUNTS = {"amina": ("Amina Wanjiru", "requester"), "joy": ("Joy Achieng", "contributor"), "daniel": ("Daniel Kiprop", "reviewer")}
PASSWORD = "Bookworm-Nairobi-77"
REVIEWER_CODE = "e2e-reviewer-code"
created = set()


def sign_out(page):
    if page.locator(".account-btn .avatar").count():
        page.click(".account-btn")
        page.click(".menu-item:has-text('Sign out')")
        page.wait_for_selector("a.signin-link")


def sign_in(page, username, from_current=False):
    """First time: create the account through the sign-up form. Afterwards: sign in with email + password."""
    sign_out(page)
    name, role = ACCOUNTS[username]
    email = f"{username}@example.com"
    if username not in created:
        if not from_current:
            page.goto(BASE + "#/signup")
        page.wait_for_selector("#name")
        page.fill("#name", name); page.fill("#email", email); page.fill("#password", PASSWORD); page.fill("#confirm", PASSWORD)
        page.check(f"input[name=role][value={role}]")
        if role == "reviewer":
            page.fill("#access_code", "wrong-code")
            page.click("button[type=submit]")
            expect(page.locator(".field-error, .error").first).to_contain_text("access code")
            ok("Accounts: reviewer sign-up refused without the right access code")
            page.fill("#access_code", REVIEWER_CODE)
        page.click("button[type=submit]")
        expect(page.locator(".toast").last).to_contain_text("Welcome")
        created.add(username)
    else:
        page.goto(BASE + "#/signin")
        page.fill("#email", email); page.fill("#password", "not-my-password"); page.click("button[type=submit]")
        expect(page.locator(".error")).to_contain_text("don't match")
        page.fill("#password", PASSWORD); page.click("button[type=submit]")
        expect(page.locator(".toast").last).to_contain_text("Signed in as")
    page.wait_for_selector(".account-btn .avatar")


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # One featured cover returns 404 to prove the broken-link fallback.
    page.route("**/covers.openlibrary.org/**", lambda r: r.fulfill(status=404, body=b"") if "14337540" in r.request.url
               else r.fulfill(body=cover_png(r.request.url), content_type="image/png"))
    page.route("**/server.arcgisonline.com/**", lambda r: r.fulfill(body=tile(), content_type="image/png"))
    page.route("**/tile.openstreetmap.org/**", lambda r: r.fulfill(body=tile(), content_type="image/png"))
    page.route("**/fonts.g*/**", lambda r: r.abort())

    # ---------- A: book search ----------
    page.goto(BASE)
    page.wait_for_selector(".pick img")
    ok("Images: featured covers load from Open Library links",
       page.locator(".pick img").first.get_attribute("src").startswith("https://covers.openlibrary.org/b/id/"))
    try:
        page.wait_for_selector(".fan-right .nocover", timeout=8000)
        fell_back = True
    except Exception:
        fell_back = False
    ok("Images: broken cover link falls back to placeholder", fell_back)
    page.evaluate("window.__cover = document.querySelector('.fan-book img')")
    page.click("input[aria-label='Search by title, author or ISBN']"); page.keyboard.type("Thi", delay=60)
    ok("Typing: search box takes input and hero covers aren't rebuilt per keystroke",
       page.input_value("input[aria-label='Search by title, author or ISBN']") == "Thi" and page.evaluate("window.__cover === document.querySelector('.fan-book img')"))
    page.fill("input[aria-label='Search by title, author or ISBN']", "")
    page.screenshot(path=f"{SHOTS}/01_discover_empty.png")
    page.fill("input[aria-label='Search by title, author or ISBN']", "Things Fall Apart")
    page.wait_for_selector(".book-card")
    cards = page.locator(".book-card")
    first = cards.first
    ok("A: at most five results", cards.count() <= 5, f"{cards.count()} cards")
    ok("A: Chinua Achebe + 1958 from the API", "Chinua Achebe" in first.inner_text() and "1958" in first.inner_text())
    ok("A: result covers are Open Library image links", first.locator("img").get_attribute("src") == "https://covers.openlibrary.org/b/id/12816943-M.jpg")
    ok("A: source link", first.locator("a:has-text('Open Library')").get_attribute("href") == "https://openlibrary.org/works/OL891786W")
    page.screenshot(path=f"{SHOTS}/02_results.png", full_page=True)
    first.locator(".title-btn").click()
    expect(page.locator("dialog[open]")).to_contain_text("First published")
    page.screenshot(path=f"{SHOTS}/03_book_details.png")
    page.locator("dialog[open] button:has-text('Close')").click()

    # ---------- H: no matches, API failure + retry ----------
    page.fill("input[aria-label='Search by title, author or ISBN']", "qqqzzzxx nothing")
    expect(page.locator(".empty h3")).to_contain_text("No books matched")
    ok("H: no matching records empty state")
    page.check(".demo-switch input")
    page.fill("input[aria-label='Search by title, author or ISBN']", "Things Fall Apart")
    expect(page.locator(".error-state")).to_contain_text("couldn't retrieve book information")
    ok("H: Open Library failure shows clear error, no fake results", page.locator(".book-card").count() == 0)
    ok("H: retry action offered", page.locator(".error-state button:has-text('Try again')").is_visible())
    page.screenshot(path=f"{SHOTS}/04_api_failure.png")
    page.uncheck(".demo-switch input")
    page.click(".error-state button:has-text('Try again')")
    page.wait_for_selector(".book-card")
    ok("H: retry recovers once the source is back")

    # ---------- B: cover photo OCR ----------
    page.set_input_files("label.icon-btn input[type=file]", os.path.join(HERE, "not-an-image.pdf"))
    expect(page.locator(".cover-reader .error")).to_contain_text("JPG, PNG or WebP")
    ok("B/H: non-image upload rejected")
    page.locator(".cover-reader input[type=file]").set_input_files(os.path.join(HERE, "blank.jpg"))
    expect(page.locator(".cover-reader .error")).to_contain_text("couldn't read any text", timeout=60000)
    ok("H: unreadable cover handled")
    page.screenshot(path=f"{SHOTS}/05_unreadable.png")
    # A cover whose author's name is printed larger than the title: must still identify the book, not the author.
    page.locator(".cover-reader input[type=file]").set_input_files(os.path.join(HERE, "cover_author_larger.jpg"))
    page.wait_for_selector(".cr-candidate", timeout=60000)
    cand = page.locator(".cr-candidate").inner_text()
    ok("B: cover matched to the book, not the larger author name", "Things Fall Apart" in cand and "Chinua Achebe" in cand, cand.replace("\n", " | "))
    ok("B: image preview + replace", page.locator(".cr-preview img").is_visible() and page.locator("text=Replace photo").is_visible())
    page.screenshot(path=f"{SHOTS}/06_cover_matched.png")
    # Pale italic text on a mid-tone cover (needs the local-threshold pass).
    page.locator(".cover-reader input[type=file]").set_input_files(os.path.join(HERE, "cover_pale_text.jpg"))
    expect(page.locator(".cr-candidate")).to_contain_text("Weep not, child", timeout=60000)
    ok("B: pale-text cover identified (Weep Not, Child by Ngũgĩ)", "Ngũgĩ" in page.locator(".cr-candidate").inner_text())
    # The original sample cover; confirm it and check the search.
    page.locator(".cover-reader input[type=file]").set_input_files(os.path.join(HERE, "cover.jpg"))
    expect(page.locator(".cr-candidate")).to_contain_text("Things Fall Apart", timeout=60000)
    ok("B: editable title kept as a fallback", page.locator("#detected-title").is_visible())
    page.click("button:has-text('Yes, this one')")
    page.wait_for_function("document.querySelector(\"input[aria-label='Search by title, author or ISBN']\").value === 'Things Fall Apart Chinua Achebe'")
    page.wait_for_selector(".book-card")
    ok("B: confirmed book searched, real results shown", "Chinua Achebe" in page.locator(".book-card").first.inner_text())

    # ---------- C: libraries ----------
    page.locator(".book-card").first.locator("button:has-text('Find nearby')").click()
    page.wait_for_url("**#/libraries")
    page.fill("input[aria-label='Location']", "Westlands, Nairobi")
    page.click(".locbar button[type=submit]")
    page.wait_for_selector(".lib-card")
    libs = page.locator(".lib-card")
    lib_name = libs.first.locator("h3").inner_text()
    ok("C: real libraries found despite Nominatim 403 + Overpass 502 (fallbacks)", libs.count() >= 3, f"{libs.count()} libraries, nearest: {lib_name}")
    dists = [float(x) for x in page.locator(".lib-dist strong").all_inner_texts()]
    ok("C: sorted by distance, all ≤ 5 mi", dists == sorted(dists) and max(dists) <= 5, str(dists))
    strath = page.locator(".lib-card", has_text="Strathmore University Library")
    ok("C: live catalogue: Strathmore shows Available from its catalogue, with record link",
       "Available · live catalogue" in strath.inner_text() and strath.locator("a:has-text('catalogue')").get_attribute("href").startswith("https://opac.library.strathmore.edu/cgi-bin/koha/opac-detail.pl?biblionumber="))
    ok("C: no confirmation request offered where the catalogue answered", strath.locator("button:has-text('Request availability confirmation')").count() == 0)
    knls = page.locator(".lib-card", has_text="Kenya National Library Services Headquaters")
    ok("C: KNLS (search blocked) stays Unknown with the reason", knls.count() == 1 and "Unknown" in knls.inner_text() and "KNLS" in knls.inner_text())
    ok("C: other libraries Unknown (no permitted catalogue)", page.locator(".lib-card .badge.unknown").count() == libs.count() - 1)
    strath.scroll_into_view_if_needed()
    strath.screenshot(path=f"{SHOTS}/07b_live_catalogue_card.png")
    ok("C: source links + map", libs.first.locator("a:has-text('OpenStreetMap')").count() == 1 and page.locator(".leaflet-container").is_visible())
    page.screenshot(path=f"{SHOTS}/07_libraries.png", full_page=True)
    page.fill("input[aria-label='Location']", "Lake Turkana")
    page.click(".locbar button[type=submit]")
    expect(page.locator(".empty h3")).to_contain_text("No libraries within 5 miles")
    ok("H: no libraries within five miles")
    page.fill("input[aria-label='Location']", "Nowhere-at-all 123")  # Open-Meteo answers "no match" -> not found
    page.click(".locbar button[type=submit]")
    expect(page.locator(".error-state")).to_contain_text("couldn't find")
    ok("C: unknown location message")
    page.fill("input[aria-label='Location']", "Westlands, Nairobi")
    page.click(".locbar button[type=submit]")
    page.wait_for_selector(".lib-card")

    # ---------- D: request (needs sign-in) ----------
    page.locator(".lib-card").first.locator("button:has-text('Request availability confirmation')").click()
    page.wait_for_url("**#/signin")
    ok("D: signed-out user is sent to sign in")
    page.click("a:has-text('Create an account')")
    sign_in(page, "amina", from_current=True)
    page.wait_for_url("**#/libraries")
    ok("Accounts: real sign-up, then back to the same page with results restored", page.locator(".lib-card").first.is_visible() or page.wait_for_selector(".lib-card"))
    page.wait_for_selector(".lib-card button:has-text('Request availability confirmation')")
    page.locator(".lib-card").first.locator("button:has-text('Request availability confirmation')").click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("Your availability confirmation request has been submitted")
    ref = dlg.locator("code").inner_text()
    ok("D: unique request ID + Pending", re.fullmatch(r"AVR-[A-Z2-9]{6}", ref) is not None and "Pending" in dlg.inner_text(), ref)
    page.screenshot(path=f"{SHOTS}/08_request_submitted.png")
    dlg.locator("button:has-text('Keep browsing')").click()
    expect(page.locator(".lib-card").first).to_contain_text(f"Your request {ref} is pending")
    ok("D: duplicate protected (button replaced by pending link)")
    page.click("nav >> text=My Requests")
    expect(page.locator(".req-card").first).to_contain_text(ref)
    ok("D: visible under My Requests")
    page.screenshot(path=f"{SHOTS}/09_my_requests.png")

    # access control in UI (server enforces too — covered by unit tests)
    page.goto(BASE + "#/review")
    expect(page.locator(".empty h3")).to_contain_text("isn't available for your account")
    ok("Security: reader can't open reviewer view")
    status = page.evaluate("fetch('/api/reviews').then(r => r.status)")
    ok("Security: reviewer API refuses reader", status == 403, f"HTTP {status}")

    # ---------- E: contributor ----------
    sign_in(page, "joy")
    page.goto(BASE + "#/contribute")
    card = page.locator(".req-card", has_text=ref)
    card.locator("button:has-text('Report availability')").click()
    page.click("button:has-text('Submit report for review')")
    ok("E: form validation", page.locator(".field-error").count() == 3)
    page.click(".seg label:has-text('Not available')")
    page.click("button:has-text('Use sample demonstration evidence')")
    page.screenshot(path=f"{SHOTS}/10_contributor_form.png", full_page=True)
    page.click("button:has-text('Submit report for review')")
    expect(page.locator(".req-card", has_text=ref)).to_contain_text("under review")
    ok("E: contribution saved, awaiting review")

    # ---------- H/F: reviewer rejects, then approves a second report ----------
    sign_in(page, "daniel")
    page.goto(BASE + "#/review")
    rc = page.locator(".review-card", has_text=ref)
    ok("F: reviewer sees book, library, evidence, demo label", "Demonstration data" in rc.inner_text() and "Unavailable" in rc.inner_text())
    page.screenshot(path=f"{SHOTS}/11_review_queue.png", full_page=True)
    rc.locator("input").fill("Evidence too vague")
    rc.locator("button:has-text('Reject')").click()
    expect(page.locator(".toast").last).to_contain_text("stays open")
    ok("H: rejected contribution")

    sign_in(page, "amina")
    page.goto(BASE + f"#/requests/{ref}")
    expect(page.locator(".outcome")).to_contain_text("Unknown")
    ok("H: rejected info not shown as confirmed; request still Pending", "Pending" in page.locator(".section-head").inner_text())

    sign_in(page, "joy")
    page.goto(BASE + "#/contribute")
    page.locator(".req-card", has_text=ref).locator("button:has-text('Report availability')").click()
    page.click(".seg label:has-text('On the shelf')")
    page.select_option("#etype", "shelf_check")
    page.fill("#enotes", "DEMO EVIDENCE (fictional): one copy on the shelf, call number 823.914 ACH.")
    page.click("button:has-text('Submit report for review')")
    expect(page.locator(".req-card", has_text=ref)).to_contain_text("under review")

    # pending report must not leak as confirmed
    sign_in(page, "amina")
    page.goto(BASE + "#/libraries")
    page.click(".locbar button[type=submit]")
    page.wait_for_selector(".lib-card")
    ok("H: pending contribution still shows Unknown", "Unknown" in page.locator(".lib-card").first.inner_text())

    sign_in(page, "daniel")
    page.goto(BASE + "#/review")
    rc = page.locator(".review-card", has_text=ref)
    rc.locator("button:has-text('Approve')").click()
    expect(page.locator(".toast").last).to_contain_text("has been notified")
    page.click(".tabs button:has-text('Approved')")
    expect(page.locator(".review-card", has_text=ref)).to_contain_text("Approved by Daniel Kiprop")
    ok("F: approved, reviewer + timestamp recorded")

    # ---------- G: notification ----------
    sign_in(page, "amina")
    expect(page.locator(".bell .count")).to_have_text("1")
    ok("G: unread indicator for requester")
    page.click(".bell")
    n = page.locator(".notif-card").first
    ok("G: message names book, library, ID, contributor-reported", all(s in n.inner_text() for s in ["Things Fall Apart", lib_name, ref, "contributor reported"]))
    page.screenshot(path=f"{SHOTS}/12_notifications.png")
    n.locator("button:has-text('View request')").click()
    page.wait_for_url(f"**#/requests/{ref}")
    expect(page.locator(".outcome")).to_contain_text("Reported available")
    ok("G: opens request; Approved + contributor-reported availability", "Approved" in page.locator(".section-head").inner_text())
    page.screenshot(path=f"{SHOTS}/13_request_approved.png", full_page=True)
    expect(page.locator(".bell .count")).to_have_count(0)
    ok("G: marked read")

    page.goto(BASE + "#/libraries")
    page.click(".locbar button[type=submit]")
    page.wait_for_selector(".lib-card")
    ok("F: library list reflects approved contributor-reported availability",
       "Available · contributor-reported" in page.locator(".lib-card").first.inner_text())
    page.screenshot(path=f"{SHOTS}/14_libraries_after_approval.png", full_page=True)

    # ---------- responsive ----------
    m = browser.new_context(viewport={"width": 390, "height": 844}, storage_state=ctx.storage_state())
    mp = m.new_page()
    mp.route("**/covers.openlibrary.org/**", lambda r: r.fulfill(body=cover_png(r.request.url), content_type="image/png"))
    mp.route("**/server.arcgisonline.com/**", lambda r: r.fulfill(body=tile(), content_type="image/png"))
    mp.route("**/tile.openstreetmap.org/**", lambda r: r.fulfill(body=tile(), content_type="image/png"))
    mp.route("**/fonts.g*/**", lambda r: r.abort())
    mp.goto(BASE); mp.wait_for_timeout(500)
    mp.screenshot(path=f"{SHOTS}/15_mobile_discover.png")
    mp.evaluate("sessionStorage.setItem('selectedBook', JSON.stringify({key:'/works/OL891786W',title:'Things Fall Apart',authors:['Chinua Achebe'],first_publish_year:1958,cover_url:'https://covers.openlibrary.org/b/id/12816943-M.jpg',source_url:'https://openlibrary.org/works/OL891786W'})); sessionStorage.setItem('lastLocation', JSON.stringify('Westlands, Nairobi'))")
    mp.goto(BASE + "#/libraries"); mp.reload(); mp.click(".locbar button[type=submit]"); mp.wait_for_selector(".lib-card")
    overflow = mp.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    ok("Responsive: no horizontal overflow on mobile", not overflow)
    mp.screenshot(path=f"{SHOTS}/16_mobile_libraries.png", full_page=True)

    ok("Footer: product footer, no old data-source sentence", page.locator(".site-footer h4").count() == 2 and "demonstration evidence" not in page.locator(".site-footer").inner_text())
    ok("Map: Esri basemap tiles requested (no CARTO / OSM tile servers)", page.evaluate("(() => { const n = performance.getEntriesByType('resource').map(e => e.name); return n.some(u => u.includes('server.arcgisonline.com')) && !n.some(u => u.includes('cartocdn') || u.includes('tile.openstreetmap.org')); })()"))
    ok("No JavaScript errors", not errors, "; ".join(errors[:3]))
    browser.close()

failed = [r for r in results if not r[1]]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
