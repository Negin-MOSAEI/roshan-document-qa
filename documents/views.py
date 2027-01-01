from django.http import JsonResponse
from django.views.decorators.http import require_GET
from rest_framework import generics
from rest_framework.permissions import BasePermission, DjangoModelPermissions
from rest_framework.views import APIView
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from .models import Document, Question
from .serializers import DocumentSerializer, QuestionSerializer, ScopeSerializer
from .qa import ModelUnavailable, respond
from .retrieval import search
from .readiness import check_dependencies


@require_GET
def health_check(request):
    return JsonResponse({
        "status": "ok",
        "service": "Roshan Document QA"
    })


@require_GET
def readiness_check(request):
    result = check_dependencies()
    return JsonResponse(result, status=200 if result["status"] == "ready" else 503)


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


class CanReadDocuments(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm("documents.view_document")


class SearchView(APIView):
    permission_classes = [CanReadDocuments]

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not 1 <= len(query) <= 500:
            raise ValidationError({"q": "Enter 1 to 500 characters."})
        scope = ScopeSerializer(data=request.query_params)
        scope.is_valid(raise_exception=True)
        return Response(search(query, **scope.validated_data))


class QuestionListView(generics.ListCreateAPIView):
    permission_classes = [CanReadDocuments]
    serializer_class = QuestionSerializer

    def get_queryset(self):
        return Question.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        try:
            document_id = serializer.validated_data.pop("document_id", None)
            result = respond(serializer.validated_data["question"], document_id=document_id)
        except ModelUnavailable as exc:
            raise ServiceUnavailable(str(exc)) from exc
        serializer.save(owner=self.request.user, **result)


class QuestionDetailView(generics.RetrieveAPIView):
    permission_classes = [CanReadDocuments]
    serializer_class = QuestionSerializer

    def get_queryset(self):
        return Question.objects.filter(owner=self.request.user)


class RatingView(generics.GenericAPIView):
    permission_classes = [CanReadDocuments]

    def get_queryset(self):
        return Question.objects.filter(owner=self.request.user)

    def post(self, request, pk):
        obj = self.get_object()
        rating = request.data.get("rating") if hasattr(request.data, "get") else None
        if rating not in ("up", "down", "clear"):
            raise ValidationError({"rating": "Use up, down or clear."})
        obj.rating = "" if rating == "clear" else rating
        obj.save(update_fields=["rating"])
        if request.POST.get("return_to") == "workspace":
            from django.shortcuts import redirect
            return redirect("answer", pk=obj.pk)
        return Response({"rating": obj.rating})


class ServiceUnavailable(APIException):
    status_code = 503
