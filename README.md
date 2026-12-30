# Roshan Document QA

Django + DRF + LangChain + Ollama. Supports Persian and English text, Word uploads, search, questions and evidence snapshots.

## Local Docker demo

Install Docker Compose v2. Stop any development server already using port 8000.
Run from the directory containing manage.py.

```sh
docker compose up --build -d
docker compose logs -f pull web
```

Wait for the Qwen download and Django startup. The web service also initializes E5 in /data/e5. Exit the log viewer with Ctrl+C.
The web container migrates its own SQLite database. Its first startup generates a key in the database volume.

```sh
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py check_llm
docker compose exec web python manage.py test
```

Open http://127.0.0.1:8000/admin/ and sign in. Add a Document with a title
and samples/aftab.docx. Save, then open Questions → Add and ask
«مرخصی سالانه چند روز است؟». The sample states ۳۷ روز. After submitting the question, inspect the answer and source snapshots on its detail page. Try «پایتخت ژاپن چیست؟» for missing evidence.
Use docker compose down to stop. Named volumes retain the database and model.
The initial build and model pull need internet. Ollama runs inside the Compose network.
CPU inference in a VM may be slower than a native server.

## Native setup

Python 3.13, Ollama running locally, and a fresh checkout:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c 'from pathlib import Path; import secrets; p = Path(".django-secret-key"); p.touch(mode=0o600, exist_ok=False); p.write_text(secrets.token_urlsafe(50))'
python manage.py migrate
python manage.py createsuperuser
python manage.py setup_search
python manage.py test
ollama pull qwen2.5:1.5b
python manage.py check_llm
python manage.py runserver
```

Generate the local key once or set DJANGO_SECRET_KEY. Never share keys or the database.
Override OLLAMA_MODEL or OLLAMA_BASE_URL in the process environment as needed.
See [API.md](API.md) for permissions, examples and error responses.

## Design and limits

- Documents store full extracted text. The original upload is discarded. Top-level paragraphs and table rows are read in order. Embedded images, nested tables, headers and OCR are outside scope.
- For small collections the retriever chunks on demand, so edits and deletions take effect on the next search. Each chunk has at most 500 characters, with up to 65 characters of overlap after trimming. Persian/Arabic variants, digits and diacritics are normalized for search only.
- BM25 ranks exact terms. Character trigram cosine similarity handles partial spellings. Multilingual E5-small (Xenova quantized ONNX) embeds questions and excerpts with query/passage prefixes, masked mean pooling and L2 normalization. Cosine matches within 0.035 of the best score and above a configurable floor (E5_MIN_SCORE, default 0.79) participate in reciprocal rank fusion alongside both lexical rankings. These thresholds are heuristics, not probabilities. Each list contributes 1/(60+rank) for its first 30 hits. Send at most four excerpts to the model.
- The E5 files are verified against SHA-256 digests on setup. If absent, only the lexical strategies run. Retry setup_search, then restart web workers after changing model files. Dense vectors use an in-memory cache keyed by title and passage content. Search scans the corpus, so larger collections need a persistent index. SQLite is sufficient for the demo.
- LangChain combines the prompt and local chat model. Citation IDs must refer to retrieved excerpts. Digits are normalized and a response with numbers absent from its cited texts is rejected. This conservative guard cannot check factual entailment and can suppress valid calculations. No candidates or no selected evidence returns an explicit unknown answer. Model errors are reported separately.
- History keeps evidence snapshots even after source edits or deletion. Remove related questions separately if the snapshots must also be erased. All readers share one corpus.
- The Compose stack is for a localhost demonstration. For HTTPS deployments, set DJANGO_SETTINGS_MODULE=config.production, DJANGO_SECRET_KEY and DJANGO_ALLOWED_HOSTS (explicit comma-separated names), and use a production server. Check HTTPS proxy handling before deployment. Review HSTS subdomains and preloading only when the domain supports them.

## Verification

Run `python manage.py evaluate_search` to recreate a ten-query Persian
retrieval smoke check in an isolated test database. It compares BM25, lexical fusion and hybrid retrieval (when E5 is available)
on synthetic data, not general semantic quality or model accuracy.
Run `RUN_LIVE_LLM=1 python manage.py test documents.test_qa.LiveModelTest`
with Ollama available to exercise a real upload, retrieval and cited answer.
The default suite skips live checks. RUN_LIVE_LLM=1 enables both API and workspace checks.

For a full Docker smoke run from the project root use `./check-docker.sh`.
This builds and starts the demo, downloads the configured model and E5 weights,
then checks migrations, benchmarks search, runs tests including live inference,
and checks the public health endpoint. It leaves the services running.

### Comparing document versions

In Admin → Questions → Add, choose a document to restrict retrieval to its text.
Leave the selection empty for corpus-wide retrieval. See API.md for the same
filter in search and question requests. Evidence highlights are selected from
the saved excerpt. Numeric checks reject unsupported digits and some mismatched
units (e.g. days vs hours). They may reject valid conversions and cannot
guarantee that a number belongs to the right topic.

## Persian workspace

Open the root URL (http://127.0.0.1:8000/ with Compose) and sign in as
a staff user with view_document permission. Use the top link to add the sample
DOCX in Admin if you have add_document permission. Return via “View site”.
Choose a document or search across all documents. The result shows the quote
and an expandable copy of the full retrieved passage. History is private to
the signed-in user and searchable by question or answer. Use the separate
Admin interface to manage documents and review records with admin permissions.

## Offline examples

Open [remote work](previews/remote.html), [annual leave](previews/leave.html)
or [missing evidence](previews/unknown.html) in a browser. These are read-only
HTML snapshots of real Django responses from an isolated sample database.
They contain no credentials. Inputs are disabled for offline review.

[Admin screenshot](previews/admin.png) shows an actual saved answer with its source. The account header has been cropped for privacy.

For direct numeric lookups, a matching table label narrows validation to
the best matching row(s). A number from a different row may otherwise appear
valid. Labels are matched by word overlap, so paraphrases may fall back to
whole-excerpt checks. Multi-row comparisons and arithmetic remain limited.
If E5 initialization fails, a warning is logged and lexical search continues.
Run setup_search and restart the web process to restore semantic retrieval.

### Slow Ollama responses
Compose allows 300 seconds of read inactivity for CPU inference (native default
90 seconds). Connection timeout is 5 seconds. Override with OLLAMA_READ_TIMEOUT
in seconds before starting Compose. On a 503, check the exception class and
elapsed time printed by the test run and inspect docker compose logs --tail=50 ollama.

For repeated questions, retrieval runs again before reusing a validated model
response. Django's process-local cache holds results for up to ten minutes,
keyed by model, exact question and ordered source snapshots in the shared
corpus. The history is still written separately per user. A single lexical
hit in a one-chunk corpus needs no semantic reranking. Ollama is asked to
keep the model in memory for 20 minutes, subject to available memory.

## Feedback and evidence

Run migrations before using an existing database. The workspace supports
copying answers and rating them. Select the same vote again to clear it.
Expand the source for the highlighted quote. The quote is a line selected
for relevance, not a guarantee of accuracy.

The Admin home page reports document and question counts, mean processing
time (including cache hits, excluding older untimed rows), and positive
votes divided by all active votes. Superusers see all questions. Other
staff with document and question read permissions see their own question
metrics and the shared document count.

Admin and REST document forms compare NFC-normalized text with collapsed
whitespace, including DOCX extracts. Existing copies are retained. The check
scans the corpus and does not guarantee uniqueness across simultaneous writes.

### Local verification notes

The Compose web health check confirms Django is responding. For end-to-end
verification run `sh check-docker.sh`. This checks the login page, CSS and font,
database migrations, E5, and real model answers. It reuses an installed Ollama
model. Run `docker compose run --rm pull` to refresh it explicitly.
Compose uses its own session and CSRF cookies, so sign in again after upgrading.
The local and Docker databases remain separate. Use the same model tag for
setup and verification. Existing named volumes are preserved.

For numeric Persian table questions, the validator checks the modifiers before
«چند» or «چقدر» against the matching row. This avoids treating annual leave as
sick leave in the sample. It is conservative and may reject synonyms.
