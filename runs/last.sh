#!/usr/bin/env bash
# fix-2 in smaller file sizes, and five random second edits. The rules are in docs/lab-notebook.md.
# Waits until tonight.sh and maze.sh are both done. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 5> logs/last.lock
flock -n 5 || { echo "last.sh is already running. Watch it with: tail -f logs/last.txt"; exit 1; }
exec > >(tee -a logs/last.txt 5>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/fix-2 ]; then echo "repair/fix-2 is missing. Nothing was run. Send this to Claude."; exit 1; fi

for size in q8 q6 q4; do
  echo "=== fix-2 in $size"
  finished fix-2-$size && continue
  if python src/fourbit.py make --of fix-2 --size $size; then bench --only fix-2-$size --tests bfcl; share "Add fix-2 $size results"
  else echo "The $size file could not be made. Send this to Claude. Carrying on."; fi
done
for s in 1 2 3 4 5; do
  echo "=== random second edit $s"
  finished rand2-$s && continue
  python src/second.py random $s && bench --only rand2-$s --tests bfcl
  share "Add random second edit $s"
done
echo "=== summary"
python src/fourbit.py verdict
python src/second.py compare
share "Finish the fix-2 checks"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
