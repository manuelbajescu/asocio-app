#!/bin/sh
# Run migrations on start, then the container command.
set -e
if [ "${SKIP_MIGRATIONS:-0}" != "1" ]; then
  python manage.py migrate --noinput
fi
exec "$@"
