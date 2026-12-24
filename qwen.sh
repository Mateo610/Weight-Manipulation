#!/usr/bin/env bash
# The same method on a second model, Qwen3.5-2B. The pass and fail rules are in README.md.
# Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
exec > >(tee -a logs/qwen.txt) 2>&1
echo "=== started $(date)"
while pgrep -f "bash ./next.sh" > /dev/null; do echo "waiting for the run before this one to finish"; sleep 60; done
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
ALL="qwen3.5-2b qwen-fix qwen-rand-1 qwen-rand-2 qwen-rand-3"
B="--base qwen3.5-2b --out benchmarks_qwen"

python bench.py check --only qwen3.5-2b || { echo "The check failed, so nothing was run. Send this to Claude."; exit 1; }
if ! python repair.py search --round 7 --model Qwen/Qwen3.5-2B --out repair-qwen --download; then
  echo "The search stopped early. Send this to Claude."
  share "Record a stopped Qwen search"
  exit 1
fi
share "Fit the edit on Qwen3.5-2B"
python hunt.py run --only $ALL --modes no_think --tasks fix_error stop_on_error practice_fix practice_stop practice_quit practice_step --n 170 --out qwen
python hunt.py detail --out qwen
share "Add Qwen practice results"
python bench.py run --only qwen3.5-2b qwen-fix $B
share "Add Qwen benchmark results"
python bench.py run --only qwen-rand-1 qwen-rand-2 qwen-rand-3 $B
python bench.py run --only qwen3.5-2b --tests bfcl --rule $B
share "Add Qwen controls"
python skills.py run --only qwen3.5-2b qwen-fix --base qwen3.5-2b --out skills_qwen
share "Add Qwen general skills"
python bench.py run --only qwen3.5-2b --think $B
share "Add Qwen with thinking on"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
