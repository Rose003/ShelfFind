#!/usr/bin/env bash
# Render build step: build React (if Node is available), then prepare Django.
set -o errexit

if command -v npm >/dev/null 2>&1; then
  (cd frontend && npm ci && npm run build)
else
  echo "npm not found - using the pre-built backend/frontend_dist committed to the repo"
fi

pip install -r backend/requirements.txt
cd backend
python manage.py collectstatic --noinput
python manage.py migrate --noinput
