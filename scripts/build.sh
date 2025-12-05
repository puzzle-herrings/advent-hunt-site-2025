#!/usr/bin/env bash

# Exit on error
set -o errexit

# UV_NO_DEV, UV_FROZEN, and UV_NO_SYNC are set as environment variables
echo "UV_NO_DEV=${UV_NO_DEV}"
echo "UV_FROZEN=${UV_FROZEN}"
echo "UV_NO_SYNC=${UV_NO_SYNC}"

# Install requirements
if [[ $DEMO_DATA ]]; then
    uv sync --group demo
else
    uv sync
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

echo "built $(date -u +"%Y-%m-%dT%H:%M:%SZ")" > .build_stamp
