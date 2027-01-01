#!/bin/bash
# Restores a backup into a new database, without touching the live one.
# Usage: deploy/restore.sh BACKUP_FILE NEW_DATABASE_NAME
# Needs BACKUP_PASSPHRASE_FILE, as deploy/backup.sh does.
set -euo pipefail

usage='usage: deploy/restore.sh BACKUP_FILE NEW_DATABASE_NAME'
backup="$(realpath "${1:?$usage}")"
target="${2:?$usage}"
passphrase="$(realpath "${BACKUP_PASSPHRASE_FILE:?set this to the file that holds the backup passphrase}")"
cd "$(dirname "$0")/.."

# Fails if the database already exists.
docker compose exec -T db createdb --username postgres --owner democracrm_owner --template template0 "$target"
gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$passphrase" --decrypt "$backup" \
  | docker compose exec -T db pg_restore --username postgres --dbname "$target" --exit-on-error

count=$(docker compose exec -T db psql --username postgres --dbname "$target" --tuples-only --no-align \
  --command 'SELECT count(*) FROM django_migrations')
echo "Restored into $target ($count migrations recorded)"
