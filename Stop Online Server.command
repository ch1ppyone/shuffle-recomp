#!/bin/zsh
set -eu
cd "${0:A:h}"
pidfile="launcher/assets/temporary-server.pid"
if [[ ! -f "$pidfile" ]]; then echo "No temporary server is running."; exit 0; fi
pid="$(cat "$pidfile")"
if [[ "$pid" == <-> && "$(ps -p "$pid" -o command=)" == *" -B launcher/temporary_server.py "* ]]; then
    kill -TERM "$pid"
    echo "Stopping the temporary server."
else
    echo "The temporary server is no longer running."
fi
