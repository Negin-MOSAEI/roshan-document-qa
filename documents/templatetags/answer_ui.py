from django import template
from django.db.models import Avg, Count, Q
from django.utils.html import format_html

from documents.models import Document, Question

register = template.Library()


@register.filter
def seconds(ms):
    if ms is None:
        return "—"
    if ms < 10:
        return "کمتر از ۰٫۰۱ ثانیه"
    return f"{ms / 1000:.2f} ثانیه"


@register.simple_tag
def dashboard_stats(user):
    if not user.has_perms(["documents.view_document", "documents.view_question"]):
        return None
    questions = Question.objects.all()
    if not user.is_superuser:
        questions = questions.filter(owner=user)
    stats = questions.aggregate(
        total=Count("pk"), average=Avg("response_ms"),
        up=Count("pk", filter=Q(rating="up")),
        rated=Count("pk", filter=Q(rating__in=["up", "down"])),
    )
    stats["documents"] = Document.objects.count()
    if stats["rated"]:
        stats["positive"] = round(100 * stats["up"] / stats["rated"])
    return stats


@register.filter
def highlighted_source(source):
    text = source["text"]
    quote = source.get("quote")
    if not quote or quote not in text:
        return text
    before, _, after = text.partition(quote)
    return format_html("{}<mark>{}</mark>{}", before, quote, after)
