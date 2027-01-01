#!/bin/bash
# Writes an encrypted backup of the database and deletes old ones.
# Needs BACKUP_PASSPHRASE_FILE, a file holding the encryption passphrase.
# Optional: BACKUP_DIR (default /var/backups/democracrm) and
# BACKUP_KEEP_DAYS (default 14).
set -euo pipefail

passphrase="${BACKUP_PASSPHRASE_FILE:?set this to the file that holds the backup passphrase}"
dir="${BACKUP_DIR:-/var/backups/democracrm}"
keep="${BACKUP_KEEP_DAYS:-14}"
cd "$(dirname "$0")/.."
umask 077
mkdir -p "$dir"

file="$dir/democracrm-$(date -u +%Y%m%dT%H%M%SZ).dump.gpg"
partial="$file.partial"
trap 'rm -f "$partial"' EXIT

docker compose exec -T db pg_dump --username postgres --format custom democracrm \
  | gpg --batch --yes --pinentry-mode loopback --passphrase-file "$passphrase" \
      --symmetric --cipher-algo AES256 --output "$partial"
mv "$partial" "$file"
echo "Wrote $file"

# Only reached if the backup above worked, so failures never use up old copies.
find "$dir" -name 'democracrm-*.dump.gpg' -type f -mtime "+$keep" -delete
