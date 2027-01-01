"""Small-corpus retrieval: BM25, character trigrams and multilingual E5, fused by rank."""
import logging
import math
import os
import re
import unicodedata
from collections import Counter
from functools import lru_cache

from . import semantic
from .models import Document

MAP = str.maketrans("يكی۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یکی01234567890123456789")
STOP = set("را در با برای چه چند چقدر است هست به از که و آیا می شود دارد the is a what how many".split())


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold().translate(MAP)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn" and c != "ـ")
    return [w for w in re.findall(r"[^\W_]+", text) if w not in STOP]


def chunks(text, size=500, overlap=65):
    if not 0 <= overlap < size:
        raise ValueError("Invalid overlap")
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            low = start + max(size // 2, overlap + 1)
            for sep in ("\n", "。", ".", "؟", " "):
                cut = text.rfind(sep, low, end)
                if cut >= 0:
                    end = cut + 1
                    break
        value = text[start:end].strip()
        if value:
            yield value
        if end == len(text):
            break
        start = end - overlap


def grams(words):
    return {w[i:i+3] for w in words for i in range(len(w)-2)}


def _prepare(title, content):
    """Prepare immutable-in-practice lexical statistics independent of the query."""
    result = []
    for passage in chunks(content):
        counts = Counter(tokens(title + " " + passage))
        result.append((passage, counts, frozenset(grams(counts)), counts.total()))
    return tuple(result)


# Bound retained document size and cache entries. The exact title and content
# are the key, so edits (even bulk updates) never reuse stale statistics.
_cached_prepare = lru_cache(maxsize=32)(_prepare)


def prepare(title, content):
    return (_cached_prepare if len(content) <= 50_000 else _prepare)(title, content)


def search(query, limit=4, *, mode='hybrid', document_id=None):
    terms = set(tokens(query))
    if not terms:
        return []
    query_grams = grams(terms)
    rows, stats, df = [], [], Counter()
    documents = Document.objects.order_by("pk")
    if document_id is not None:
        documents = documents.filter(pk=document_id)
    for doc_id, title, content in documents.values_list("pk", "title", "content").iterator(chunk_size=20):
        for number, (passage, count, trigrams, total) in enumerate(prepare(title, content), 1):
            rows.append(dict(document_id=doc_id, title=title, chunk=number, text=passage))
            stats.append((count, trigrams, total))
            df.update(count.keys())
    n = len(rows)
    if not n:
        return []
    avg = max(1, sum(total for _, _, total in stats) / n)
    lexical, fuzzy = {}, {}
    for i, (count, g, total) in enumerate(stats):
        common = terms.intersection(count)
        shared = len(query_grams & g) if mode != "bm25" else 0
        if common:
            norm = 1.5 * (0.25 + 0.75 * total / avg)
            lexical[i] = sum(
                math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                * count[t] * 2.5 / (count[t] + norm) for t in common
            )
        if shared and (common or shared >= max(2, 0.5 * len(query_grams))):
            fuzzy[i] = shared / math.sqrt(len(g) * len(query_grams))
    # A sole lexical hit already ranks first regardless of the semantic score.
    if n == 1 and (lexical or (mode != "bm25" and fuzzy)):
        return rows[:limit]
    scores = Counter()
    rankings = [lexical, fuzzy]
    if mode == "bm25":
        rankings = [lexical]
    if mode == "hybrid" and semantic.available():
        try:
            similarities = semantic.rank(query, rows)
        except semantic.EncoderUnavailable:
            logging.getLogger(__name__).warning("E5 unavailable. Using lexical search.")
        else:
            # Reject weak purely semantic matches; calibrate on the target corpus.
            floor = float(os.getenv("E5_MIN_SCORE", "0.79"))
            cutoff = max(floor, max(similarities.values(), default=-1.0) - 0.035)
            dense = {i: score for i, score in similarities.items() if score >= cutoff}
            rankings.append(dense)
    for ranking in rankings:
        for rank, i in enumerate(sorted(ranking, key=ranking.get, reverse=True)[:30], 1):
            scores[i] += 1 / (60 + rank)
    return [rows[i] for i, _ in scores.most_common(limit)]
