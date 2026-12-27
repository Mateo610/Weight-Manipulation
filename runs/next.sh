#!/usr/bin/env bash
# After the hidden test: did the edit hurt general skills, and which other models have the same bug?
# Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/next.txt) 2>&1
echo "=== started $(date)"
while pgrep -f "bash ./runs/final.sh" > /dev/null; do echo "waiting for final.sh to finish"; sleep 60; done
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }

# Set before running: the edit counts as harmless on a test if the 95% range of the change stays above -3 points.
if python src/skills.py check; then
  python src/skills.py run --only gemma4-e4b fix-d
else
  echo "The scoring check failed, so maths and instruction following were not run. Send this to Claude."
fi
python src/hunt.py run --only gemma4-e4b fix-d --modes no_think --tasks decide arguments batch chain use_result --n 200 --out results/skills_tools
share "Add general skills results"

models=$(python src/scan.py list)
echo "scanning: $models"
python src/hunt.py run --models models-scan.json --only $models --tasks fix_error stop_on_error practice_step --n 90 --out results/scan
python src/scan.py report
share "Add second-model scan"
# The strongest simple alternative on the hidden scenes: thinking on, plus the one-line prompt rule.
python src/bench.py run --only gemma4-e4b --think --rule --tests bfcl
share "Add thinking plus the prompt rule on BFCL"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
