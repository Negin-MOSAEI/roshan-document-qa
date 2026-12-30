from django import forms
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Document, Question
from .qa import ModelUnavailable, respond


class AskForm(forms.Form):
    document = forms.ModelChoiceField(
        Document.objects.only("id", "title").order_by("title", "id"),
        required=False, empty_label="همه اسناد",
        error_messages={"invalid_choice": "سند انتخابی در دسترس نیست."},
    )
    question = forms.CharField(max_length=500, widget=forms.Textarea(attrs={
        "rows": 3, "dir": "auto", "placeholder": "مثلاً در هفته چند روز می‌توان از خانه کار کرد؟"
    }), error_messages={"required": "متن پرسش را وارد کن."})


@never_cache
@staff_member_required
@permission_required("documents.view_document", raise_exception=True)
@require_http_methods(["GET", "POST"])
def workspace(request, pk=None):
    history = Question.objects.filter(owner=request.user)
    current = get_object_or_404(history, pk=pk) if pk is not None else None
    status = 200
    form = AskForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if form.is_valid():
            doc = form.cleaned_data["document"]
            question = form.cleaned_data["question"]
            try:
                result = respond(question, document_id=doc.pk if doc else None)
            except ModelUnavailable:
                form.add_error(None, "ارتباط با مدل یا خواندن پاسخ ناموفق بود. دوباره تلاش کن.")
                status = 503
            else:
                saved = history.create(owner=request.user, question=question, **result)
                return redirect("answer", pk=saved.pk)
        else:
            status = 400
    term = request.GET.get("q", "").strip()[:100]
    if term:
        history = history.filter(Q(question__icontains=term) | Q(answer__icontains=term))
    page = Paginator(history.only("id", "question", "created_at"), 8).get_page(request.GET.get("page"))
    return render(request, "documents/workspace.html", {
        "form": form, "current": current, "page": page, "term": term,
    }, status=status)
