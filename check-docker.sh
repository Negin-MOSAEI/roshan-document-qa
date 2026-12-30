#!/bin/sh
# Local integration check. Leaves the demo running, never resets existing volumes.
set -eu
cd "$(dirname "$0")"
docker compose config -q
docker info >/dev/null
docker compose up -d --build web
docker compose run --rm pull
attempt=0
until curl -fsS --noproxy '*' http://127.0.0.1:8000/api/health/ >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 180 ]; then
        docker compose logs --tail=30 web
        exit 1
    fi
    sleep 5
done
docker compose exec -T web python manage.py setup_search
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py evaluate_search
docker compose exec -T -e RUN_LIVE_LLM=1 web python manage.py test
curl -fsS http://127.0.0.1:8000/api/health/
