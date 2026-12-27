# Roshan Document QA

The current API manages text documents. DOCX ingestion and question answering are pending.

## Local development

Run from the directory containing manage.py with Python 3.13.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c 'from pathlib import Path; import secrets; p = Path(".django-secret-key"); p.touch(mode=0o600, exist_ok=False); p.write_text(secrets.token_urlsafe(50))'
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Generate the local key once per checkout. Alternatively set DJANGO_SECRET_KEY in the process environment. Never share the key or the local database.

Run tests with `python manage.py test documents`.

- GET /api/health/
- GET, POST /api/documents/
- GET, PUT, PATCH, DELETE /api/documents/<id>/
- /admin/ for staff

## Access

Sign in at /admin/ with the local superuser before opening /api/documents/ in the same browser. The document API accepts session authentication (with CSRF protection) or HTTP Basic authentication. Use HTTPS outside localhost. Anonymous requests return 403. The health endpoint is public.

Document operations require Django model permissions. GET and HEAD require view_document, POST requires add_document, PUT and PATCH require change_document, and DELETE requires delete_document. Each permission applies to all documents.

## Deployment settings

The default configuration is for local development. For an HTTPS deployment set
DJANGO_SETTINGS_MODULE=config.production, DJANGO_SECRET_KEY to a fresh secret,
and DJANGO_ALLOWED_HOSTS to a comma-separated list of explicit hostnames.
Run python manage.py check --deploy with these environment variables.
The application must receive the correct HTTPS scheme. Configure a trusted proxy
separately if terminating TLS upstream. HSTS is enabled for one hour.

Two deployment warnings are expected by default. Keep DJANGO_HSTS_SUBDOMAINS
and DJANGO_HSTS_PRELOAD unset until the domain owner confirms HTTPS coverage
and preload requirements. A value of 1 enables the corresponding directive.
