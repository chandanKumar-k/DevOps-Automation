#!/usr/bin/env bash
# Run inside the new release, under a dedicated Linux user.
set -euo pipefail
umask 077
base="$HOME/apps/drivedesk"
release="$PWD"
[[ "$release" == "$base"/releases/build.* ]]
test -s "$base/staging.env"
test -s REVISION
python3.12 -m venv .venv
py="$release/.venv/bin/python"
"$py" -m pip install --quiet -r backend/requirements.txt
"$py" -m pip check
ln -s "$base/staging.env" backend/.env
(
  cd backend
  "$py" - <<'PY'
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

config = dotenv_values(".env")
url = make_url(config.get("DATABASE_URL") or "")
if url.drivername != "postgresql+psycopg" or not (url.database or "").endswith("_staging"):
    raise SystemExit("Use a separate psycopg database ending in _staging.")
if len((config.get("JWT_SECRET") or "").strip()) < 32:
    raise SystemExit("Set a dedicated staging signing key.")
PY
  "$py" -m alembic upgrade head
)
previous=$(readlink "$base/current" || true)
switch_to() {
  ln -s "$1" "$base/next-$$"
  mv -Tf "$base/next-$$" "$base/current"
}
switch_to "$release"
if systemctl --user restart drivedesk.service && "$py" ci/health.py 8122; then
  exit 0
fi
echo 'Staging health check failed. Restoring the earlier app if available.' >&2
if [[ -n "$previous" ]]; then
  switch_to "$previous"
  systemctl --user restart drivedesk.service
else
  systemctl --user stop drivedesk.service || true
  rm -f "$base/current"
fi
exit 1
