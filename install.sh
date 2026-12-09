#!/usr/bin/env bash
# Install or update the Night City Neon addons (wallpaper aura + bar spectrum)
# after `omarchy theme install`.
set -euo pipefail

id="alexey.night-city-neon"
url="https://github.com/A1z3n/omarchy-night-city-neon-addons"

command -v omarchy >/dev/null || {
  echo "install.sh: omarchy is not installed" >&2
  exit 1
}

if omarchy plugin list --json 2>/dev/null | jq -e --arg id "$id" 'any(.[]; .id == $id)' >/dev/null; then
  echo "Updating $id"
  omarchy plugin update "$id" --yes 2>/dev/null || omarchy plugin update "$id" 2>/dev/null || true
  omarchy plugin enable "$id" 2>/dev/null || true
else
  echo "Installing $id"
  omarchy plugin add "$url" --enable --yes
fi

# Put the spectrum straight after the playing track, not at the end of the
# section. Whichever of the two commands fits the current bar will land it.
omarchy bar move "$id" --after omarchy.media 2>/dev/null ||
  omarchy bar put "$id" --after omarchy.media 2>/dev/null || true

omarchy restart shell 2>/dev/null || true

echo "Night City Neon addons installed."
