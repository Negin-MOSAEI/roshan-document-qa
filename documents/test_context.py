from django.test import SimpleTestCase

from .context import sentences
from .qa import citation


class CitationRerankingTests(SimpleTestCase):
    def test_selects_relevant_sentence_instead_of_entire_paragraph(self):
        text = "پرداخت فاکتور طبق ماده ۱۲۳ است. بازپرداخت هزینه سفر نیازمند رسید است."
        result = citation({"text": text}, "برای بازپرداخت هزینه سفر چه مدرکی لازم است؟", "رسید")
        self.assertEqual(result["quote"], "بازپرداخت هزینه سفر نیازمند رسید است.")
        self.assertEqual(result["text"], text)
        self.assertIn(result["quote"], text)

    def test_preserves_decimal_and_table_row(self):
        text = "نرخ | 2.5 درصد. مربوط به سال جاری\nمرخصی | ۳۷ روز"
        self.assertEqual(sentences(text), ["نرخ | 2.5 درصد. مربوط به سال جاری", "مرخصی | ۳۷ روز"])

    def test_multiple_paragraphs_and_english(self):
        text = "First sentence. Rate is 2.5 percent.\nNext line"
        self.assertEqual(sentences(text), ["First sentence.", "Rate is 2.5 percent.", "Next line"])

    def test_empty_text_has_no_quote(self):
        self.assertEqual(citation({"text": " "}, "a question", "answer"), {"text": " "})
