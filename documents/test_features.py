from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from rest_framework.test import APITestCase

from .models import Document, Question
from .templatetags.answer_ui import dashboard_stats
from .test_qa import upload


class FeatureTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(username="reviewer")
        self.client.force_login(self.user)
        self.obj = Question.objects.create(owner=self.user, question="زمان؟", answer="دو روز",
            sources=[dict(title="الف", text="<script>\nدو روز\n<end>", quote="دو روز", chunk=1, document_id=2)])
        self.url = f"/api/questions/{self.obj.pk}/rating/"

    def test_vote_replace_clear(self):
        for value in ["up", "up", "down", "clear"]:
            result = self.client.post(self.url, {"rating": value}, format="json")
            self.assertEqual(result.status_code, 200)
            self.obj.refresh_from_db()
            self.assertEqual(self.obj.rating, value if value != "clear" else "")
        self.assertEqual(self.client.post(self.url, {"rating": "x"}).status_code, 400)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_owner_only(self):
        self.client.force_login(get_user_model().objects.create_superuser(username="other"))
        self.assertEqual(self.client.post(self.url, {"rating": "up"}).status_code, 404)

    def test_form_and_escape(self):
        result = self.client.post(self.url, {"rating": "up", "return_to": "workspace"}, follow=True)
        self.assertContains(result, 'aria-pressed="true"')
        self.assertContains(result, 'id="copy-answer"')
        self.assertContains(result, '&lt;script&gt;\n<mark>دو روز</mark>\n&lt;end&gt;')

    def test_dashboard_ignores_missing_values(self):
        self.assertContains(self.client.get("/admin/"), "بدون رأی")
        for rating, ms in [("up", 100), ("down", 300)]:
            Question.objects.create(owner=self.user, question="?", answer="a", rating=rating, response_ms=ms)
        stats = dashboard_stats(self.user)
        self.assertEqual((stats["average"], stats["positive"], stats["rated"]), (200, 50, 2))
        self.assertContains(self.client.get("/admin/"), "50٪")

    def test_staff_stats_scope(self):
        staff = get_user_model().objects.create_user(username="staff", is_staff=True)
        self.assertIsNone(dashboard_stats(staff))
        staff.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="documents", codename__in=["view_document", "view_question"]))
        self.assertEqual(dashboard_stats(get_user_model().objects.get(pk=staff.pk))["total"], 0)

    @patch("documents.qa.answer_question", return_value={"answer": "ok", "sources": []})
    def test_timing_is_server_generated(self, model):
        with patch("documents.qa.time.perf_counter", side_effect=[2, 2.45]):
            r = self.client.post("/api/questions/", {"question": "test", "response_ms": 99, "rating": "up"})
        self.assertEqual(r.data["response_ms"], 450)
        self.assertEqual(r.data["rating"], "")

    def test_docx_duplicate_and_edit(self):
        url = "/api/documents/"
        r = self.client.post(url, {"title": "first", "file": upload()})
        self.assertEqual(r.status_code, 201)
        duplicate = {"title": "other", "content": r.data["content"].replace(" ", "   ")}
        self.assertEqual(self.client.post(url, duplicate).status_code, 400)
        self.assertEqual(self.client.patch(f"{url}{r.data['id']}/", duplicate).status_code, 200)
        result = self.client.post("/admin/documents/document/add/", {"title": "again", "file": upload()})
        self.assertContains(result, "قبلاً")
        self.assertEqual(Document.objects.count(), 1)

    def test_snapshot_after_source_deletion(self):
        doc = Document.objects.create(title="sample", content="original")
        self.obj.sources = [dict(document_id=doc.pk, title="sample", text=doc.content, chunk=1)]
        self.obj.save()
        doc.delete()
        self.assertContains(self.client.get(f"/answers/{self.obj.pk}/"), "original")

    def test_vote_requires_csrf_for_browser_sessions(self):
        from django.test import Client
        from django.conf import settings
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.user)
        browser.get(f"/answers/{self.obj.pk}/")
        self.assertEqual(browser.post(self.url, {"rating": "down"}).status_code, 403)
        token = browser.cookies[settings.CSRF_COOKIE_NAME].value
        response = browser.post(self.url, {"rating": "down", "csrfmiddlewaretoken": token})
        self.assertEqual(response.status_code, 200)
