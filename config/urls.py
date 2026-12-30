from documents.workspace import workspace
from django.contrib import admin
from django.urls import include, path


urlpatterns = [
    path("", workspace, name="workspace"),
    path("answers/<int:pk>/", workspace, name="answer"),
    path("admin/", admin.site.urls),
    path("api/", include("documents.urls")),
]
