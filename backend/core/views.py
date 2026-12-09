import logging
import re
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from . import identify as cover_identify
from . import services
from .models import AvailabilityRequest, Book, Contribution, Library, Notification, Profile
from .permissions import IsContributor, IsReviewer, IsSignedIn, role_of
from .serializers import (
    AvailabilityRequestSerializer, ContributionInput, CreateRequestInput, NotificationSerializer,
    ReviewQueueSerializer, SignupInput, display_name,
)

User = get_user_model()
log = logging.getLogger("core.sources")


def frontend_index(request):
    try:
        return HttpResponse(render_to_string("index.html", request=request))
    except TemplateDoesNotExist:
        return HttpResponse(
            "Frontend not built. Run `npm run build` in frontend/, or use the Vite dev server on :5173.",
            content_type="text/plain",
        )


def _outage(request) -> bool:
    return settings.ALLOW_OUTAGE_SIMULATION and request.query_params.get("simulate_outage") in ("1", "true")


def _source_error(exc: services.SourceError, what: str, simulated: bool):
    log.warning("External source failed: %s", exc)
    return Response(
        {
            "error": f"We couldn't retrieve {what} right now. {exc.source} isn't responding ({exc.detail}).",
            "source": exc.source,
            "simulated_outage": simulated,
            "retryable": True,
        },
        status=status.HTTP_502_BAD_GATEWAY,
    )


def _user_payload(user):
    if not user.is_authenticated:
        return None
    return {
        "id": user.id, "username": user.username, "name": display_name(user), "role": role_of(user),
        "unread_notifications": Notification.objects.filter(user=user, is_read=False).count(),
    }


# ---------- health check (used by the host to know the app is up) ----------

@api_view(["GET"])
def health(request):
    from django.db import connection
    try:
        connection.ensure_connection()
        return Response({"status": "ok"})
    except Exception:  # noqa: BLE001
        return Response({"status": "database unavailable"}, status=503)


# ---------- accounts: sign up / sign in ----------

class AuthRateThrottle(SimpleRateThrottle):
    """Limits sign-up/sign-in attempts per client IP (rate: REST_FRAMEWORK DEFAULT_THROTTLE_RATES['auth'])."""

    scope = "auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["GET"])
@ensure_csrf_cookie
def me(request):
    return Response({
        "user": _user_payload(request.user),
        "outage_simulation_available": settings.ALLOW_OUTAGE_SIMULATION,
        "reviewer_signup_enabled": bool(settings.REVIEWER_ACCESS_CODE),
    })


@api_view(["POST"])
@throttle_classes([AuthRateThrottle])
def signup(request):
    data = SignupInput(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    first, _, last = v["name"].partition(" ")
    with transaction.atomic():
        user = User.objects.create_user(username=v["email"], email=v["email"], password=v["password"],
                                        first_name=first[:150], last_name=last[:150])
        Profile.objects.create(user=user, role=v["role"], is_demo=False)
    login(request, user)
    return Response({"user": _user_payload(user)}, status=201)


@api_view(["POST"])
@throttle_classes([AuthRateThrottle])
def signin(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    user = authenticate(request, username=email, password=password) if email and password else None
    if user is None or not hasattr(user, "profile"):
        return Response({"error": "That email and password don't match an account."}, status=400)
    login(request, user)
    return Response({"user": _user_payload(user)})


@api_view(["POST"])
def signout(request):
    logout(request)
    return Response({"user": None})


# ---------- books (Open Library) ----------

@api_view(["GET"])
def books(request):
    q = (request.query_params.get("q") or "").strip()[:200]
    isbn = re.sub(r"[^0-9Xx]", "", request.query_params.get("isbn") or "")
    if not isbn and len(q) < 3:
        return Response({"error": "Enter at least 3 characters."}, status=400)
    simulated = _outage(request)
    try:
        results = services.search_books(query=q, isbn=isbn, simulate_failure=simulated)
    except services.SourceError as exc:
        return _source_error(exc, "book information", simulated)
    return Response({"query": q, "isbn": isbn or None, "source": "Open Library", "results": results})


class IdentifyRateThrottle(SimpleRateThrottle):
    """Each identification runs several Open Library searches, so cap it per client IP."""

    scope = "identify"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["POST"])
@throttle_classes([IdentifyRateThrottle])
def identify_book(request):
    """Match the text read from a cover photo (all lines, with their sizes) to Open Library works."""
    raw = request.data.get("lines") if isinstance(request.data, dict) else None
    if not isinstance(raw, list) or not raw:
        return Response({"error": "Send the text lines read from the cover."}, status=400)
    lines = [l for l in raw[:40] if isinstance(l, dict) and isinstance(l.get("text"), str)]
    if not lines:
        return Response({"error": "Send the text lines read from the cover."}, status=400)
    simulated = _outage(request)
    try:
        if simulated:
            services.search_books(query="simulated", simulate_failure=True)
        result = cover_identify.identify(lines)
    except services.SourceError as exc:
        return _source_error(exc, "book information", simulated)
    return Response({"source": "Open Library", **result})


# ---------- libraries (OpenStreetMap) ----------

def _availability_for(book_key: str, osm_ids: list[str], user) -> dict:
    """Approved contributor reports + the signed-in reader's own open requests, keyed by library."""
    out = {}
    if not book_key:
        return out
    approved = (
        AvailabilityRequest.objects.filter(book__open_library_key=book_key, library__osm_id__in=osm_ids,
                                           status=AvailabilityRequest.Status.APPROVED)
        .select_related("library", "approved_contribution").order_by("-updated_at")
    )
    for r in approved:
        out.setdefault(r.library.osm_id, {})["approved"] = r
    if user.is_authenticated:
        mine = AvailabilityRequest.objects.filter(
            requester=user, book__open_library_key=book_key, library__osm_id__in=osm_ids,
            status=AvailabilityRequest.Status.PENDING,
        ).select_related("library")
        for r in mine:
            out.setdefault(r.library.osm_id, {})["my_pending"] = r.reference
    return out


@api_view(["GET"])
def libraries(request):
    location = (request.query_params.get("location") or "").strip()[:200]
    book_key = (request.query_params.get("book_key") or "").strip()
    lat, lon = request.query_params.get("lat"), request.query_params.get("lon")
    simulated = _outage(request)
    radius = settings.SEARCH_RADIUS_MILES

    if lat and lon:
        try:
            origin = {"lat": float(lat), "lon": float(lon), "label": "Your current location"}
            if not (-90 <= origin["lat"] <= 90 and -180 <= origin["lon"] <= 180):
                raise ValueError
        except ValueError:
            return Response({"error": "Invalid coordinates."}, status=400)
    elif location:
        try:
            origin = services.geocode(location)
        except services.SourceError as exc:
            log.warning("Geocoding failed for %r: %s", location, exc.detail)
            return Response({
                "error": (f"We couldn't look up “{location}” right now because the location services aren't responding. "
                          "Try again shortly, or use “Use my current location”."),
                "source": exc.source, "retryable": True,
            }, status=status.HTTP_502_BAD_GATEWAY)
        if origin is None:
            return Response({"error": f"We couldn't find “{location}”. Try a street, area or town name."}, status=404)
    else:
        return Response({"error": "Enter a location."}, status=400)

    try:
        found = services.find_libraries(origin["lat"], origin["lon"], radius, simulate_failure=simulated)
    except services.SourceError as exc:
        log.warning("Library search failed: %s", exc.detail)
        return Response({
            "error": "We couldn't retrieve nearby libraries right now because OpenStreetMap's library directory is busy or "
                     "not responding. Please try again in a minute.",
            "source": exc.source, "simulated_outage": simulated, "retryable": True,
        }, status=status.HTTP_502_BAD_GATEWAY)

    extra = _availability_for(book_key, [l["osm_id"] for l in found], request.user)
    # Live catalogue checks only run for libraries inside the radius that belong to a permitted catalogue.
    with ThreadPoolExecutor(max_workers=4) as pool:
        live = list(pool.map(lambda lib: services.catalogue_availability(lib, book_key), found))
    for lib, catalogue in zip(found, live):
        info = extra.get(lib["osm_id"], {})
        approved = info.get("approved")
        if catalogue.get("source") == "catalogue":
            lib["availability"] = catalogue          # live catalogue data is the most reliable source
        elif approved:
            lib["availability"] = {
                "status": approved.confirmed_availability,
                "source": "contributor",
                "basis": "Reported by a contributor and approved by a reviewer.",
                "request_reference": approved.reference,
                "confirmed_at": approved.updated_at,
            }
        else:
            lib["availability"] = catalogue
        lib["my_pending_request"] = info.get("my_pending")

    return Response({"origin": origin, "radius_miles": radius, "libraries": found})


# ---------- availability requests ----------

def _request_qs():
    return AvailabilityRequest.objects.select_related("book", "library", "requester").prefetch_related(
        Prefetch("contributions", queryset=Contribution.objects.select_related("contributor", "reviewed_by"))
    )


@api_view(["POST"])
@permission_classes([IsSignedIn])
def create_request(request):
    data = CreateRequestInput(data=request.data)
    data.is_valid(raise_exception=True)
    b, l = data.validated_data["book"], data.validated_data["library"]

    with transaction.atomic():
        book, _ = Book.objects.update_or_create(
            open_library_key=b["key"],
            defaults={
                "title": b["title"], "author": ", ".join(b.get("authors") or []),
                "first_publication_year": b.get("first_publish_year"),
                "cover_url": b.get("cover_url") or "", "source_url": b["source_url"],
            },
        )
        library, _ = Library.objects.update_or_create(
            osm_id=l["osm_id"],
            defaults={"name": l["name"], "address": l.get("address") or "", "latitude": l["latitude"],
                      "longitude": l["longitude"], "source_url": l["source_url"]},
        )
        if AvailabilityRequest.objects.filter(book=book, library=library, status=AvailabilityRequest.Status.APPROVED).exists():
            return Response({"error": "Availability for this book at this library has already been confirmed."}, status=409)
        existing = AvailabilityRequest.objects.filter(
            requester=request.user, book=book, library=library, status=AvailabilityRequest.Status.PENDING
        ).first()
        if existing:
            return Response({"error": f"You already have an open request for this ({existing.reference}).",
                             "reference": existing.reference}, status=409)
        try:
            with transaction.atomic():
                obj = AvailabilityRequest.objects.create(requester=request.user, book=book, library=library)
        except IntegrityError:  # double-click race
            return Response({"error": "You already have an open request for this."}, status=409)

    return Response(AvailabilityRequestSerializer(_request_qs().get(pk=obj.pk)).data, status=201)


@api_view(["GET"])
@permission_classes([IsSignedIn])
def my_requests(request):
    qs = _request_qs().filter(requester=request.user)
    return Response(AvailabilityRequestSerializer(qs, many=True).data)


@api_view(["GET"])
@permission_classes([IsSignedIn])
def request_detail(request, reference: str):
    obj = get_object_or_404(_request_qs(), reference=reference)
    if obj.requester_id != request.user.id and role_of(request.user) not in ("contributor", "reviewer"):
        raise PermissionDenied("You can only view your own requests.")
    return Response(AvailabilityRequestSerializer(obj).data)


# ---------- contributors ----------

@api_view(["GET"])
@permission_classes([IsContributor])
def open_requests(request):
    qs = _request_qs().filter(status=AvailabilityRequest.Status.PENDING).order_by("created_at")
    data = AvailabilityRequestSerializer(qs, many=True).data
    for item in data:
        item["i_have_pending_report"] = any(
            c["review_status"] == "Pending" and c["contributor_name"] == display_name(request.user)
            for c in item["contributions"]
        )
    return Response(data)


@api_view(["POST"])
@permission_classes([IsContributor])
def contribute(request, reference: str):
    payload = ContributionInput(data=request.data)
    payload.is_valid(raise_exception=True)
    with transaction.atomic():
        req = get_object_or_404(AvailabilityRequest.objects.select_for_update(), reference=reference)
        if req.status != AvailabilityRequest.Status.PENDING:
            return Response({"error": f"{req.reference} has already been resolved."}, status=409)
        if req.contributions.filter(contributor=request.user, review_status=Contribution.ReviewStatus.PENDING).exists():
            return Response({"error": "You already have a report awaiting review for this request."}, status=409)
        try:
            with transaction.atomic():
                Contribution.objects.create(request=req, contributor=request.user, is_demo_evidence=True,
                                            **payload.validated_data)
        except IntegrityError:
            return Response({"error": "You already have a report awaiting review for this request."}, status=409)
    # The request stays Pending and public availability is unchanged until a reviewer approves.
    return Response(AvailabilityRequestSerializer(_request_qs().get(pk=req.pk)).data, status=201)


# ---------- reviewers ----------

@api_view(["GET"])
@permission_classes([IsReviewer])
def review_queue(request):
    status_filter = request.query_params.get("status", "Pending")
    if status_filter not in ("Pending", "Approved", "Rejected"):
        status_filter = "Pending"
    qs = (Contribution.objects.filter(review_status=status_filter)
          .select_related("contributor", "reviewed_by", "request__book", "request__library", "request__requester"))
    qs = qs.order_by("created_at") if status_filter == "Pending" else qs.order_by("-reviewed_at")
    return Response(ReviewQueueSerializer(qs, many=True).data)


@api_view(["POST"])
@permission_classes([IsReviewer])
def review_contribution(request, pk: int, decision: str):
    note = (request.data.get("note") or "").strip()[:500]
    with transaction.atomic():
        contribution = get_object_or_404(
            Contribution.objects.select_for_update().select_related("request"), pk=pk
        )
        req = AvailabilityRequest.objects.select_for_update().select_related("book", "library").get(pk=contribution.request_id)
        if contribution.review_status != Contribution.ReviewStatus.PENDING:
            return Response({"error": f"This report was already {contribution.review_status.lower()}."}, status=409)
        if contribution.contributor_id == request.user.id:
            return Response({"error": "You can't review your own report."}, status=403)

        contribution.reviewed_by = request.user
        contribution.reviewed_at = timezone.now()
        contribution.review_note = note

        if decision == "approve":
            if req.status != AvailabilityRequest.Status.PENDING:
                return Response({"error": f"{req.reference} has already been resolved."}, status=409)
            contribution.review_status = Contribution.ReviewStatus.APPROVED
            contribution.save()
            req.status = AvailabilityRequest.Status.APPROVED
            req.confirmed_availability = contribution.reported_availability
            req.approved_contribution = contribution
            req.save()
            # Close any other reports still waiting on this request.
            req.contributions.filter(review_status=Contribution.ReviewStatus.PENDING).exclude(pk=contribution.pk).update(
                review_status=Contribution.ReviewStatus.REJECTED, reviewed_by=request.user,
                reviewed_at=contribution.reviewed_at, review_note="Closed: another report was approved.",
            )
            verb = "is available" if contribution.reported_availability == "Available" else "is not available"
            Notification.objects.create(
                user=req.requester, request=req,
                message=(f"Your request {req.reference} to confirm the availability of {req.book.title} at "
                         f"{req.library.name} has been reviewed and approved. A contributor reported that the book "
                         f"{verb}. (Contributor-reported, not a live catalogue check.)"),
            )
        else:
            contribution.review_status = Contribution.ReviewStatus.REJECTED
            contribution.save()
            # Request stays Pending; confirmed availability is untouched; no approval notification.

    req.refresh_from_db()
    return Response({"contribution_id": contribution.pk, "review_status": contribution.review_status,
                     "request": AvailabilityRequestSerializer(_request_qs().get(pk=req.pk)).data})


# ---------- notifications ----------

@api_view(["GET"])
@permission_classes([IsSignedIn])
def notifications(request):
    qs = Notification.objects.filter(user=request.user).select_related("request")
    return Response({"unread": qs.filter(is_read=False).count(), "items": NotificationSerializer(qs, many=True).data})


@api_view(["POST"])
@permission_classes([IsSignedIn])
def notification_read(request, pk: int):
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    n.is_read = request.data.get("is_read", True) is not False
    n.save(update_fields=["is_read"])
    return Response(NotificationSerializer(n).data)


@api_view(["POST"])
@permission_classes([IsSignedIn])
def notifications_read_all(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return Response({"unread": 0})
