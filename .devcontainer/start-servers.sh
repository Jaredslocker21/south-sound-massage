#!/bin/bash
set -e

cd "$(dirname "$0")/.."

set -a
source .local/env.sh
set +a

export DJANGO_DEBUG=True
export PUBLIC_HOSTING=False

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
