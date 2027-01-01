from django.test import SimpleTestCase, TestCase

from .models import Document
from .qa import supported_quantity
from .retrieval import _cached_prepare, prepare, search


class NumericGroundingTests(SimpleTestCase):
    def test_grouped_numbers_are_atomic(self):
        evidence = "هزینه ثبت نام ۵۰۰٬۰۰۰ تومان است."
        question = "هزینه ثبت نام چقدر است؟"
        self.assertFalse(supported_quantity(question, "۵۰۰ تومان", evidence))
        self.assertTrue(supported_quantity(question, "500000 تومان", evidence))

    def test_different_scale_and_currency_rejected(self):
        evidence = "هزینه ثبت نام ۵ میلیون تومان است."
        question = "هزینه ثبت نام چقدر است؟"
        self.assertFalse(supported_quantity(question, "۵ هزار تومان", evidence))
        self.assertFalse(supported_quantity(question, "۵ میلیون ریال", evidence))
        self.assertTrue(supported_quantity(question, "۵ میلیون تومان", evidence))

    def test_negative_number_is_not_positive(self):
        self.assertFalse(supported_quantity("دما چقدر است؟", "۵", "دما −۵ است."))
        self.assertTrue(supported_quantity("دما چقدر است؟", "-5", "دما −۵ است."))


class RetrievalPreparationTests(TestCase):
    def setUp(self):
        _cached_prepare.cache_clear()
        self.addCleanup(_cached_prepare.cache_clear)

    def test_cache_reuses_only_exact_content(self):
        doc = Document.objects.create(title="نمونه", content="مرخصی سالانه")
        self.assertEqual(search("مرخصی", mode="lexical")[0]["document_id"], doc.pk)
        search("مرخصی", mode="lexical")
        self.assertGreaterEqual(_cached_prepare.cache_info().hits, 1)
        # QuerySet.update does not update auto_now by default.
        Document.objects.filter(pk=doc.pk).update(content="کتابخانه")
        self.assertEqual(search("مرخصی", mode="lexical"), [])
        self.assertEqual(search("کتابخانه", mode="lexical")[0]["document_id"], doc.pk)
        doc.delete()
        self.assertEqual(search("کتابخانه", mode="lexical"), [])

    def test_large_documents_are_not_retained(self):
        prepare("title", "x" * 50_001)
        self.assertEqual(_cached_prepare.cache_info().currsize, 0)


class InferenceConcurrencyTests(SimpleTestCase):
    def test_busy_slot_rejects_without_invoking_model(self):
        from unittest.mock import patch
        from .qa import _MODEL_SLOT, generate, ModelUnavailable

        with patch("documents.qa.cache.get", return_value=None), patch("documents.qa.invoke_model") as invoke:
            self.assertTrue(_MODEL_SLOT.acquire(blocking=False))
            try:
                with self.assertRaisesRegex(ModelUnavailable, "busy"):
                    generate("test", [{"text": "test"}], "model")
                invoke.assert_not_called()
            finally:
                _MODEL_SLOT.release()

    def test_exception_releases_slot(self):
        from unittest.mock import patch
        from .qa import _MODEL_SLOT, generate

        with patch("documents.qa.cache.get", return_value=None), patch(
            "documents.qa.invoke_model", side_effect=ValueError("test")
        ):
            with self.assertRaises(ValueError):
                generate("test", [{"text": "test"}], "model")
        self.assertTrue(_MODEL_SLOT.acquire(blocking=False))
        _MODEL_SLOT.release()


class EvaluationMetricTests(SimpleTestCase):
    def test_duplicates_do_not_inflate_recall_or_ndcg(self):
        from .evaluation import relevance_metrics
        import math

        result = relevance_metrics([1, 1, 3, 2], {1, 2})
        self.assertEqual(result["rank"], 1)
        self.assertEqual(result["recall"], 1)
        self.assertAlmostEqual(result["ndcg"], (1 + 1 / math.log2(5)) / (1 + 1 / math.log2(3)))
        self.assertEqual(relevance_metrics([1, 1, 1, 1], {1, 2})["recall"], 0.5)


class DenseCacheTests(SimpleTestCase):
    def test_medium_corpus_reuses_passages_and_query(self):
        from unittest.mock import patch
        from django.core.cache import caches
        from . import semantic
        import numpy as np

        cache = caches["embeddings"]
        cache.clear()
        self.addCleanup(cache.clear)
        rows = [{"title": "test", "text": f"synthetic {i}"} for i in range(320)]

        def embed(texts):
            return np.ones((len(texts), 384), dtype=np.float32)

        with patch.object(semantic, "embed", side_effect=embed) as model:
            first = semantic.rank("question", rows)
            self.assertEqual(sum(len(call.args[0]) for call in model.call_args_list), 321)
            model.reset_mock()
            self.assertEqual(first, semantic.rank("question", rows))
            model.assert_not_called()
            semantic.rank("different question", rows)
            model.assert_called_once_with(["query: different question"])
