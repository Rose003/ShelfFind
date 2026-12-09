#!/usr/bin/env bash
# End-to-end run of scenarios A–H against stand-in external services (no internet needed).
# Needs: pip install playwright pillow && playwright install chromium
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/fake_sources.py" & FAKE=$!
cd "$HERE/../backend"
export DJANGO_DEBUG=0 DJANGO_SECURE_COOKIES=0 DJANGO_SECRET_KEY=e2e-only-secret-key REVIEWER_ACCESS_CODE=e2e-reviewer-code AUTH_RATE_LIMIT=1000/min IDENTIFY_RATE_LIMIT=1000/min DJANGO_ALLOWED_HOSTS=127.0.0.1 DATABASE_URL="sqlite:///$HERE/e2e.sqlite3"
export OPEN_LIBRARY_SEARCH_URL=http://127.0.0.1:8099/search.json NOMINATIM_URL=http://127.0.0.1:8099/nominatim/search OVERPASS_URLS=http://127.0.0.1:8099/api/interpreter,http://127.0.0.1:8099/mirror/api/interpreter OPEN_METEO_GEOCODING_URL=http://127.0.0.1:8099/open-meteo/search CATALOGUE_URL_OVERRIDES=strathmore=http://127.0.0.1:8099/strathmore
rm -f "$HERE/e2e.sqlite3"
python3 manage.py migrate -v0 && python3 manage.py collectstatic --noinput -v0
gunicorn config.wsgi -b 127.0.0.1:8001 & APP=$!
trap 'kill $APP $FAKE 2>/dev/null; rm -f "$HERE/e2e.sqlite3"' EXIT
sleep 2
python3 "$HERE/run.py"
