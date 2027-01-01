"""Regression cases discovered by independently challenging the prior behavior."""
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from .management.commands.evaluate_qa import CASES, matches_answer
from .models import Document
from .qa import UNKNOWN, ambiguous_quantity, respond, supported_quantity


class GroundingReviewTests(SimpleTestCase):
    def test_missing_financial_unit_rejected(self):
        evidence = "هزینه ۵ میلیون تومان است."
        self.assertFalse(supported_quantity("هزینه چقدر است؟", "۵", evidence))
        self.assertTrue(supported_quantity("هزینه چقدر است؟", "۵ میلیون تومان", evidence))

    def test_ambiguous_table_question_not_guessed(self):
        table = "مرخصی سالانه | ۳۷ روز\nمرخصی استعلاجی | ۵ روز"
        self.assertFalse(supported_quantity("مرخصی چند روز است؟", "۳۷ روز", table))
        self.assertTrue(supported_quantity("مرخصی سالانه چند روز است؟", "۳۷ روز", table))
        # A question naming both categories is not ambiguous. The separate
        # single-row grounding guard can still abstain on a comparison.
        self.assertFalse(ambiguous_quantity("مرخصی سالانه و استعلاجی چند روز است؟", table))

    def test_conflicting_versions_not_guessed(self):
        self.assertFalse(supported_quantity("مرخصی سالانه چند روز است؟", "۳۷ روز",
                                            "مرخصی سالانه | ۳۷ روز\nمرخصی سالانه | ۵ روز"))

    def test_duplicate_identical_values_not_conflicting(self):
        self.assertTrue(supported_quantity("مرخصی سالانه چند روز است؟", "۳۷ روز",
                                           "مرخصی سالانه | ۳۷ روز\nمرخصی سالانه | ۳۷ روز"))


class ConflictPipelineTests(TestCase):
    @patch("documents.semantic.available", return_value=False)
    @patch("documents.qa.generate")
    def test_conflicting_documents_abstain_before_inference(self, generate, _available):
        old = Document.objects.create(title="قدیمی", content="مرخصی سالانه | ۳۷ روز")
        Document.objects.create(title="جدید", content="مرخصی سالانه | ۵ روز")
        question = "مرخصی سالانه چند روز است؟"
        self.assertEqual(respond(question)["answer"], UNKNOWN)
        generate.assert_not_called()
        generate.return_value = {"answer": "۳۷ روز", "sources": [1]}
        self.assertEqual(respond(question, document_id=old.pk)["answer"], "۳۷ روز")


class EvaluationReviewTests(SimpleTestCase):
    def test_correct_number_wrong_unit_not_passed(self):
        groups = next(c[3] for c in CASES if c[0] == "annual_leave")
        self.assertFalse(matches_answer("annual_leave", "۳۷ ساعت", groups))
        self.assertFalse(matches_answer("annual_leave", "۳۷ روز یا ۵ روز", groups))
        self.assertTrue(matches_answer("annual_leave", "۳۷ روز", groups))
