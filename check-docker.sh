#!/bin/sh
# Local integration check. Leaves the demo running, never resets existing volumes.
set -eu
cd "$(dirname "$0")"
docker compose config -q
docker info >/dev/null
diagnose() {
    docker compose ps --all
    docker compose logs --tail=20 web ollama
}
trap 'code=$?; if [ "$code" -ne 0 ]; then diagnose || true; fi' EXIT
docker compose up -d --build web
model=$(docker compose exec -T web printenv OLLAMA_MODEL)
if ! docker compose exec -T ollama ollama show "$model" >/dev/null 2>&1; then
    docker compose run --rm pull
fi
base=http://127.0.0.1:8000
fetch() { curl --noproxy '*' -fsS --max-time 8 "$base/$1"; }
attempt=0
until fetch api/health/ >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 180 ]; then exit 1; fi
    sleep 5
done
fetch admin/login/ >/dev/null
fetch static/documents/workspace.css >/dev/null
fetch static/documents/Vazirmatn.woff2 >/dev/null
docker compose exec -T web python manage.py setup_search
docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py migrate --check
docker compose exec -T web python manage.py makemigrations --check --dry-run
docker compose exec -T web python manage.py evaluate_search
docker compose exec -T web python manage.py evaluate_qa
docker compose exec -T -e RUN_LIVE_LLM=1 web python manage.py test
fetch api/ready/
printf '\n'
fetch api/health/
printf '\nDocker verification passed.\n'
