from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Document
from .test_qa import upload


@patch("documents.ingestion.MAX_TEXT_CHARS", 20)
class DocumentSizeTests(APITestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser(username="admin"))

    def test_api_rejects_long_text_and_keeps_database_unchanged(self):
        response = self.client.post("/api/documents/", {"title": "large", "content": "x" * 21})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Document.objects.exists())

    def test_admin_rejects_long_text(self):
        response = self.client.post("/admin/documents/document/add/",
                                    {"title": "large", "content": "x" * 21})
        self.assertContains(response, "Document text exceeds")
        self.assertFalse(Document.objects.exists())

    def test_rejects_extracted_text_above_limit(self):
        response = self.client.post("/api/documents/", {"title": "large", "file": upload()})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Document.objects.exists())

    def test_failed_edit_preserves_original(self):
        doc = Document.objects.create(title="original", content="valid")
        response = self.client.patch(f"/api/documents/{doc.pk}/", {"content": "x" * 21})
        self.assertEqual(response.status_code, 400)
        doc.refresh_from_db()
        self.assertEqual(doc.content, "valid")
