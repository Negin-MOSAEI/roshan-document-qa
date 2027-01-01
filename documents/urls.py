from django.urls import path

from . import views


urlpatterns = [
    path("ready/", views.readiness_check, name="readiness-check"),
    path("questions/<int:pk>/rating/", views.RatingView.as_view(), name="question-rating"),
    path("search/", views.SearchView.as_view(), name="search"),
    path("questions/", views.QuestionListView.as_view(), name="question-list"),
    path("questions/<int:pk>/", views.QuestionDetailView.as_view(), name="question-detail"),
    path(
        "health/",
        views.health_check,
        name="health-check"
    ),

    path(
        "documents/",
        views.DocumentListCreateView.as_view(),
        name="document-list"
    ),

    path(
        "documents/<int:pk>/",
        views.DocumentDetailView.as_view(),
        name="document-detail"
    ),
]
