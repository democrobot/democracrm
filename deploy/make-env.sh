#!/bin/bash
# Writes the server's .env file with freshly generated secrets.
# Usage: deploy/make-env.sh HOSTNAME [EMAIL]
#
# With EMAIL, Caddy gets a public Let's Encrypt certificate; the server must
# then be reachable from the internet at HOSTNAME. Without it, Caddy makes its
# own certificate, which browsers warn about, for use on a private network.
set -euo pipefail

host="${1:?usage: deploy/make-env.sh HOSTNAME [EMAIL]}"
cd "$(dirname "$0")/.."

if [ -e .env ]; then
  echo ".env already exists. The database keeps the passwords it was created with, so it won't be replaced." >&2
  exit 1
fi

umask 077
cat > .env <<EOF
COMPOSE_FILE=compose.prod.yaml

SITE_HOST=$host
SITE_TLS=${2:-internal}
# Seconds browsers must insist on HTTPS. Raise it (31536000 is a year) once
# the site has a public certificate and is there to stay.
DJANGO_SECURE_HSTS_SECONDS=0

DJANGO_SECRET_KEY=$(openssl rand -hex 32)
DJANGO_ADMIN_URL=staff-$(openssl rand -hex 4)/
DB_ADMIN_PASSWORD=$(openssl rand -hex 24)
DB_OWNER_PASSWORD=$(openssl rand -hex 24)
DB_APP_PASSWORD=$(openssl rand -hex 24)

# Web processes. About two per CPU core, plus one.
WEB_CONCURRENCY=3

# Optional; see docs/configuration.md
PLURAL_API_KEY=
GEOCODIO_API_KEY=
CONGRESS_API_KEY=
MAPTILER_API_KEY=
POSTHOG_API_KEY=
SENTRY_DSN=
SENTRY_ENVIRONMENT=staging
EOF
echo "Wrote .env for https://$host/"
echo "The admin address is the DJANGO_ADMIN_URL line in .env."
