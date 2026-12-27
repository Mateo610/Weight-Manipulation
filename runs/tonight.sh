#!/usr/bin/env bash
# A gentler second edit, and file sizes between 4 and 8 bits. The rules are in docs/lab-notebook.md.
# Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 7> logs/extra.lock
flock -n 7 || { echo "Another run is still going. Watch it with: tail -f logs/extra.txt logs/tonight.txt"; exit 1; }
exec > >(tee -a logs/tonight.txt 7>&-) 2>&1
echo "=== started $(date)"
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }

echo "=== part 1: a gentler second edit"
[ -f repair/second-states.json ] || python src/second.py states
if [ -e logs/gentler.none ]; then
  echo "already tried, and no setting was good enough"
elif python src/second.py gentler 2>&1 | tee logs/gentler.txt; [ -d repair/fix-2 ]; then
  bench --only fix-2 --half final --tests bfcl
  python src/second.py verdict | tee logs/second-verdict.txt
  if grep -q passes logs/second-verdict.txt; then
    bench --only fix-2
    python src/hunt.py run --only fix-2 --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra
    python src/skills.py run --only fix-2 --base gemma4-e4b
    [ "$(wc -l < results/benchmarks/bfcl__fix-2-guard.jsonl 2>/dev/null || echo 0)" -ge 800 ] || bench --only fix-2 --guard
  fi
else
  grep -q "^No setting stops" logs/gentler.txt && touch logs/gentler.none
fi
share "Add the gentler second edit"

for size in q6 q5; do
  echo "=== part 2: $size files"
  if python src/fourbit.py make --size $size; then
    for m in original-$size fix-d-$size; do finished $m || bench --only $m --tests bfcl; done
    share "Add $size results"
  else
    echo "The $size files could not be made. Send this to Claude. Carrying on."
  fi
done
echo "=== summary"
[ -f results/benchmarks/bfcl__fix-2.jsonl ] && python src/second.py verdict
python src/fourbit.py verdict
share "Finish the second-edit and file-size run"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
