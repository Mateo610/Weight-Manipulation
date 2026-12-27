#!/usr/bin/env bash
# Waits for strong.sh, picks up the newest code, then runs extra.sh. If strong.sh stopped early, it is started again first.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
exec 8> logs/later.lock
flock -n 8 || { echo "later.sh is already waiting"; exit 1; }
exec > >(tee -a logs/later.txt 8>&-) 2>&1
echo "=== waiting since $(date)"
running() { ! flock -n logs/strong.lock true; }
for try in 1 2 3; do
  while running; do sleep 30; done
  grep -q "=== finished" logs/strong.txt 2>/dev/null && break
  echo "strong.sh is not finished, so starting it (try $try)"
  ./runs/strong.sh > /dev/null 2>&1 8>&-
done
for try in $(seq 100); do
  git pull -q --rebase --autostash origin main
  [ -x runs/extra.sh ] && break
  echo "extra.sh is not here yet"; sleep 300
done
[ -x runs/extra.sh ] && ./runs/extra.sh 8>&-
echo "=== done $(date)"
