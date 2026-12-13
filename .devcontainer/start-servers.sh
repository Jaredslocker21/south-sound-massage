#!/bin/bash

set -e

cd /workspaces/south-sound-massage

source .local/env.sh

nohup python3 -m http.server 8000 \
    > /tmp/massage-server.log 2>&1 < /dev/null &

cd shop

nohup python manage.py runserver 0.0.0.0:8001 \
    > /tmp/django-server.log 2>&1 < /dev/null &
