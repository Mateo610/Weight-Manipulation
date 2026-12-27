#!/usr/bin/env bash
# A third edit, for guessing when something is missing, and a measurement of why the edits do not fire on ToolMaze.
# The rules are in docs/lab-notebook.md. Waits for the runs before it. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 4> logs/third.lock
flock -n 4 || { echo "third.sh is already running. Watch it with: tail -f logs/third.txt"; exit 1; }
exec > >(tee -a logs/third.txt 4>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze|last)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/fix-2 ] || [ ! -d repair/fix-d ]; then echo "repair/fix-2 or repair/fix-d is missing. Nothing was run. Send this to Claude."; exit 1; fi

echo "=== part 1: why the edits do not fire on ToolMaze"
if [ ! -s logs/probe.txt ]; then
  [ -s maze_probe/maze__gemma4-e4b.jsonl ] || python src/maze.py run --only gemma4-e4b --keep --versions P1 P2 --limit 200 --out maze_probe | sed -u '/^TOOLMAZE/,$d'
  python src/third.py probe > logs/probe.partial.log && mv logs/probe.partial.log logs/probe.txt
fi
cat logs/probe.txt
share "Measure the edits on ToolMaze moments"

echo "=== part 2: a third edit"
if [ -e logs/third.none ]; then
  echo "already tried, and no setting was good enough"
else
  [ -d repair/fix-3 ] || { python src/third.py states && python src/third.py fit 2>&1 | tee logs/third-fit.txt; }
  if [ -d repair/fix-3 ]; then
    bench --only fix-3 --half final --tests bfcl
    python src/third.py verdict | tee logs/third-verdict.txt
    share "Add the third edit"
    if grep -q passes logs/third-verdict.txt; then
      echo "=== part 3: the full set of tests for fix-3"
      bench --only fix-3
      python src/hunt.py run --only fix-3 --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra
      python src/skills.py run --only fix-3 --base gemma4-e4b
      share "Add the full tests of the third edit"
      finished fix-3-guard || bench --only fix-3 --guard
      python src/maze.py run --only fix-3 | sed -u '/^TOOLMAZE/,$d'
      finished fix-3-q6 || { python src/fourbit.py make --of fix-3 --size q6 && bench --only fix-3-q6 --tests bfcl; }
    fi
  else
    grep -qs "^No setting stops" logs/third-fit.txt && touch logs/third.none
  fi
fi
share "Finish the third-edit run"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
