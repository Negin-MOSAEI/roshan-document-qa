# Engineering review and verification

## Scope and requirement traceability

The original assessment calls for Django, Docker, LangChain, a usable API,
Django Admin, document CRUD and DOCX text extraction, advanced retrieval,
grounded answers, history, and a ZIP with source, setup instructions, a screenshot,
API documentation and sample data. The choice of model and architecture is open.
Readability and simplicity take priority over unnecessary infrastructure.

| Requirement | Implementation / verification |
|---|---|
| Django, Docker, LangChain | config, Dockerfile, Compose, LangChain prompt and ChatOllama |
| Document management / full readable body text | Document model, Admin form, REST document endpoints, DOCX ingestion limits |
| Text search and advanced retrieval | BM25, character trigrams, multilingual E5 and reciprocal rank fusion |
| Question registration, generation, history | Question model, Admin, REST endpoints, workspace, immutable evidence snapshots |
| Deliverables | README.md, API.md, previews/admin.png, samples/aftab.docx and source archive |
| Local model | Ollama Qwen 2.5 1.5B avoids API-key requirements; model is configurable |

## Request flow

Authenticated reader → validated question and optional scope → SQLite document
scan → chunking and normalization → lexical and optional dense rankings → rank
fusion (top four excerpts) → LangChain structured prompt → Ollama →
source-ID and numeric/currency checks → saved question and evidence snapshot.
Empty retrieval or rejected evidence results in an explicit unknown answer;
an unavailable, busy or malformed model yields a retryable service error.
The history owner is enforced independently of the shared document corpus.

## Findings and decisions

| Priority | Finding | Action / remaining limitation |
|---|---|---|
| High | Repeat lexical queries rebuilt token counts and trigrams | Bounded content-keyed LRU; no stale results after edits or deletions |
| High | Default 300-entry cache thrashed during a 320-passage semantic scan | Separate 2,048-entry dense vector cache; query vectors cached too |
| High | Grouped/signed numbers and monetary magnitude could be mismatched | Normalize grouped numbers and signs; validate amount, scale and currency |
| High | Unbounded concurrent local LLM requests could queue and time out | One uncached inference per web process; busy requests return 503 |
| Medium | Ranked chunks from one document could inflate document-level metrics | Deduplicate relevance for Recall@4 and binary nDCG@4 |
| Medium | Optional encoder could initialize twice on simultaneous cold requests | Serialize encoder initialization; lexical fallback on encoder failure |
| Medium | Exact duplicate detection scans the corpus and has a concurrent-write race | Existing validation preserved; transactional fingerprint uniqueness is a future database change |
| Medium | Shared corpus and full-text scanning limit scale | Explicit document-scoped search and bounded input/cache; persistent index, pagination and PostgreSQL are future scaling options |
| Medium | Small LLM can give incomplete or incorrect answers despite citations | Explicit abstention, structured sources, regression tests and per-case evaluation; not a full entailment or injection defense |
| Low | In-memory cache is not shared across worker processes | Deliberate single-instance demo; external caching/queue when measured traffic warrants it |

The default Compose deployment is localhost-only, not a production-facing
server. Production settings disable DEBUG and enforce HTTPS; deploying requires
a real TLS termination configuration, explicit hosts, secrets and operational
monitoring. A shared multi-tenant deployment would also require document-level
authorization and deletion/retention policies. No secret key, model weights,
personal database or private environment files are included in the archive.

## Reproducible performance evidence

Run `python manage.py benchmark_retrieval` on an isolated synthetic database.
The workload is 12 documents, 642 chunks, 36 timed lexical queries after one cold
query, on the same local setup. No LLM is called.

| Metric | Baseline | Content-keyed lexical statistics |
|---|---:|---:|
| Cold search (ms, one observation) | 358.00 | 144.66 |
| Warm median (ms) | 134.90 | 3.03 |
| Warm p95 (ms) | 294.06 | 3.72 |

The SHA-256 signature of all ordered result excerpts was identical before and
after (`2d487cfa929fe7be0710b0ca937e093a3a6c004e29b5ee79044c9519ce8ad117`).
This is a repeated small-corpus lexical benchmark, not an end-to-end LLM or
production latency claim. Cold timing is a single observation and varies.

A separate controlled test replaced the embedding function with deterministic
384-dimensional vectors for 320 passages. The original shared cache performed
321 embeddings on both cold and identical warm queries. The revised cache
performs 321 on cold, zero for an identical warm query and one for a different
warm question, with identical scores. This measures computation counts, not
real-model latency. The cache is process-local, bounded and expires after one
hour; a larger corpus can still exceed capacity. Lexical LRU entries are limited
to 32 documents of <=50,000 characters each. Deleted text is not searched but
may remain in memory until evicted or restarted. Actual process memory and
multi-worker throughput were not profiled.

## Quality and reproducibility

`python manage.py evaluate_search` compares lexical and hybrid retrieval on ten
synthetic cases. The previous Docker run measured BM25/lexical Hit@1 0.80 and
hybrid 0.90 (MRR@4 0.95). The independent 15-case evaluation has 12 answerable
and three unanswerable cases; binary document labels are small and synthetic.
Final retrieval metrics on the native setup: Hit@1, Hit@4, Recall@4, MRR@4,
nDCG@4 and evidence Hit@4 all 1.0 for the 12 answerable cases. Unanswerable cases
are excluded from ranking metrics and judged separately by abstention in live
mode. Repeated chunks from a single document cannot count twice as relevant.

`python manage.py evaluate_qa --live --json` measures answer/citation matching,
abstention, model failures and response latency. Token matching is not semantic
entailment. The previous measured baseline was 13/15 passing (10/12 answerable,
3/3 abstentions), and the previous prompt-hint experiment was discarded because
it did not improve quality and increased latency. A single injection probe is
not proof of security. The final local live run also passed 13/15 cases (10/12 answerable and 3/3 abstentions), with zero model errors and a 5.063-second median response time. The previous observed median was 6.24 seconds; these are separate runs and not a controlled inference-speed comparison. All 87 tests, including two live-model tests, passed. The remaining known issues are incomplete staff roles
and confusion between a required receipt and an article number. A larger,
independently labeled benchmark and stronger model comparison would be required
before deploying for consequential use.

## Verification and release

- `python -m pip check`: local dependency consistency (not an external CVE audit).
- `python manage.py check`, `makemigrations --check --dry-run`: Django configuration and migration drift.
- `RUN_LIVE_LLM=1 python manage.py test`: includes actual Ollama calls.
- `docker compose config -q` and `sh -n check-docker.sh`: static validation.
- `sh check-docker.sh`: full container build, model readiness, retrieval and live tests. The previous version passed on Docker Desktop; re-run after changes.

No vector database, distributed task queue or heavy reranking model is required
for the assessment's small corpus. These are potential follow-ups, not claims
of completed production deployment.


## Final adversarial regression review

The prior implementation was challenged with concrete counterexamples before
changing it. The following three cases exposed real limitations even though the
previous 87 tests passed:

| Counterexample | Prior behavior | Revised behavior |
|---|---|---|
| Source says ۵ میلیون تومان, model responds ۵ | Accepted the bare digit | Rejects an amount with no currency/magnitude |
| Expected ۳۷ روز, evaluator receives ۳۷ ساعت | Counted as a pass because digit matched | Requires the expected unit and rejects unrelated numeric alternatives |
| Annual leave ۳۷ days and sick leave ۵ days, question asks leave duration without category | Could accept either value | Detects ambiguous numeric table rows before inference |

The earlier generic-leave unit test covered a single matching row, not
competing categories. It remains valid. The new tests exercise conflicting
categories, conflicting versions of the same table label, duplicates and
explicit document scope. If two retrieved documents give different values for
the same label, the pipeline abstains rather than choosing an arbitrary one.
Only direct Persian/English quantity questions and pipe-separated table rows
are covered; prose conflicts, complex comparisons and retrieval misses remain
limitations. Abstention uses the existing unknown-answer response.

The 15-case evaluation now checks explicit units for direct duration and
location probes, and rejects unexpected extra digits in single-fact numeric
cases. It is still a small synthetic benchmark, not a semantic entailment
checker; its earlier scores used a weaker matching rule. The revised
performance/quality figures should be described with this distinction.

Reproduce the six regression tests with:

```sh
python manage.py test documents.test_final_review -v 2
```

Final native verification: 93/93 tests (including two live Ollama tests);
strict benchmark: 13/15 passed, 12/12 answerable retrieval hits at rank 1,
3/3 abstentions, zero model errors, observed median response 3.401 seconds.
The same two model-generation errors remain. This latency is a separate
observation, not a controlled comparison. Dependency consistency, migration
drift, Docker Compose syntax and the production Django deployment check were
reviewed. The deployment check reported only the intentionally opt-in HSTS
subdomain and preload warnings (W005/W021); enabling these requires control
of the deployment domain. The full Docker runtime must be re-verified for
this revision.

This review is evidence of iterative testing and code review, not a claim
that every possible hallucination or conflict is detected.
