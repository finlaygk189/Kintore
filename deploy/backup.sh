#!/usr/bin/env bash
# Nightly copy of Kintore's database and photos. Keeps 14 days.
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HOME/kintore-backups"; mkdir -p "$OUT"
STAMP="$(date +%F)"
python3 -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d)" \
  "$APP_DIR/backend/kintore.db" "$OUT/kintore-$STAMP.db"
tar -czf "$OUT/photos-$STAMP.tar.gz" -C "$APP_DIR/backend" photos 2>/dev/null || true
find "$OUT" -type f -mtime +14 -delete
