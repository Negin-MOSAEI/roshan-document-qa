#!/bin/sh
set -eu
if [ -z "${DJANGO_SECRET_KEY:-}" ] && [ ! -s "$DJANGO_KEY_PATH" ]; then
    (umask 077; python -c "import secrets; print(secrets.token_urlsafe(50))" > "$DJANGO_KEY_PATH")
fi
python manage.py migrate --noinput
python manage.py setup_search || echo "E5 unavailable. Using lexical retrieval."
exec python manage.py runserver 0.0.0.0:8000 --noreload
