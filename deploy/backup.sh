#!/bin/sh
set -eu
umask 077
dir="${1:-./backups}"
mkdir -p "$dir"
file="$dir/domainflow-$(date -u +%Y%m%dT%H%M%SZ)-$$.dump"
tmp="$file.partial"
trap 'rm -f "$tmp"' EXIT HUP INT TERM
docker compose exec -T db pg_dump -U domainflow -d domainflow -Fc > "$tmp"
test -s "$tmp"
docker compose exec -T db pg_restore -l < "$tmp" > /dev/null
mv "$tmp" "$file"
printf 'Backup created: %s\n' "$file"
