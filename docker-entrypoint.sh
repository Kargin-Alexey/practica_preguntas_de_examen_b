#!/bin/sh
set -eu

secret_file="/data/.app_secret"

if [ -z "${APP_SECRET:-}" ]; then
  if [ ! -s "$secret_file" ]; then
    python -c 'import secrets; print(secrets.token_hex(32))' > "$secret_file"
    chmod 600 "$secret_file"
  fi
  APP_SECRET="$(head -n 1 "$secret_file")"
  export APP_SECRET
fi

exec gunicorn \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers 2 \
  --threads 4 \
  --access-logfile - \
  wsgi:app
