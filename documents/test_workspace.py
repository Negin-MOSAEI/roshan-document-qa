import os
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Document, Question
from .qa import ModelUnavailable


class WorkspaceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(username="review")
        self.client.force_login(self.user)
        self.doc = Document.objects.create(title="آفتاب", content="مرخصی سالانه | ۳۷ روز")
        self.data = {"question": "مرخصی سالانه چند روز است؟", "document": self.doc.pk}

    def test_staff_and_permission(self):
        self.client.logout()
        self.assertRedirects(self.client.get("/"), "/admin/login/?next=/", fetch_redirect_response=False)
        self.client.force_login(get_user_model().objects.create_user(username="other", is_staff=True))
        self.assertEqual(self.client.get("/").status_code, 403)

    def test_private_history(self):
        other = get_user_model().objects.create_superuser(username="other")
        obj = Question.objects.create(owner=other, question="private", answer="private")
        self.assertNotContains(self.client.get("/"), "private")
        self.assertEqual(self.client.get(f"/answers/{obj.pk}/").status_code, 404)

    @patch("documents.workspace.respond")
    def test_invalid_scope(self, respond):
        self.doc.delete()
        self.assertEqual(self.client.post("/", self.data).status_code, 400)
        respond.assert_not_called()

    @patch("documents.workspace.respond", side_effect=ModelUnavailable)
    def test_retry(self, respond):
        self.assertContains(self.client.post("/", self.data), self.data["question"], status_code=503)
        self.assertFalse(Question.objects.exists())

    @patch("documents.workspace.respond")
    def test_quote_history_and_refresh(self, respond):
        respond.return_value = dict(answer="37", sources=[dict(document_id=1, title="آفتاب",
            chunk=1, quote="<script>bad()</script>", text="full excerpt")], model_name="test")
        response = self.client.post("/", self.data, follow=True)
        self.assertContains(response, "&lt;script&gt;bad()")
        self.assertContains(response, "full excerpt")
        self.client.get(response.redirect_chain[-1][0])
        respond.assert_called_once_with(self.data["question"], document_id=self.doc.pk)
        self.assertEqual(Question.objects.count(), 1)
        self.assertNotContains(self.client.get("/", {"q": "missing"}), self.data["question"])

    @skipUnless(os.getenv("RUN_LIVE_LLM") == "1", "Needs Ollama")
    def test_live_page(self):
        response = self.client.post("/", self.data, follow=True)
        self.assertContains(response, self.doc.content)
        self.assertRegex(Question.objects.get().answer, "۳۷|37")
