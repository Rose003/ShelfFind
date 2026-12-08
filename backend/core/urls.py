from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health),
    path("auth/me", views.me),
    path("auth/demo-accounts", views.demo_accounts),
    path("auth/login", views.demo_login),
    path("auth/logout", views.demo_logout),
    path("books", views.books),
    path("libraries", views.libraries),
    path("requests", views.create_request),
    path("requests/mine", views.my_requests),
    path("requests/open", views.open_requests),
    path("requests/<str:reference>", views.request_detail),
    path("requests/<str:reference>/contributions", views.contribute),
    path("reviews", views.review_queue),
    path("reviews/<int:pk>/approve", views.review_contribution, {"decision": "approve"}),
    path("reviews/<int:pk>/reject", views.review_contribution, {"decision": "reject"}),
    path("notifications", views.notifications),
    path("notifications/read-all", views.notifications_read_all),
    path("notifications/<int:pk>/read", views.notification_read),
]
