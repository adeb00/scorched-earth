#!/bin/sh
# Install or update the game server on Debian.  Run as root; safe to run again.
#     sh install.sh [branch]
set -eu
branch=${1:-main}
app=/opt/scorched-earth
data=/var/lib/scorched-earth

[ "$(id -u)" = 0 ] || { echo "Run this as root." >&2; exit 1; }
apt-get update -q
apt-get install -qy git python3-venv
id scorched >/dev/null 2>&1 || useradd --system --home-dir "$data" --shell /usr/sbin/nologin scorched

[ -d "$app/.git" ] || git clone -q https://github.com/adeb00/scorched-earth.git "$app"
git -C "$app" fetch -q origin "$branch"
git -C "$app" checkout -q --detach FETCH_HEAD
[ -d "$app/.venv" ] || python3 -m venv "$app/.venv"
"$app/.venv/bin/pip" install -q -r "$app/server/requirements.txt"

systemctl stop scorched-earth 2>/dev/null || true
if [ -f "$data/rooms.sqlite3" ]; then          # so an update can be undone
    rm -rf "$data/before-update"
    mkdir "$data/before-update"
    cp -p "$data"/rooms.sqlite3* "$data/before-update/"
fi
cp "$app/deploy/scorched-earth.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q scorched-earth
systemctl start scorched-earth
sleep 3
systemctl is-active -q scorched-earth || { journalctl -u scorched-earth -n 20 --no-pager; exit 1; }
echo "The game server is running on http://127.0.0.1:8080"
