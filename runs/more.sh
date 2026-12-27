#!/usr/bin/env bash
# Did the edit really hurt instruction following, or is it noise? The rules are in docs/lab-notebook.md. Safe to stop and restart.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/more.txt) 2>&1
echo "=== started $(date)"
while pgrep -f "bash ./(next|qwen).sh" > /dev/null; do echo "waiting for the run before this one to finish"; sleep 60; done
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
python src/skills.py check || { echo "The check failed, so nothing was run. Send this to Claude."; exit 1; }
python src/skills.py run --only gemma4-e4b --again
python src/skills.py run --only rand-1 rand-2 rand-3 --tests ifeval
python src/skills.py run --only gemma4-e4b fix-d --tests ifeval --samples 5 --temperature 1.0 --out results/skills_more
git add -A && git commit -qm "Add noise check and more instruction-following data"; git pull -q --rebase origin main && git push -q && echo "pushed"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
