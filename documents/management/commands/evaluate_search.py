"""Small reproducible smoke benchmark using only an isolated test database."""
from django.core.management.base import BaseCommand
from django.test.utils import setup_databases, teardown_databases

from documents import semantic
from documents.models import Document
from documents.retrieval import search

CASES = [
    ("اداری", "حقوق کارکنان در پایان ماه پرداخت می‌شود.", "چقدر دستمزد می‌گیرم؟"),
    ("خدمات", "پارکینگ خودرو در طبقه دوم است.", "ماشین را کجا بگذارم؟"),
    ("منابع انسانی", "مرخصی سالانه کارکنان ۳۷ روز است.", "مرخصي سالانه چند روز است؟"),
    ("دورکاری", "کار در منزل دو روز در هفته مجاز است.", "چند روز دورکاری مجاز است؟"),
    ("کتابخانه", "امانت کتاب حداکثر چهارده روز است.", "مهلت امانت كتاب چقدر است؟"),
    ("مالی", "پرداخت فاکتور طبق ماده ۱۲۳ است.", "در ماده 123 درباره پرداخت چه گفته شده؟"),
    ("آموزش", "دوره آموزش ایمنی هر سه ماه برگزار می‌شود.", "دوره ايمني چه زمانی برگزار می‌شود؟"),
    ("سفر", "بازپرداخت هزینه سفر نیازمند رسید است.", "بازپرداخت هزينه سفر"),
    ("پشتیبانی", "شماره داخلی واحد پشتیبانی ۴۵۶ است.", "شماره داخلي پشتيباني"),
    ("امکانات", "رزرو اتاق جلسه از طریق سامانه داخلی انجام می‌شود.", "رزرو اتاق جلسات"),
]


class Command(BaseCommand):
    help = "Measure retrieval on ten synthetic, mostly lexical Persian queries."

    def handle(self, *args, **options):
        old = setup_databases(verbosity=0, interactive=False)
        try:
            queries = [(Document.objects.create(title=t, content=c).pk, q)
                       for t, c, q in CASES]
            modes = ["bm25", "lexical"]
            if semantic.available():
                modes.append("hybrid")
            for mode in modes:
                ranks = []
                for target, question in queries:
                    ids = [row["document_id"] for row in search(question, mode=mode)]
                    ranks.append(ids.index(target) + 1 if target in ids else 0)
                n = len(ranks)
                self.stdout.write(f"{mode}: ranks={ranks} Hit@1={ranks.count(1)/n:.3f} "
                                  f"MRR@4={sum(1/r for r in ranks if r)/n:.3f}")
        finally:
            teardown_databases(old, verbosity=0)
