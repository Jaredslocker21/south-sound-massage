#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."

umask 077
mkdir -p .local

if [ ! -f .local/env.sh ]; then
    python3 -c 'import secrets; print("export SECRET_KEY=" + secrets.token_hex(48))' > .local/env.sh
fi

set -a
source .local/env.sh
set +a

export DJANGO_DEBUG=True
export PUBLIC_HOSTING=False
unset DATABASE_URL

cd shop
mkdir -p media

python manage.py migrate --noinput
python manage.py check

echo "South Sound development environment ready."
