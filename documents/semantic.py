"""Optional multilingual E5 retrieval for a small, shared corpus."""
import hashlib
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

from django.conf import settings
from django.core.cache import caches

_ENCODER_LOCK = Lock()

ROOT = Path(os.getenv("E5_DIR", settings.BASE_DIR / ".e5"))
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def available():
    return all((ROOT / Path(name).name).is_file() for name in FILES)


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(ROOT / "model_quantized.onnx"), opts,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


class EncoderUnavailable(RuntimeError):
    """The optional tokenizer or model could not be loaded."""


def embed(texts):
    import numpy as np

    try:
        with _ENCODER_LOCK:
            tokenizer, session = encoder()
    except Exception as exc:
        # Tokenizers raises a plain Exception for invalid JSON.
        raise EncoderUnavailable("Cannot load E5. Run setup_search.") from exc
    try:
        items = tokenizer.encode_batch(texts)
        mask = np.array([item.attention_mask for item in items], dtype=np.int64)
        inputs = {
            "input_ids": np.array([item.ids for item in items], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(mask),
        }
        hidden = session.run(None, {v.name: inputs[v.name] for v in session.get_inputs()})[0]
        vectors = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    except Exception as exc:
        # A broken optional encoder must not take down lexical retrieval.
        raise EncoderUnavailable("E5 inference failed.") from exc


def rank(query, rows):
    """Reuse passage vectors by text hash. Changed and deleted text cannot match stale keys."""
    cache = caches["embeddings"]
    query_text = "query: " + query
    query_key = "e5:v1:" + hashlib.sha256(query_text.encode()).hexdigest()
    q = cache.get(query_key)
    if q is None:
        q = embed([query_text])[0]
        cache.set(query_key, q, timeout=3600)
    scores = {}
    for start in range(0, len(rows), 8):
        batch = rows[start:start + 8]
        texts = ["passage: " + item["title"] + "\n" + item["text"] for item in batch]
        keys = ["e5:v1:" + hashlib.sha256(t.encode()).hexdigest() for t in texts]
        vectors = cache.get_many(keys)
        missing = {k: t for k, t in zip(keys, texts) if k not in vectors}
        if missing:
            fresh = dict(zip(missing, embed(list(missing.values()))))
            cache.set_many(fresh, timeout=3600)
            vectors.update(fresh)
        for pos, key in enumerate(keys, start):
            scores[pos] = float(q @ vectors[key])
    return scores
