#!/usr/bin/env bash

export UV_NO_DEV=1
export UV_FROZEN=1
export UV_NO_SYNC=1

# WSGI
uv run -m gunicorn project.wsgi:application -c scripts/gunicorn_config.py

# ASGI
# python -m gunicorn project.asgi:application -k uvicorn.workers.UvicornWorker
