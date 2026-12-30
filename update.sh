#!/bin/bash
# Get the newest Spin Worlds from GitHub. Your bike settings (config.json) are kept.
main() {
  set -e
  cd "$(dirname "$(readlink -f "$0")")"
  [ -d .git ] || { echo "This copy didn't come from GitHub, so it can't update itself."; exit 1; }
  echo "Checking GitHub..."
  git fetch -q origin || { echo "Couldn't reach GitHub. Check the Wi-Fi and try again."; exit 1; }
  NEW=$(git rev-parse '@{u}')
  if [ "$(git rev-parse HEAD)" = "$NEW" ]; then echo "You already have the newest version."; exit 0; fi
  echo "What's new:"; git log --reverse --format='  - %s' "HEAD..$NEW"
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    git -c user.name=spin -c user.email=spin@localhost stash -q && echo "(Set aside changes made on this Pi. 'git stash pop' brings them back.)"
  fi
  OLD=$(sha256sum requirements.txt)
  git reset -q --hard "$NEW"
  if [ "$OLD" != "$(sha256sum requirements.txt)" ] && [ -x venv/bin/pip ]; then venv/bin/pip install -q -r requirements.txt; fi
  if pkill -f "spin.py( |$)"; then echo "Closed the running ride so the new version can load."; fi
  echo "Updated. Double-click Spin Worlds to ride."
}
main "$@"; exit
