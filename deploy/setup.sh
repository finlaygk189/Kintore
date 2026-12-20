#!/usr/bin/env bash
# Sets Kintore up as a service on the server, next to Yotei, reachable over Tailscale only.
# Run from inside the Kintore folder:  bash deploy/setup.sh
# Safe to run again (it updates and restarts). Yotei's nightly update runs it when there's a new version.
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-5070}"   # not 5060: browsers refuse that port (it's for phone calls)
RUN_USER="$(whoami)"
YOTEI_DIR="${YOTEI_DIR:-$HOME/Yotei}"
ENV="$APP_DIR/.env"

if ! command -v tailscale >/dev/null; then echo "Tailscale isn't installed on this server." >&2; exit 1; fi
TS_IP="$(tailscale ip -4 | head -n1)"
TS_NAME="$(tailscale status --self --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
HOST="${TS_NAME:-$TS_IP}"

touch "$ENV"; chmod 600 "$ENV"

# Password: the same one as Yotei, so there's only one to remember.
if ! grep -q '^KINTORE_PASSWORD=.' "$ENV"; then
  YP="$(grep '^YOTEI_PASSWORD=' "$YOTEI_DIR/.env" 2>/dev/null | head -n1 | cut -d= -f2- || true)"
  if [ -n "$YP" ]; then
    printf "# Login password (same as Yotei's)\nKINTORE_PASSWORD=%s\n" "$YP" >> "$ENV"
    echo "Using your Yotei password for Kintore too."
  else
    echo "Choose a password for Kintore."
    while true; do
      read -rsp "Password: " P1; echo; read -rsp "Same again: " P2; echo
      case "$P1" in *"'"*) echo "Please don't use the ' character."; continue ;; esac
      if [ -n "$P1" ] && [ "$P1" = "$P2" ]; then break; fi
      echo "They didn't match (or were empty). Try again."
    done
    printf "KINTORE_PASSWORD='%s'\n" "$P1" >> "$ENV"
  fi
fi

# Link to Yotei: a shared key so finished workouts tick the gym session there.
if [ -f "$YOTEI_DIR/.env" ]; then
  KEY="$(grep '^YOTEI_TOKEN=' "$ENV" | cut -d= -f2- || true)"
  [ -z "$KEY" ] && KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  sed -i '/^YOTEI_URL=/d; /^YOTEI_TOKEN=/d' "$ENV"
  printf "YOTEI_URL=http://%s:5050\nYOTEI_TOKEN=%s\n" "$TS_IP" "$KEY" >> "$ENV"
  if ! grep -q "^KINTORE_TOKEN=$KEY\$" "$YOTEI_DIR/.env"; then
    sed -i '/^KINTORE_TOKEN=/d' "$YOTEI_DIR/.env"
    printf "KINTORE_TOKEN=%s\n" "$KEY" >> "$YOTEI_DIR/.env"
    sudo systemctl restart yotei 2>/dev/null || true
  fi
  # Give Yotei's gym sessions a "Start in Kintore" button (unless you've set your own address).
  if [ -f "$YOTEI_DIR/backend/yotei.db" ]; then
    python3 - "$YOTEI_DIR/backend/yotei.db" "http://$HOST:$PORT" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('kintore_url', ?)", (sys.argv[2],))
# Port 5060 was the first choice, but browsers block it, so move anything still pointing there.
c.execute("UPDATE settings SET value = ? WHERE key = 'kintore_url' AND value LIKE '%:5060%'", (sys.argv[2],))
c.commit()
PY
  fi
  echo "Linked to Yotei."
else
  echo "Yotei wasn't found at $YOTEI_DIR, so Kintore isn't linked to it."
fi

echo "Installing Python packages..."
cd "$APP_DIR/backend"
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt
.venv/bin/flask --app app seed

echo "Creating the kintore service..."
sudo tee /etc/systemd/system/kintore.service >/dev/null <<UNIT
[Unit]
Description=Kintore gym tracker
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=$RUN_USER
WorkingDirectory=$APP_DIR/backend
ExecStart=$APP_DIR/backend/.venv/bin/gunicorn --workers 1 --threads 4 --bind $TS_IP:$PORT app:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now kintore
sudo systemctl restart kintore

echo "Setting up nightly backups (03:40)..."
LINE="40 3 * * * bash $APP_DIR/deploy/backup.sh >/dev/null 2>&1"
EXISTING="$(crontab -l 2>/dev/null | grep -v 'Kintore/deploy/backup.sh' | grep -v "$APP_DIR/deploy/backup.sh" || true)"
printf '%s\n%s\n' "$EXISTING" "$LINE" | sed '/^$/d' | crontab -

# Add (or correct) Kintore's tile on the hub.
if [ -f "$HOME/hub/apps.json" ]; then
  python3 - "$HOME/hub/apps.json" "http://$HOST:$PORT" "https://$HOST:8445" <<'PY'
import json, sys
p = sys.argv[1]; apps = json.load(open(p))
tile = next((a for a in apps if a.get("name") == "Kintore"), None)
if tile is None:
    tile = {"name": "Kintore", "description": "Gym: routines, PRs and progress", "icon": "筋", "color": "#C2410C"}
    apps.append(tile)
tile["url"], tile["https_url"] = sys.argv[2], sys.argv[3]
json.dump(apps, open(p, "w"), indent=2, ensure_ascii=False)
PY
  echo "Kintore is on the hub."
fi

sleep 2
HTTPS_URL=""
if [ -n "$TS_NAME" ] && sudo tailscale serve --bg --https=8445 "http://$TS_IP:$PORT" >/dev/null 2>&1; then HTTPS_URL="https://$TS_NAME:8445"; fi

if systemctl is-active --quiet kintore; then
  echo
  echo "Kintore is running. Open:"
  [ -n "$HTTPS_URL" ] && echo "  $HTTPS_URL   (secure, recommended)"
  echo "  http://$HOST:$PORT"
else
  echo "Kintore didn't start. See why with: sudo journalctl -u kintore -n 50" >&2
  exit 1
fi
