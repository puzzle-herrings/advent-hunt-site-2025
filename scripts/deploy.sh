#!/usr/bin/env bash

# UV_NO_DEV, UV_FROZEN, and UV_NO_SYNC are set as environment variables
echo "UV_NO_DEV=${UV_NO_DEV}"
echo "UV_FROZEN=${UV_FROZEN}"
echo "UV_NO_SYNC=${UV_NO_SYNC}"

[[ -f .build_stamp ]] || { echo "build stamp missing; run scripts/build.sh first" >&2; exit 1; }

# WSGI
uv run -m gunicorn project.wsgi:application -c scripts/gunicorn_config.py

# ASGI
# python -m gunicorn project.asgi:application -k uvicorn.workers.UvicornWorker
