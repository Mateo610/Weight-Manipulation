#!/usr/bin/env bash
# The last round of edits. Safe to stop and start again: finished parts are skipped.
#
# Decided before running:
#   fix-h is fix-d with a brake that fires only on true loops. fix-i is a fresh fit with the new practice scenes.
#   One of them replaces fix-d only if, on BFCL's even-numbered tasks, it solves at least 106 of 400 (that keeps three
#   quarters of fix-d's gain: 65 -> 120) with at most 10% of tasks at the step limit (fix-d: 20%). If both qualify, the
#   one that solves more wins. If neither does, fix-d is final. The 10% is looser than round 5's 5%.
#   Only the winner is then run on BFCL's odd-numbered tasks and on Retry, Repeat or Quit.
#   The hidden scenes are not touched here. No more versions after this.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/round6.txt) 2>&1
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
if python src/repair.py search --round 6; then
  share "Fit the last two versions"
  python src/hunt.py run --only gemma4-e4b fix-d fix-h fix-i --modes no_think --tasks practice_fix practice_stop practice_quit practice_step --n 170 --out results/round6
  python src/hunt.py detail --out results/round6
  share "Add round 6 practice results"
  python src/bench.py run --only fix-h fix-i --tests bfcl --half choose
  share "Add round 6 BFCL results on the choosing half"
  python src/bench.py pick --only fix-h fix-i | tee logs/pick.txt
  winner=$(tail -1 logs/pick.txt)
  echo "winner: $winner"
  if [ "$winner" != "fix-d" ]; then
    python src/bench.py run --only "$winner" --half final
    share "Add $winner on the final half and on Retry, Repeat or Quit"
  fi
else
  echo "The search stopped early; send this to Claude. Carrying on with the rest."
  share "Record a stopped search"
fi
python src/bench.py run --only fix-d --think
share "Add fix-d with thinking on"
# Cost: the same 40 tasks, one at a time, so the seconds are what one user would wait.
python src/bench.py run --only gemma4-e4b fix-d --tests bfcl --limit 10 --workers 1 --out results/benchmarks_cost
python src/bench.py run --only gemma4-e4b --think --tests bfcl --limit 10 --workers 1 --out results/benchmarks_cost
if [ -n "$winner" ] && [ "$winner" != "fix-d" ]; then
  python src/bench.py run --only "$winner" --tests bfcl --limit 10 --workers 1 --out results/benchmarks_cost
fi
share "Add cost per task"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
