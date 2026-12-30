#!/bin/bash
# ./start.sh          full-screen ride
# ./start.sh setup    sensor check page in a normal window
cd "$(dirname "$(readlink -f "$0")")"
PY=venv/bin/python; [ -x "$PY" ] || PY=python3
if ! curl -s -o /dev/null http://localhost:8080/setup; then
  "$PY" spin.py > spin.log 2>&1 &
  SERVER=$!
  for i in $(seq 40); do curl -s -o /dev/null http://localhost:8080/setup && break; sleep .25; done
fi
trap 'kill $SERVER 2>/dev/null' EXIT
BROWSER=$(command -v chromium || command -v chromium-browser) || { echo "Chromium is not installed"; exit 1; }
if [ "$1" = setup ]; then "$BROWSER" --user-data-dir="$HOME/.spin-worlds" --app=http://localhost:8080/setup
else "$BROWSER" --user-data-dir="$HOME/.spin-worlds" --kiosk --autoplay-policy=no-user-gesture-required --noerrdialogs --disable-session-crashed-bubble http://localhost:8080; fi
