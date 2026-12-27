#!/usr/bin/env bash
# Build versions that know when to quit, test them, then run the original with thinking on.
#
# Decided before running: between fix-f and fix-g, the one that solves more of BFCL's even-numbered tasks wins,
# as long as no more than 5% of those tasks hit the step limit (original 1%, fix-d 20%). BFCL's odd-numbered tasks,
# Retry, Repeat or Quit and the hidden scenes are run on the winner only.
# Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/round5.txt) 2>&1
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
if python src/repair.py search --round 5; then
  share "Fit versions that know when to quit"
  python src/hunt.py run --only gemma4-e4b fix-d fix-f fix-g --modes no_think --tasks practice_fix practice_stop practice_quit --n 170 --out results/round5
  python src/hunt.py detail --out results/round5
  share "Add round 5 practice results"
  python src/bench.py run --only fix-f fix-g --tests bfcl --half choose
  share "Add BFCL results on the choosing half"
else
  echo "The search stopped early; send this to Claude. Carrying on with the thinking run."
  share "Record a stopped search"
fi
python src/bench.py run --only gemma4-e4b --think
share "Add the original with thinking on"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
