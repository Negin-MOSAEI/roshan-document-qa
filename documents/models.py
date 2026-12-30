import unicodedata

from django.core.exceptions import ValidationError
from django.db import models


def canonical_text(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def check_duplicate(content, pk=None):
    """Compare extracted text, not filenames. Preserve pre-existing copies."""
    key = canonical_text(content)
    rows = Document.objects.exclude(pk=pk).values_list("pk", "content")
    for doc_id, text in rows.iterator(chunk_size=20):
        if canonical_text(text) == key:
            raise ValidationError(f"متن این سند قبلاً با شناسه {doc_id} ثبت شده است.")


class Document(models.Model):
    title = models.CharField(max_length=255)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Question(models.Model):
    owner = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    question = models.CharField(max_length=500)
    answer = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    rating = models.CharField(max_length=4, choices=[("up", "مفید"), ("down", "نامفید")], blank=True)
    response_ms = models.PositiveIntegerField(null=True, editable=False)
    model_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.question[:80]
