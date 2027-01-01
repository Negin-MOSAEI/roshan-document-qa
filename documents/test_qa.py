from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document as Word
from rest_framework.test import APITestCase

from .models import Document, Question
from .qa import UNKNOWN
from .retrieval import chunks, tokens


def upload():
    word = Word()
    word.add_paragraph("قانون مرخصی")
    table = word.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "سالانه"
    table.cell(0, 1).text = "۳۷ روز"
    buffer = BytesIO()
    word.save(buffer)
    return SimpleUploadedFile("rules.docx", buffer.getvalue())


class PipelineTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(username="admin")
        self.client.force_login(self.user)
        self.doc = Document.objects.create(title="آفتاب", content="مرخصی سالانه ۳۷ روز است.")
        self.payload = {"question": "مرخصی چند روز است؟"}

    def test_import(self):
        response = self.client.post("/api/documents/", {"file": upload(), "title": "قانون"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["content"], "قانون مرخصی\nسالانه | ۳۷ روز")

    def test_admin_import(self):
        r = self.client.post("/admin/documents/document/add/", {"title": "قانون", "file": upload()})
        self.assertEqual(r.status_code, 302)
        self.assertIn("۳۷ روز", Document.objects.get(title="قانون").content)

    def test_bad_file(self):
        bad = SimpleUploadedFile("test.docx", b"broken")
        r = self.client.post("/api/documents/", {"title": "bad", "file": bad})
        self.assertEqual(r.status_code, 400)

    def test_normalization_and_overlap(self):
        self.assertEqual(tokens("كيان ۳۷"), tokens("کیان 37"))
        self.assertEqual(list(chunks("abcdefghij", 6, 2)), ["abcdef", "efghij"])

    @patch("documents.semantic.available", return_value=False)
    def test_search_tracks_changes(self, _available):
        def results():
            return self.client.get("/api/search/", {"q": "مرخصي"}).data
        self.assertEqual(results()[0]["document_id"], self.doc.pk)
        self.doc.content = "غذا"
        self.doc.save()
        self.assertEqual(results(), [])
        self.doc.delete()
        self.assertEqual(results(), [])

    @patch("documents.qa.generate", return_value={"answer": "۳۷ روز", "sources": [1]})
    def test_answer_history(self, model):
        r = self.client.post("/api/questions/", self.payload)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["sources"][0]["document_id"], self.doc.pk)
        path = f"/api/questions/{r.data['id']}/"
        self.assertEqual(self.client.get(path).data["answer"], "۳۷ روز")
        other = get_user_model().objects.create_superuser(username="second")
        self.client.force_login(other)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/api/questions/").data, [])

    @patch("documents.qa.generate", return_value={"answer": "۳۷ روز", "sources": [1]})
    def test_admin_question(self, model):
        r = self.client.post("/admin/documents/question/add/", self.payload)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Question.objects.get().answer, "۳۷ روز")

    @patch("documents.qa.generate")
    def test_no_evidence(self, model):
        r = self.client.post("/api/questions/", {"question": "پایتخت ژاپن چیست؟"})
        self.assertEqual(r.data["answer"], UNKNOWN)
        model.assert_not_called()

    @patch("documents.qa.generate", return_value={"answer": "X", "sources": [99]})
    def test_invalid_source(self, model):
        self.assertEqual(self.client.post("/api/questions/", self.payload).status_code, 503)
        self.assertFalse(Question.objects.exists())

    def test_private(self):
        self.client.logout()
        for path in ["/api/search/?q=ai", "/api/questions/"]:
            self.assertEqual(self.client.get(path).status_code, 403)


class LiveModelTest(APITestCase):
    def test_sample_with_local_model(self):
        import os
        from pathlib import Path
        from django.conf import settings

        if os.getenv("RUN_LIVE_LLM") != "1":
            self.skipTest("Set RUN_LIVE_LLM=1 to test Ollama")
        self.client.force_login(get_user_model().objects.create_superuser(username="demo"))
        sample = Path(settings.BASE_DIR) / "samples" / "aftab.docx"
        with sample.open("rb") as file:
            created = self.client.post("/api/documents/", {"file": file, "title": "آفتاب"})
        self.assertEqual(created.status_code, 201)
        result = self.client.post("/api/questions/", {"question": "مرخصی سالانه چند روز است؟"})
        self.assertEqual(result.status_code, 201, result.data)
        self.assertRegex(result.data["answer"], "۳۷|37")
        self.assertEqual(result.data["sources"][0]["document_id"], created.data["id"])


class QuantityTests(APITestCase):
    def test_unrelated_number(self):
        from .qa import supported_quantity
        self.assertFalse(supported_quantity("حقوق ماهانه کارکنان چقدر است؟", "۳۷ روز",
                                            "کارکنان سالانه ۳۷ روز مرخصی دارند."))
        self.assertTrue(supported_quantity("هزینه چقدر است؟", "۳۷ تومان", "هزینه 37 تومان است."))


class DenseRetrievalTests(APITestCase):
    def test_vector_only_match_and_removal(self):
        from .retrieval import search
        doc = Document.objects.create(title="خدمات", content="پارکینگ خودرو در طبقه دوم است.")
        question = "ماشین را کجا بگذارم؟"
        self.assertEqual(search(question, mode="lexical"), [])
        with patch("documents.semantic.available", return_value=True), patch(
            "documents.semantic.rank", return_value={0: 0.92}
        ):
            self.assertEqual(search(question)[0]["document_id"], doc.pk)
            doc.delete()
            self.assertEqual(search(question), [])


class AdminEvidenceTests(APITestCase):
    @patch("documents.qa.generate", return_value={"answer": "۳۷ روز", "sources": [1]})
    def test_redirect_to_readable_escaped_snapshot(self, model):
        self.client.force_login(get_user_model().objects.create_superuser(username="reviewer"))
        Document.objects.create(title="آفتاب", content="مرخصی ۳۷ روز <script>alert(1)</script>")
        result = self.client.post("/admin/documents/question/add/",
                                  {"question": "مرخصی چند روز است؟"}, follow=True)
        self.assertContains(result, "۳۷ روز")
        self.assertContains(result, "&lt;script&gt;")
        self.assertNotContains(result, "<script>alert(1)</script>")


class GroundingTests(APITestCase):
    @patch("documents.qa.generate", return_value={"answer": "۹۹ روز", "sources": [1]})
    def test_unsupported_number_is_not_returned(self, model):
        from .qa import respond
        Document.objects.create(title="سند", content="مرخصی سالانه ۳۷ روز")
        result = respond("مرخصی سالانه چند روز است؟")
        self.assertEqual(result["answer"], UNKNOWN)
        self.assertEqual(result["sources"], [])

    @patch("documents.qa.generate", return_value={"answer": "37 روز", "sources": [1, 1]})
    def test_equivalent_digits_and_duplicate_references(self, model):
        from .qa import respond
        Document.objects.create(title="سند", content="مرخصی سالانه ۳۷ روز")
        result = respond("مرخصی سالانه چند روز است؟")
        self.assertEqual(result["answer"], "37 روز")
        self.assertEqual(len(result["sources"]), 1)


@patch("documents.semantic.available", return_value=False)
class ScopeTests(APITestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser(username="reviewer"))
        self.old = Document.objects.create(title="قدیم", content="مرخصی سالانه ۲۲ روز")
        self.current = Document.objects.create(title="جدید", content="ساعت کاری ۹ صبح\nمرخصی سالانه | ۳۷ روز")
        self.payload = {"question": "مرخصی سالانه چند روز است؟", "document_id": self.current.pk}

    def test_scoped_search(self, _):
        result = self.client.get("/api/search/", {"q": "مرخصی", "document_id": self.old.pk})
        self.assertEqual([x["document_id"] for x in result.data], [self.old.pk])

    @patch("documents.qa.generate", return_value={"answer": "37 روز", "sources": [1]})
    def test_scoped_prompt_and_quote(self, generate, _):
        result = self.client.post("/api/questions/", self.payload)
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual([s["document_id"] for s in generate.call_args.args[1]], [self.current.pk])
        source = result.data["sources"][0]
        self.assertEqual(source["quote"], "مرخصی سالانه | ۳۷ روز")
        self.assertEqual(source["text"], self.current.content)

    @patch("documents.qa.generate")
    def test_invalid_scope_never_falls_back(self, generate, _):
        for pk in [0, "x", 99999, 2**64]:
            self.assertEqual(self.client.post("/api/questions/", dict(self.payload, document_id=pk)).status_code, 400)
            self.assertEqual(self.client.get("/api/search/", {"q":"مرخصی", "document_id":pk}).status_code, 400)
        generate.assert_not_called()

    @patch("documents.qa.generate", return_value={"answer": "۲۲ روز", "sources": [1]})
    def test_admin_scope(self, generate, _):
        result = self.client.post("/admin/documents/question/add/", {
            "question": self.payload["question"], "document": self.old.pk})
        self.assertEqual(result.status_code, 302)
        self.assertEqual([s["document_id"] for s in generate.call_args.args[1]], [self.old.pk])

    def test_numeric_units(self, _):
        from .qa import supported_quantity
        self.assertFalse(supported_quantity("مدت", "۳۷ ساعت", "۳۷ روز و ۲ ساعت"))
        self.assertFalse(supported_quantity("نرخ", "۵ درصد", "۲٫۵٪"))
        self.assertTrue(supported_quantity("نرخ", "2.5%", "۲٫۵ درصد"))


class TableEvidenceTests(APITestCase):
    table = "مرخصی سالانه | ۳۷ روز\nمرخصی ساعتی | ۴ ساعت\nدورکاری | ۲ روز در هفته\nحقوق | توافقی"

    def test_unrelated_row(self):
        from .qa import supported_quantity
        self.assertFalse(supported_quantity("مرخصی سالانه چند روز است؟", "۲ روز", self.table))
        self.assertFalse(supported_quantity("مرخصی سالانه چند روز است؟", "۴ ساعت", self.table))
        self.assertTrue(supported_quantity("مرخصی سالانه چند روز است؟", "37 روز", self.table))

    def test_money_in_another_line(self):
        from .qa import supported_quantity
        for evidence in (self.table, "دستمزد توافقی است.\nمرخصی ۳۷ روز"):
            self.assertFalse(supported_quantity("حقوق ماهانه چقدر است؟", "۳۷ روز", evidence))

    def test_paraphrase_and_repeated_numbers(self):
        from .qa import supported_quantity, citation
        q = "در هفته چند روز می‌توان از خانه کار کرد؟"
        self.assertTrue(supported_quantity(q, "2 روز در هفته", self.table))
        source = {"text": "آموزش | ۲ ساعت\n" + self.table}
        self.assertEqual(citation(source, q, "۲ روز")["quote"], "دورکاری | ۲ روز در هفته")

    @patch("documents.qa.generate", return_value={"answer": "۲ روز", "sources": [1]})
    @patch("documents.semantic.available", return_value=False)
    def test_wrong_answer_is_not_published(self, available, generate):
        from .qa import respond
        Document.objects.create(title="نمونه", content=self.table)
        result = respond("مرخصی سالانه چند روز است؟")
        self.assertEqual(result["answer"], UNKNOWN)
        self.assertEqual(result["sources"], [])


class RetrievalFallbackTests(APITestCase):
    @patch("documents.semantic.available", return_value=True)
    @patch("documents.semantic.encoder", side_effect=ValueError("broken model"))
    def test_bad_encoder_keeps_lexical_results(self, encoder, available):
        from .retrieval import search
        doc = Document.objects.create(title="مرخصی", content="مرخصی سالانه")
        Document.objects.create(title="other", content="unrelated")
        with self.assertLogs("documents.retrieval", level="WARNING"):
            hits = search("مرخصی")
        self.assertEqual([row["document_id"] for row in hits], [doc.pk])


class ModelFailureTests(APITestCase):
    def test_timeout_configuration(self):
        from documents.qa import ollama_client_options
        with patch.dict("os.environ", OLLAMA_READ_TIMEOUT="300"):
            timeout = ollama_client_options()["timeout"]
            self.assertEqual(timeout.read, 300)
            self.assertEqual(timeout.connect, 5)

    @patch("documents.qa.search", return_value=[{"text": "private excerpt"}])
    @patch("documents.qa.generate")
    def test_timeout_diagnostics(self, generate, search):
        import httpx
        from documents.qa import ModelUnavailable, respond
        generate.side_effect = httpx.ReadTimeout("private excerpt")
        with self.assertLogs("documents.qa", level="WARNING") as log:
            with self.assertRaisesRegex(ModelUnavailable, "timed out"):
                respond("private question")
        self.assertIn("ReadTimeout", log.output[0])
        self.assertNotIn("private", log.output[0])


class LatencyTests(APITestCase):
    @patch("documents.semantic.rank")
    @patch("documents.semantic.available", return_value=True)
    def test_single_lexical_hit_needs_no_encoder(self, available, rank):
        from .retrieval import search
        doc = Document.objects.create(title="نمونه", content="مرخصی سالانه")
        self.assertEqual(search("مرخصی")[0]["document_id"], doc.pk)
        rank.assert_not_called()

    @patch("documents.qa.invoke_model")
    def test_reuse_and_change(self, invoke):
        from .qa import generate
        invoke.side_effect = [{"answer": x, "sources": [1]} for x in ("۳ روز", "۴ روز")]
        for text in ("۳ روز", "۳ روز", "۴ روز"):
            data = generate("مدت", [{"text": text}], "test-cache")
            self.assertEqual(data["answer"], text)
        self.assertEqual(invoke.call_count, 2)


class SubjectTests(APITestCase):
    def test_missing_qualifier(self):
        from .qa import supported_quantity
        table = "مرخصی سالانه | ۳۷ روز\nدورکاری | ۲ روز در هفته"
        self.assertFalse(supported_quantity("مرخصی استعلاجی چند روز است؟", "37 روز", table))
        self.assertTrue(supported_quantity("مرخصی سالانه چند روز است؟", "37 روز", table))
        self.assertTrue(supported_quantity("مرخصی چند روز است؟", "37 روز", table))

    def test_correct_qualified_row(self):
        from .qa import supported_quantity
        table = "مرخصی سالانه | ۳۷ روز\nمرخصی استعلاجی | ۷ روز"
        question = "مرخصی استعلاجی چند روز است؟"
        self.assertTrue(supported_quantity(question, "۷ روز", table))
        self.assertFalse(supported_quantity(question, "۳۷ روز", table))

    @patch("documents.semantic.available", return_value=False)
    def test_late_chunk_and_document_scope(self, _):
        from .retrieval import search
        doc = Document.objects.create(title="پشتیبانی", content="گزارش روزانه. " * 350 + "کد پیگیری ۸۴۶۳")
        Document.objects.create(title="دیگر", content="کد پیگیری ۸۴۶۳")
        hits = search("کد پیگیری 8463", document_id=doc.pk)
        self.assertEqual(hits[0]["document_id"], doc.pk)
        self.assertGreater(hits[0]["chunk"], 1)
        self.assertIn("۸۴۶۳", hits[0]["text"])


class MonetaryEvidenceTests(APITestCase):
    def test_policy_article_is_not_an_amount(self):
        from .qa import supported_quantity

        evidence = "بازپرداخت هزینه سفر نیازمند رسید است. پرداخت فاکتور طبق ماده ۱۲۳ است."
        self.assertFalse(supported_quantity("مبلغ بازپرداخت هزینه سفر چقدر است؟", "۱۲۳", evidence))
        self.assertFalse(supported_quantity("مبلغ بازپرداخت هزینه سفر چقدر است؟", evidence, evidence))
        self.assertFalse(supported_quantity("مبلغ بازپرداخت هزینه سفر چقدر است؟", "نیازمند رسید", evidence))

    def test_real_amount_and_non_amount_questions(self):
        from .qa import supported_quantity

        evidence = "هزینه سفر ۵۰۰ تومان است. دریافت رسید الزامی است."
        self.assertTrue(supported_quantity("هزینه سفر چقدر است؟", "۵۰۰ تومان", evidence))
        self.assertTrue(supported_quantity("برای هزینه سفر چه مدرکی لازم است؟", "رسید", evidence))
