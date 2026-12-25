#!/usr/bin/env bash
# Use a dedicated test database, never a deployment database.
set -euo pipefail
python manage.py check
python manage.py makemigrations --dry-run --check
python manage.py migrate --noinput
python manage.py migrate --check
python manage.py spectacular --file openapi.yml --validate --fail-on-warn
python -m pytest -q
