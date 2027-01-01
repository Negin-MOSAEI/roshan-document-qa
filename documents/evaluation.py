"""Binary document-level ranking metrics for labeled synthetic test cases."""
import math


def relevance_metrics(ranked_ids, relevant_ids, k=4):
    """Count a relevant document only once, even if several chunks match."""
    relevant = set(relevant_ids)
    if not relevant:
        raise ValueError("Ranking metrics require at least one relevant document.")
    seen = set()
    dcg = 0.0
    rank = 0
    for i, doc_id in enumerate(ranked_ids[:k], 1):
        if doc_id in relevant and doc_id not in seen:
            seen.add(doc_id)
            dcg += 1 / math.log2(i + 1)
            if not rank:
                rank = i
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return {"rank": rank, "recall": len(seen) / len(relevant), "ndcg": dcg / ideal}
