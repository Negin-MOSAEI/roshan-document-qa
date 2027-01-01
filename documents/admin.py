from django import forms
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from .ingestion import extract_docx, validate_document_text
from .models import Document, Question, check_duplicate
from .templatetags.answer_ui import highlighted_source
from .qa import ModelUnavailable, respond


class DocumentForm(forms.ModelForm):
    file = forms.FileField(required=False, help_text="DOCX replaces the text below. Maximum 5 MiB.")

    class Meta:
        model = Document
        fields = ["title", "file", "content"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["content"].required = False

    def clean(self):
        data = super().clean()
        if data.get("file"):
            data["content"] = extract_docx(data["file"])
        elif not data.get("content"):
            self.add_error("content", "Provide text or DOCX.")
        content = data.get("content")
        if content and (self.instance.pk is None or content != self.instance.content):
            validate_document_text(content)
            check_duplicate(content, self.instance.pk)
        return data


class QuestionForm(forms.ModelForm):
    document = forms.ModelChoiceField(
        queryset=Document.objects.order_by("title"), required=False,
        empty_label="All documents", help_text="Optional. Only search this document.",
    )

    class Meta:
        model = Question
        fields = ["question"]

    def clean(self):
        data = super().clean()
        if not self.errors and data.get("question") and self.instance._state.adding:
            try:
                document = data.get("document")
                self.result = respond(data["question"], document_id=document.pk if document else None)
            except ModelUnavailable as exc:
                raise forms.ValidationError(str(exc)) from exc
        return data


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    form = QuestionForm
    list_display = ("question", "owner", "rating", "response_ms", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("question", "answer")
    readonly_fields = ("display_answer", "evidence", "rating", "response_ms", "model_name", "created_at")

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("question", "document")
        return ("question", *self.readonly_fields)

    def response_add(self, request, obj, post_url_continue=None):
        if "_addanother" in request.POST or "_popup" in request.POST:
            return super().response_add(request, obj, post_url_continue)
        url = reverse("admin:documents_question_change", args=[obj.pk])
        return HttpResponseRedirect(url)

    @admin.display(description="Answer")
    def display_answer(self, obj):
        return format_html('<div dir="auto" style="white-space:pre-wrap">{}</div>', obj.answer)

    @admin.display(description="Source snapshots")
    def evidence(self, obj):
        if not obj.sources:
            return "No supporting excerpts"
        return format_html_join(
            "", '<section><strong><bdi>{}</bdi> · #{} / chunk {}</strong>'
            '<p dir="auto" style="white-space:pre-wrap">{}</p></section>',
            ((s["title"], s["document_id"], s["chunk"], highlighted_source(s)) for s in obj.sources),
        )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs if request.user.is_superuser else qs.filter(owner=request.user)

    def has_add_permission(self, request):
        return self.has_view_permission(request) and super().has_add_permission(request)

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm("documents.view_document") and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.owner = request.user
        for key, value in form.result.items():
            setattr(obj, key, value)
        super().save_model(request, obj, form, change)


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    form = DocumentForm
    list_display = (
        "id",
        "title",
        "created_at",
        "updated_at",
    )

    search_fields = ("title", "content")

    list_filter = ("created_at",)

    readonly_fields = ("created_at", "updated_at")

    ordering = ("-created_at",)

    list_per_page = 20


admin.site.index_template = "documents/dashboard.html"
admin.site.site_header = "Roshan Document Intelligence"
admin.site.site_title = "Roshan Admin"
admin.site.index_title = "Document Management"
