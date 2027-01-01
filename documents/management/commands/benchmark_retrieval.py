"""Measure lexical retrieval on a deterministic, isolated synthetic corpus."""
import hashlib
import json
import statistics
import time

from django.core.management.base import BaseCommand
from django.test.utils import setup_databases, teardown_databases

from documents.models import Document
from documents.retrieval import search, chunks

TOPICS = ("مرخصی", "کتابخانه", "نگهبانی", "آموزش", "پارکینگ", "پشتیبانی",
          "سفر", "قرارداد", "خرید", "انبار", "بیمه", "تجهیزات")
QUERIES = [f"شرایط {topic} چیست؟" for topic in TOPICS]


class Command(BaseCommand):
    help = "Measure cold and warm lexical retrieval, without LLM or network calls."

    def handle(self, *args, **options):
        old = setup_databases(verbosity=0, interactive=False)
        try:
            docs = [
                Document(title=f"سند {topic}", content="\n".join(
                    f"ماده {i}: شرایط {topic} در ساعات اداری طبق دستورالعمل واحد خدمات "
                    f"بررسی و ثبت می‌شود. برای پیگیری درخواست شماره {i} را اعلام کنید."
                    for i in range(1, 161)
                )) for topic in TOPICS
            ]
            Document.objects.bulk_create(docs)
            timings, signatures = [], []
            started = time.perf_counter()
            search(QUERIES[0], mode="lexical")
            cold = (time.perf_counter() - started) * 1000
            for _ in range(3):
                for question in QUERIES:
                    started = time.perf_counter()
                    results = search(question, mode="lexical")
                    timings.append((time.perf_counter() - started) * 1000)
                    signatures.append([(r["title"], r["chunk"], r["text"]) for r in results])
            report = {
                "documents": len(docs),
                "chunks": sum(len(list(chunks(d.content))) for d in docs),
                "queries": len(timings),
                "cold_ms": round(cold, 2),
                "warm_median_ms": round(statistics.median(timings), 2),
                "warm_p95_ms": round(sorted(timings)[int(.95 * (len(timings) - 1))], 2),
                "result_sha256": hashlib.sha256(json.dumps(signatures, ensure_ascii=False).encode()).hexdigest(),
            }
            self.stdout.write(json.dumps(report, indent=2))
        finally:
            teardown_databases(old, verbosity=0)
