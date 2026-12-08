import secrets

from django.conf import settings
from django.db import models


class Profile(models.Model):
    """Role for a user. Demonstration accounts are seeded by migration 0002."""

    class Role(models.TextChoices):
        REQUESTER = "requester", "Reader"
        CONTRIBUTOR = "contributor", "Contributor"
        REVIEWER = "reviewer", "Reviewer"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.REQUESTER)
    is_demo = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.user.get_full_name() or self.user.username} ({self.role})"


class Availability(models.TextChoices):
    AVAILABLE = "Available"
    UNAVAILABLE = "Unavailable"


class Book(models.Model):
    """A book as returned by Open Library (stored when a request references it)."""

    open_library_key = models.CharField(max_length=64, unique=True)  # e.g. /works/OL891786W
    title = models.CharField(max_length=500)
    author = models.CharField(max_length=500, blank=True)  # blank = not returned by the source
    first_publication_year = models.PositiveIntegerField(null=True, blank=True)
    cover_url = models.URLField(max_length=500, blank=True)
    source_url = models.URLField(max_length=500)

    def __str__(self) -> str:
        return self.title


class Library(models.Model):
    """A library as returned by OpenStreetMap (stored when a request references it)."""

    osm_id = models.CharField(max_length=64, unique=True)  # e.g. node/123
    name = models.CharField(max_length=500)
    address = models.CharField(max_length=500, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    source_url = models.URLField(max_length=500)

    class Meta:
        verbose_name_plural = "libraries"

    def __str__(self) -> str:
        return self.name


def _new_reference() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
    return "AVR-" + "".join(secrets.choice(alphabet) for _ in range(6))


class AvailabilityRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "Pending"
        APPROVED = "Approved"

    reference = models.CharField(max_length=16, unique=True, default=_new_reference, editable=False)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="availability_requests")
    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="requests")
    library = models.ForeignKey(Library, on_delete=models.PROTECT, related_name="requests")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    # Set ONLY by an approved contribution, inside the approval transaction.
    confirmed_availability = models.CharField(max_length=16, choices=Availability.choices, blank=True)
    approved_contribution = models.OneToOneField(
        "Contribution", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One open request per reader, book and library (duplicate-submission protection).
            models.UniqueConstraint(
                fields=["requester", "book", "library"],
                condition=models.Q(status="Pending"),
                name="one_pending_request_per_reader_book_library",
            )
        ]

    def __str__(self) -> str:
        return f"{self.reference} {self.book} @ {self.library} [{self.status}]"


class Contribution(models.Model):
    class ReviewStatus(models.TextChoices):
        PENDING = "Pending"
        APPROVED = "Approved"
        REJECTED = "Rejected"

    class EvidenceType(models.TextChoices):
        SHELF_CHECK = "shelf_check", "Checked the shelf in person"
        STAFF = "staff", "Spoke with library staff"
        CATALOGUE_SCREEN = "catalogue_screen", "Saw it on the library's own catalogue terminal"
        OTHER = "other", "Other"

    request = models.ForeignKey(AvailabilityRequest, on_delete=models.CASCADE, related_name="contributions")
    contributor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="contributions")
    reported_availability = models.CharField(max_length=16, choices=Availability.choices)
    evidence_type = models.CharField(max_length=24, choices=EvidenceType.choices)
    evidence_notes = models.TextField()
    is_demo_evidence = models.BooleanField(default=True)  # This exercise uses fictional evidence.
    review_status = models.CharField(max_length=16, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="reviews"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["request", "contributor"],
                condition=models.Q(review_status="Pending"),
                name="one_pending_contribution_per_contributor",
            )
        ]


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    request = models.ForeignKey(AvailabilityRequest, on_delete=models.CASCADE, related_name="notifications")
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
