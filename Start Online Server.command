#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cf="${CLOUDFLARED:-$PWD/.deps/cloudflared}"
if [[ ! -x "$cf" ]]; then
    cf=$(command -v cloudflared) || {
        print -u2 'Install cloudflared or set CLOUDFLARED to its executable path.'
        exit 1
    }
fi
echo 'Sonic Shuffle • Temporary online server'
echo 'Keep this window open. Press Control-C to stop the server.'
exec python3 -B launcher/temporary_server.py "$cf"
