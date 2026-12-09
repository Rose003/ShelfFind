from rest_framework import serializers

from .models import AvailabilityRequest, Book, Contribution, Library, Notification


def display_name(user) -> str:
    return user.get_full_name() or user.username


class BookSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ["open_library_key", "title", "author", "first_publication_year", "cover_url", "source_url"]


class LibrarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Library
        fields = ["osm_id", "name", "address", "latitude", "longitude", "source_url"]


# ---------- input validation for creating a request ----------

class BookInput(serializers.Serializer):
    key = serializers.RegexField(r"^/works/OL\d+W$", max_length=64)
    title = serializers.CharField(max_length=500)
    authors = serializers.ListField(child=serializers.CharField(max_length=200), required=False, default=list)
    first_publish_year = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=3000)
    cover_url = serializers.URLField(required=False, allow_null=True, allow_blank=True, max_length=500)
    source_url = serializers.URLField(max_length=500)

    def validate_source_url(self, v):
        if not v.startswith("https://openlibrary.org/"):
            raise serializers.ValidationError("Must be an Open Library link.")
        return v


class LibraryInput(serializers.Serializer):
    osm_id = serializers.RegexField(r"^(node|way|relation)/\d+$", max_length=64)
    name = serializers.CharField(max_length=500)
    address = serializers.CharField(max_length=500, required=False, allow_null=True, allow_blank=True)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    source_url = serializers.URLField(max_length=500)

    def validate_source_url(self, v):
        if not v.startswith("https://www.openstreetmap.org/"):
            raise serializers.ValidationError("Must be an OpenStreetMap link.")
        return v


class CreateRequestInput(serializers.Serializer):
    book = BookInput()
    library = LibraryInput()


# ---------- output ----------

class ContributionSerializer(serializers.ModelSerializer):
    contributor_name = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()
    evidence_type_label = serializers.CharField(source="get_evidence_type_display", read_only=True)

    class Meta:
        model = Contribution
        fields = [
            "id", "contributor_name", "reported_availability", "evidence_type", "evidence_type_label",
            "evidence_notes", "is_demo_evidence", "review_status", "reviewed_by_name", "reviewed_at",
            "review_note", "created_at",
        ]

    def get_contributor_name(self, obj):
        return display_name(obj.contributor)

    def get_reviewed_by_name(self, obj):
        return display_name(obj.reviewed_by) if obj.reviewed_by else None


class AvailabilityRequestSerializer(serializers.ModelSerializer):
    book = BookSerializer()
    library = LibrarySerializer()
    requester_name = serializers.SerializerMethodField()
    contributions = serializers.SerializerMethodField()
    awaiting_review = serializers.SerializerMethodField()

    class Meta:
        model = AvailabilityRequest
        fields = [
            "reference", "status", "confirmed_availability", "book", "library", "requester_name",
            "awaiting_review", "contributions", "created_at", "updated_at",
        ]

    def get_requester_name(self, obj):
        return display_name(obj.requester)

    def get_contributions(self, obj):
        return ContributionSerializer(obj.contributions.all(), many=True).data

    def get_awaiting_review(self, obj):
        return any(c.review_status == "Pending" for c in obj.contributions.all())


class ContributionInput(serializers.Serializer):
    reported_availability = serializers.ChoiceField(choices=["Available", "Unavailable"])
    evidence_type = serializers.ChoiceField(choices=Contribution.EvidenceType.choices)
    evidence_notes = serializers.CharField(min_length=10, max_length=2000, trim_whitespace=True)


class ReviewQueueSerializer(ContributionSerializer):
    request = serializers.SerializerMethodField()

    class Meta(ContributionSerializer.Meta):
        fields = ContributionSerializer.Meta.fields + ["request"]

    def get_request(self, obj):
        r = obj.request
        return {
            "reference": r.reference, "status": r.status, "requester_name": display_name(r.requester),
            "book": BookSerializer(r.book).data, "library": LibrarySerializer(r.library).data,
            "created_at": r.created_at,
        }


class NotificationSerializer(serializers.ModelSerializer):
    request_reference = serializers.CharField(source="request.reference", read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "request_reference", "message", "is_read", "created_at"]


class SignupInput(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(min_length=8, max_length=128, write_only=True, trim_whitespace=False)
    role = serializers.ChoiceField(choices=["requester", "contributor", "reviewer"])
    access_code = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate_email(self, v):
        from django.contrib.auth import get_user_model
        v = v.strip().lower()
        if get_user_model().objects.filter(username__iexact=v).exists():
            raise serializers.ValidationError("An account with this email already exists. Sign in instead.")
        return v

    def validate(self, attrs):
        import hmac
        from django.conf import settings
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError as DjangoValidationError
        from django.contrib.auth import get_user_model

        if attrs["role"] == "reviewer":
            code = settings.REVIEWER_ACCESS_CODE
            given = (attrs.get("access_code") or "").strip()
            if not code:
                raise serializers.ValidationError({"access_code": "Reviewer sign-up isn't enabled on this site."})
            if not hmac.compare_digest(given.encode(), code.encode()):
                raise serializers.ValidationError({"access_code": "That reviewer access code isn't valid."})
        probe = get_user_model()(username=attrs["email"], email=attrs["email"], first_name=attrs["name"])
        try:
            validate_password(attrs["password"], user=probe)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs
