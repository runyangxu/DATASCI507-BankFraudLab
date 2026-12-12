#!/bin/sh
set -eu

export BANKFRAUD_SECRET_KEY="${BANKFRAUD_SECRET_KEY:-$(python -c 'import secrets; print(secrets.token_urlsafe(48))')}"
demo_database_dir="$(mktemp -d)"
export BANKFRAUD_DATABASE="$demo_database_dir/demo.sqlite3"

python banking_system/manage.py migrate --noinput
python banking_system/manage.py loaddata "$BANKFRAUD_WORK_DIR/demo_fixture.json"
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-7860}" --workers 1 --timeout 90
