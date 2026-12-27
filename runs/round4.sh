#!/usr/bin/env bash
# Controls for the public benchmarks: a prompt rule and three random edits. Safe to stop and start again.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/round4.txt) 2>&1
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
python src/bench.py run --only gemma4-e4b --tests bfcl --rule
share "Add BFCL prompt-rule control"
python src/bench.py run --only rand-1 rand-2 rand-3
share "Add random-edit controls on both benchmarks"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
