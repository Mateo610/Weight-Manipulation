#!/usr/bin/env bash
# The hidden scenes, once. The scores and expectations were written in docs/lab-notebook.md before running.
# Safe to stop and start again: finished parts are kept, never re-run.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/final.txt) 2>&1
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
T="--tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/final"
python src/hunt.py run --only gemma4-e4b fix-d rand-1 --modes no_think $T
python src/hunt.py run --only gemma4-e4b --modes think $T
python src/hunt.py detail --out results/final
git add -A && git commit -qm "Run the hidden scenes once"; git pull -q --rebase origin main && git push -q && echo "pushed"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
