#!/bin/bash
# Log in to Spotify again for the autopilot daemon, then restart it.
# Use it when /api/autopilot/state shows exit_reason "auth".
#
# The script prints a Spotify URL. Open it in a browser on any computer and
# log in. The browser then goes to a http://127.0.0.1:8888/callback?code=...
# page that does not load. Copy that full URL and paste it at the prompt.
#
# The old token cache moves to ~/.config/musicbox/.spotipy_cache.bak.
#
# Usage: scripts/spotify-reauth.sh    (or: pnpm spotify:reauth)
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo/packages/music-scraper"

cache="$HOME/.config/musicbox/.spotipy_cache"
if [ -f "$cache" ]; then
  mv "$cache" "$cache.bak"
  echo "Moved the old token cache to $cache.bak"
fi

.venv/bin/python -c '
from scraper.config import load_config
from scraper.spotify_api import make_client
me = make_client(load_config(), open_browser=False).current_user()
print("Logged in as", me.get("display_name") or me["id"])
'

echo "Starting the autopilot..."
curl -s -m 10 -X POST localhost:3001/api/autopilot/start \
  -H 'Content-Type: application/json' -d '{}' || {
  echo
  echo "The server did not answer on :3001. Start it with the UI later."
  exit 1
}
echo
