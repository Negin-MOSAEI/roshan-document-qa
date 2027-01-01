# Document QA HTTP API

Base URL http://127.0.0.1:8000/api/ . Paths include trailing slashes.
Use a Django admin session (CSRF required for writes) or HTTP Basic over localhost or HTTPS.
Anonymous document requests return 403. The superuser has all permissions.

| Method | Path | Permission | Success |
|---|---|---|---|
| GET | health/ | public | 200 status and service (liveness) |
| GET | ready/ | public | 200 ready or 503 not ready |
| GET | documents/ | view_document | 200 list |
| POST | documents/ | add_document | 201 document |
| GET | documents/{id}/ | view_document | 200 document |
| PUT or PATCH | documents/{id}/ | change_document | 200 updated document |
| DELETE | documents/{id}/ | delete_document | 204 |
| GET | search/?q=... | view_document | 200 ranked excerpts |
| POST | questions/ | view_document | 201 saved answer |
| GET | questions/ | view_document | 200 own history |
| GET | questions/{id}/ | view_document | 200 own answer |

Use your username in place of admin. curl prompts for the password.

```sh
base=http://127.0.0.1:8000/api
curl -u admin -F 'title=آفتاب' -F 'file=@samples/aftab.docx' "$base/documents/"
curl -u admin -G --data-urlencode 'q=مرخصی' "$base/search/"
curl -u admin -H 'Content-Type: application/json' -d '{"question":"مرخصی سالانه چند روز است؟"}' "$base/questions/"
curl -u admin "$base/questions/"
```

For POST and PUT provide title (1–255 characters) and either content (text) or file
(multipart DOCX, at most 5 MiB compressed, 20 MiB expanded, 1000 archive entries).
Text input and extracted DOCX content are limited to 250,000 characters per document; oversized input returns 400, without truncation.
PATCH accepts partial fields. Example JSON body:

```json
{"title":"Policy","content":"Staff may work remotely twice per week."}
```

Document responses include id, title, content, created_at and updated_at.
Search accepts 1–500 characters. Each result includes document_id, title, chunk
(one-based) and text. Ask a 1–500 character question.
Example response shape (illustrative values):

```json
{"id":1,"question":"مرخصی سالانه چند روز است؟","answer":"۳۷ روز","sources":[{"document_id":1,"title":"آفتاب","chunk":1,"text":"مرخصی سالانه | ۳۷ روز"}],"model_name":"qwen2.5:1.5b","created_at":"2026-12-28T10:00:00Z"}
```

An empty sources list indicates insufficient evidence. An empty model_name
means no candidate was found or conflicting numeric table evidence was detected before generation, and the model was skipped.
400 invalid fields, 403 forbidden, 404 unknown item or another user's question,
405 unsupported method, 503 model unavailable, busy, timed out or invalid response (no question saved). For a busy model, retry shortly; a process accepts one uncached inference at a time.

### Restrict retrieval to one document

Use GET `/api/search/?q=مرخصی&document_id=1` or POST `/api/questions/`
with `{"question":"مرخصی چند روز است؟","document_id":1}`.
Omit the optional ID to search all documents. An unknown ID returns 400.
The filter is applied before ranking and generation. It is request-only.
Each new source includes a verbatim `quote` selected by numeric overlap and
shared terms, plus the full `text` snapshot. Older records may lack a quote.
This highlight is a reading aid, not a proof of factual entailment.

### Feedback and timing

POST `/api/questions/{id}/rating/` with JSON `{"rating":"up"}`,
`{"rating":"down"}` or `{"rating":"clear"}`. Only the owner with document
read permission can rate a saved answer. Success returns 200 with the new
rating (empty string when cleared). Unknown values return 400, another
user's question returns 404. Repeating a vote replaces it.

Question responses include read-only `rating` and `response_ms` (null for
older records). The latter times retrieval, generation or cache lookup and
answer checks before storage. Document create/update requests return 400
on duplicate extracted text, ignoring whitespace differences.


### Readiness

`GET /api/ready/` checks database access and the Ollama model registry, without
calling inference. It does not expose connection details or exception messages.

```json
{"status":"ready","database":"ok","ollama":"ok","semantic":"files_present"}
```

Returns 503 when database or Ollama is unavailable or the configured model is
missing. Semantic file absence reports `lexical_only` and does not prevent
readiness; file presence does not guarantee that the encoder loads.
