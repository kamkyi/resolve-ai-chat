#!/bin/sh
# Prepare the database, then run the container's command.
set -e

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  python manage.py migrate --noinput
  python manage.py load_demo   # first start only: demo shops, users, orders (+ knowledge if GOOGLE_API_KEY is set)
fi

exec "$@"
