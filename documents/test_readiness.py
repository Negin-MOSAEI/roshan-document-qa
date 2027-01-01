from unittest.mock import Mock, patch

import httpx
from django.test import TestCase


class ReadinessTests(TestCase):
    @patch("documents.readiness.semantic.available", return_value=False)
    @patch("documents.readiness.httpx.Client")
    def test_ready_with_optional_lexical_fallback(self, client, _available):
        client.return_value.__enter__.return_value.get.return_value.json.return_value = {
            "models": [{"name": "qwen2.5:1.5b"}],
        }
        with patch.dict("os.environ", {"OLLAMA_MODEL": "qwen2.5:1.5b"}):
            result = self.client.get("/api/ready/")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {
            "status": "ready", "database": "ok",
            "ollama": "ok", "semantic": "lexical_only",
        })

    @patch("documents.readiness.httpx.Client")
    def test_missing_model_not_ready_but_alive(self, client):
        client.return_value.__enter__.return_value.get.return_value.json.return_value = {"models": []}
        response = self.client.get("/api/ready/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["ollama"], "model_missing")
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    @patch("documents.readiness.httpx.Client")
    def test_unreachable_model(self, client):
        client.return_value.__enter__.return_value.get.side_effect = httpx.ConnectError("private URL")
        response = self.client.get("/api/ready/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["ollama"], "unavailable")
        self.assertNotContains(response, "private URL", status_code=503)


class OptionalEncoderTests(TestCase):
    @patch("documents.semantic.encoder")
    def test_inference_failure_has_explicit_fallback_exception(self, encoder):
        from documents import semantic

        tokenizer = Mock()
        encoder.return_value = (tokenizer, Mock())
        # This simulates a tokenizer runtime error after successful model load.
        tokenizer.encode_batch.side_effect = RuntimeError("runtime failure")
        with self.assertRaises(semantic.EncoderUnavailable):
            semantic.embed(["query: test"])
