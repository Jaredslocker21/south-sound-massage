#!/bin/bash
set -e

cd "$(dirname "$0")/.."

# Automatically synchronize main on startup.
if [ "$(git branch --show-current)" = "main" ]; then
    if [ -z "$(git status --porcelain)" ]; then
        echo "Synchronizing with GitHub..."
        timeout 30s git pull --ff-only origin main || echo "Sync unavailable. Continuing locally."
    else
        echo "Local changes detected. Automatic pull skipped."
    fi
fi


set -a
source .local/env.sh
set +a

export DJANGO_DEBUG=True
export PUBLIC_HOSTING=False
unset DATABASE_URL

port_open() {
    python3 -c "import socket; s=socket.socket(); exit(s.connect_ex(('127.0.0.1', $1)) != 0)"
}

if ! port_open 8000; then
    nohup python3 -m http.server 8000 \
        > /tmp/massage-server.log 2>&1 < /dev/null &
fi

cd shop

if ! port_open 8001; then
    nohup python manage.py runserver 0.0.0.0:8001 \
        > /tmp/django-server.log 2>&1 < /dev/null &
fi

echo "Checking development servers..."

for port in 8000 8001; do
    for attempt in $(seq 1 30); do
        if port_open "$port"; then
            break
        fi
        sleep 1
    done

    if ! port_open "$port"; then
        echo "Server failed to start on port $port"
        exit 1
    fi

    echo "Port $port ready."
done

echo "South Sound workspace ready."
