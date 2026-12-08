from rest_framework.permissions import BasePermission


def role_of(user) -> str | None:
    if not user or not user.is_authenticated:
        return None
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


class HasRole(BasePermission):
    """Server-side role check. Hiding buttons in the UI is not relied on."""

    roles: tuple[str, ...] = ()
    message = "You don't have permission to do this."

    def has_permission(self, request, view):
        return role_of(request.user) in self.roles


class IsSignedIn(HasRole):
    roles = ("requester", "contributor", "reviewer")
    message = "Please sign in first."


class IsContributor(HasRole):
    roles = ("contributor",)
    message = "Only contributor accounts can submit availability reports."


class IsReviewer(HasRole):
    roles = ("reviewer",)
    message = "Only reviewer accounts can approve or reject reports."
