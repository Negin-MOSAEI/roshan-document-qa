from rest_framework import serializers

from .models import Document, Question, check_duplicate
from .ingestion import extract_docx, validate_document_text


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True, required=False)

    def validate(self, attrs):
        upload = attrs.pop("file", None)
        if upload:
            if "content" in attrs:
                raise serializers.ValidationError({"file": "Send either content or file."})
            attrs["content"] = extract_docx(upload)
        elif "content" not in attrs and not self.partial:
            raise serializers.ValidationError({"content": "Provide text or DOCX."})
        content = attrs.get("content")
        if content and (not self.instance or self.instance.content != content):
            validate_document_text(content)
            check_duplicate(content, self.instance.pk if self.instance else None)
        return attrs

    class Meta:
        extra_kwargs = {"content": {"required": False}}
        model = Document

        fields = [
            "id",
            "title",
            "content",
            "file",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class ScopeSerializer(serializers.Serializer):
    document_id = serializers.IntegerField(required=False, write_only=True, min_value=1, max_value=2**63 - 1)

    def validate_document_id(self, value):
        if not Document.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Unknown document.")
        return value


class QuestionSerializer(ScopeSerializer, serializers.ModelSerializer):

    class Meta:
        model = Question
        fields = ["id", "document_id", "question", "answer", "sources", "model_name", "rating", "response_ms", "created_at"]
        read_only_fields = ["id", "answer", "sources", "model_name", "rating", "response_ms", "created_at"]
