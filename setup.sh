#!/bin/bash
# Run once on the Raspberry Pi:  bash setup.sh
set -e
cd "$(dirname "$(readlink -f "$0")")"
echo "Installing the pieces Spin Worlds needs..."
sudo apt-get update
sudo apt-get install -y python3-venv python3-gpiozero python3-lgpio curl git chromium
python3 -m venv --system-site-packages venv
venv/bin/pip install -r requirements.txt
chmod +x start.sh update.sh
# keep the settings from an earlier copy
if [ ! -f config.json ]; then
  for old in "$HOME/spin-worlds/spin-worlds" "$HOME/spin-worlds"; do
    if [ -f "$old/config.json" ]; then cp "$old/config.json" . && echo "Kept your settings from $old"; break; fi
  done
fi
sudo ln -sf "$PWD/update.sh" /usr/local/bin/spin-update
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$DESK"
cat > "$DESK/spin-worlds.desktop" <<D
[Desktop Entry]
Type=Application
Name=Spin Worlds
Exec="$PWD/start.sh"
Icon=applications-games
Terminal=false
D
chmod +x "$DESK/spin-worlds.desktop"
echo "Done. Double-click Spin Worlds to ride. Type spin-update any time to get the newest version."
