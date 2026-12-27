#!/usr/bin/env bash
# Run after building the UI and migrating the disposable verification database.
set -euo pipefail
: "${DATABASE_URL:?}" "${JWT_SECRET:?}" "${GITHUB_SHA:?}"
test -s frontend/dist/index.html
printf '%s\n' "$GITHUB_SHA" > REVISION
tar --exclude='__pycache__' --exclude='*.py[co]' --exclude='.env*' \
    --exclude='*.db*' --exclude='*.sqlite*' --exclude='*.log' \
    -czf release.tar.gz REVISION backend/app backend/migrations \
    backend/alembic.ini backend/requirements.txt frontend/dist ci/health.py deploy/activate.sh
rm REVISION
temp=$(mktemp -d)
cleanup() {
  if [[ -n "${pid:-}" ]]; then
    kill "$pid" 2>/dev/null || true
    wait "$pid" || true
  fi
  rm -rf "$temp"
}
trap cleanup EXIT
tar -xzf release.tar.gz -C "$temp"
cd "$temp/backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8122 > "$temp/server.log" 2>&1 &
pid=$!
if ! python ../ci/health.py 8122; then
  cat "$temp/server.log"
  exit 1
fi
kill -0 "$pid"
