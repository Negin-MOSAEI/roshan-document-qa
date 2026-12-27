from django.http import JsonResponse
from django.views.decorators.http import require_GET
from rest_framework import generics
from rest_framework.permissions import DjangoModelPermissions

from .models import Document
from .serializers import DocumentSerializer


@require_GET
def health_check(request):
    return JsonResponse({
        "status": "ok",
        "service": "Roshan Document QA"
    })


class DocumentPermissions(DjangoModelPermissions):
    """Apply the same model permissions to reads and writes as in Admin."""

    perms_map = {
        **DjangoModelPermissions.perms_map,
        "GET": ["documents.view_document"],
        "HEAD": ["documents.view_document"],
    }


class DocumentListCreateView(generics.ListCreateAPIView):
    permission_classes = [DocumentPermissions]
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class DocumentDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [DocumentPermissions]
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
