#!/usr/bin/env bash
# Create a PostgreSQL custom-format backup without ever leaving a partial dump.
#
# Required environment (consumed by libpq):
#   PGDATABASE  database name (also used in the dump filename)
#   PGUSER      database role
#   PGHOST      database host
#   PGPASSWORD  password, or use a ~/.pgpass file instead
#
# Usage: scripts/backup_postgres.sh [backup_dir]
# Existing backups are never deleted or overwritten.
set -euo pipefail

: "${PGDATABASE:?PGDATABASE must be set}"
: "${PGUSER:?PGUSER must be set}"
: "${PGHOST:?PGHOST must be set}"

if ! command -v pg_dump >/dev/null 2>&1; then
    printf 'error: pg_dump not found in PATH (install the PostgreSQL client tools)\n' >&2
    exit 1
fi

# Dumps may contain sensitive data: 0700 directories, 0600 files.
umask 077

backup_dir="${1:-backups}"
mkdir -p -- "$backup_dir"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_path="$backup_dir/${PGDATABASE}_${timestamp}.dump"
tmp_path="$(mktemp -- "$backup_dir/.${PGDATABASE}_${timestamp}.XXXXXX.partial")"

cleanup() {
    if [[ -n "${tmp_path:-}" && -e "$tmp_path" ]]; then
        rm -f -- "$tmp_path"
    fi
}
trap cleanup EXIT

printf 'Dumping database %s from %s to %s\n' "$PGDATABASE" "$PGHOST" "$tmp_path"
pg_dump --format=custom --file="$tmp_path"

if [[ ! -s "$tmp_path" ]]; then
    printf 'error: pg_dump produced an empty dump; nothing was written\n' >&2
    exit 1
fi

if command -v pg_restore >/dev/null 2>&1; then
    pg_restore --list "$tmp_path" >/dev/null
else
    printf 'warning: pg_restore not found; skipping dump verification\n' >&2
fi

# Publish the dump only after it is complete. -n guarantees an existing
# backup is never overwritten.
mv -n -- "$tmp_path" "$backup_path"
if [[ -e "$tmp_path" ]]; then
    printf 'error: backup already exists, refusing to overwrite: %s\n' "$backup_path" >&2
    exit 1
fi

trap - EXIT
printf 'Created PostgreSQL backup: %s\n' "$backup_path"
