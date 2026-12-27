from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Document


class DocumentAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username="admin")

    def setUp(self):
        self.client.force_authenticate(self.admin)
        self.doc = Document.objects.create(title="AI", content="Original text")
        self.list_url = reverse("document-list")
        self.detail_url = reverse("document-detail", args=[self.doc.pk])

    def test_patch_preserves_content(self):
        response = self.client.patch(self.detail_url, {"title": "NLP"}, format="json")
        self.assertEqual(response.status_code, 200)

        self.doc.refresh_from_db()
        self.assertEqual(self.doc.title, "NLP")
        self.assertEqual(self.doc.content, "Original text")

    def test_put_requires_content(self):
        response = self.client.put(self.detail_url, {"title": "NLP"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("content", response.data)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.title, "AI")

    def test_create(self):
        data = {"title": "ML", "content": "Machine learning"}
        response = self.client.post(self.list_url, data, format="json")
        self.assertEqual(response.status_code, 201)
        created = Document.objects.get(pk=response.data["id"])
        self.assertEqual(created.title, data["title"])
        self.assertEqual(created.content, data["content"])

    def test_blank_title_is_rejected(self):
        data = {"title": "", "content": "Some text"}
        response = self.client.post(self.list_url, data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("title", response.data)
        self.assertEqual(Document.objects.count(), 1)

    def test_list(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [self.doc.pk])

    def test_detail(self):
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "AI")

    def test_full_update(self):
        data = {"title": "ML", "content": "Updated text"}
        response = self.client.put(self.detail_url, data, format="json")
        self.assertEqual(response.status_code, 200)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.title, data["title"])
        self.assertEqual(self.doc.content, data["content"])

    def test_delete_then_get(self):
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Document.objects.filter(pk=self.doc.pk).exists())
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)

    def test_title_too_long(self):
        data = {"title": "ا" * 256, "content": "متن"}
        response = self.client.post(self.list_url, data, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("title", response.data)
        self.assertEqual(Document.objects.count(), 1)

    def test_persian_title_at_limit(self):
        data = {"title": "ا" * 255, "content": "یادگیری ماشین"}
        response = self.client.post(self.list_url, data, format="json")
        self.assertEqual(response.status_code, 201)
        url = reverse("document-detail", args=[response.data["id"]])
        saved = self.client.get(url)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.data["title"], data["title"])
        self.assertEqual(saved.data["content"], data["content"])

    def test_id_cannot_be_changed(self):
        response = self.client.patch(
            self.detail_url, {"id": self.doc.pk + 1, "title": "New"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.doc.pk)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.title, "New")
        self.assertEqual(Document.objects.count(), 1)

    def test_collection_rejects_delete(self):
        self.assertEqual(self.client.delete(self.list_url).status_code, 405)

    def test_anonymous_access_denied(self):
        self.client.logout()
        for method, url in [
            ("get", self.list_url), ("post", self.list_url),
            ("get", self.detail_url), ("patch", self.detail_url),
            ("put", self.detail_url), ("delete", self.detail_url),
        ]:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url).status_code, 403)
        self.assertTrue(Document.objects.filter(pk=self.doc.pk).exists())

    def test_reader_can_view_but_cannot_write(self):
        reader = get_user_model().objects.create_user(username="reader")
        reader.user_permissions.add(Permission.objects.get(
            content_type__app_label="documents", codename="view_document"
        ))
        self.client.logout()
        self.client.force_login(reader)
        self.assertEqual(self.client.get(self.detail_url).status_code, 200)
        self.assertEqual(self.client.post(self.list_url, {}).status_code, 403)
        self.assertEqual(self.client.patch(self.detail_url, {}).status_code, 403)
        self.assertEqual(self.client.delete(self.detail_url).status_code, 403)

    def test_user_without_permissions_cannot_read(self):
        user = get_user_model().objects.create_user(username="visitor")
        self.client.logout()
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.assertEqual(self.client.get(self.detail_url).status_code, 403)

    def test_health_is_public_and_get_only(self):
        self.client.logout()
        url = reverse("health-check")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(self.client.post(url).status_code, 405)
