#!/usr/bin/env bash
# Sharpen the first edit, so that it responds after an error and not otherwise.
# The rules are in docs/lab-notebook.md. Waits for the runs before it. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 4> logs/sharp.lock
flock -n 4 || { echo "sharp.sh is already running. Watch it with: tail -f logs/sharp.live.log"; exit 1; }
exec > >(tee -a logs/sharp.live.log 4>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze|last|third|fourth)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
# The live log stays out of git, because an update arriving mid-run would replace the file and cut it off.
share() { cp logs/sharp.live.log logs/sharp.txt; git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/fix-2 ] || [ ! -d repair/fix-d ]; then echo "repair/fix-2 or repair/fix-d is missing. Nothing was run. Send this to Claude."; exit 1; fi

echo "=== part 1: sharpen the first edit"
if [ -e logs/sharp.none ]; then
  echo "already tried, and no setting was good enough"
else
  [ -d repair/fix-4 ] || { python src/sharpen.py states && python src/sharpen.py fit 2>&1 | tee logs/sharp-fit.txt; }
  if [ -d repair/fix-4 ]; then
    bench --only fix-4 --half final --tests bfcl
    python src/sharpen.py verdict | tee logs/sharp-verdict.txt
    share "Add the sharpened first edit"
    if grep -q passes logs/sharp-verdict.txt; then
      echo "=== part 2: the full set of tests for fix-4"
      bench --only fix-4
      python src/hunt.py run --only fix-4 --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra
      python src/skills.py run --only fix-4 --base gemma4-e4b
      share "Add the full tests of fix-4"
      finished fix-4-guard || bench --only fix-4 --guard
      python src/maze.py run --only fix-4 | sed -u '/^TOOLMAZE/,$d'
      finished fix-4-q6 || { python src/fourbit.py make --of fix-4 --size q6 && bench --only fix-4-q6 --tests bfcl; }
    fi
  else
    grep -qs "^No setting removes" logs/sharp-fit.txt && touch logs/sharp.none
  fi
fi
share "Finish the sharpening run"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
