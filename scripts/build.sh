#!/usr/bin/env bash

# Exit on error
set -o errexit

# Install requirements
if [[ $DEMO_DATA ]]; then
    uv sync --no-dev --group demo
else
    uv sync --no-dev
fi

# Convert static asset files
uv run manage.py collectstatic --no-input

# Apply any outstanding database migrations
uv run manage.py migrate --no-input

if [[ $CREATE_SUPERUSER ]]; then
    echo "Creating superuser..."
    uv run manage.py createsuperuser --no-input
fi

if [[ $DEMO_DATA ]]; then
    uv run manage.py create_demo_data
fi
