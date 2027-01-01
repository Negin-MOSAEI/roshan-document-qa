"""Non-generating checks of the dependencies required to answer questions."""
import os

import httpx
from django.db import DatabaseError, connection

from . import semantic


def check_dependencies():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database = "ok"
    except DatabaseError:
        database = "unavailable"

    try:
        base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        with httpx.Client(timeout=3.0, trust_env=False) as client:
            response = client.get(base_url.rstrip("/") + "/api/tags")
            response.raise_for_status()
            models = response.json()["models"]
        # Ollama adds :latest when a tag is omitted.
        expected = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
        ollama = "ok" if any(item.get("name") == expected for item in models) else "model_missing"
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        ollama = "unavailable"

    ready = database == ollama == "ok"
    return {
        "status": "ready" if ready else "not_ready",
        "database": database,
        "ollama": ollama,
        "semantic": "files_present" if semantic.available() else "lexical_only",
    }
