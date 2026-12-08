from django.contrib import admin

from .models import AvailabilityRequest, Book, Contribution, Library, Notification, Profile


class ContributionInline(admin.TabularInline):
    model = Contribution
    fk_name = "request"
    extra = 0


@admin.register(AvailabilityRequest)
class AvailabilityRequestAdmin(admin.ModelAdmin):
    list_display = ["reference", "book", "library", "requester", "status", "confirmed_availability", "created_at"]
    list_filter = ["status"]
    inlines = [ContributionInline]


admin.site.register([Profile, Book, Library, Contribution, Notification])
