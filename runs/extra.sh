#!/usr/bin/env bash
# Follow-ups to strong.sh: a loop guard, 8-bit files, ordinary fine-tuning for comparison, and a second edit.
# The rules are in docs/lab-notebook.md. Safe to stop and start again: finished parts are skipped. later.sh starts this by itself.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 7> logs/extra.lock
flock -n 7 || { echo "extra.sh is already running. Watch it with: tail -f logs/extra.txt"; exit 1; }
exec > >(tee -a logs/extra.txt 7>&-) 2>&1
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
own() { python src/hunt.py run --only "$1" --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra; }

echo "=== part 1: loop guard"
finished fix-d-guard || bench --only fix-d --guard
finished gemma4-e4b-guard || bench --only gemma4-e4b --guard --tests bfcl
share "Add loop guard results"

echo "=== part 1b: 8-bit files"
if python src/fourbit.py make --eight; then
  for m in original-q8 fix-d-q8; do finished $m || bench --only $m --tests bfcl; done
  python src/fourbit.py verdict
  share "Add 8-bit results"
else
  echo "The 8-bit files could not be made. Send this to Claude. Carrying on."
fi

tuned() {
  if PYTORCH_ALLOC_CONF=expandable_segments:True python src/tune.py "$1"; then
    finished "$1" || bench --only "$1"
    own "$1"
    share "Add fine-tuning comparison $1"
  else
    echo "$1 was not trained. Send this to Claude. Carrying on."
  fi
}
echo "=== part 2: ordinary fine-tuning on the same scenes"
tuned tune-1

echo "=== part 3: a second edit"
if [ -e logs/second.none ]; then
  echo "already tried, and no setting was good enough"
elif python src/second.py states && python src/second.py fit; then
  bench --only fix-2 --half final --tests bfcl
  python src/second.py verdict | tee logs/second-verdict.txt
  if grep -q passes logs/second-verdict.txt; then
    bench --only fix-2
    own fix-2
  fi
else
  grep -q "^No setting stops" logs/extra.txt && touch logs/second.none
fi
share "Add second edit results"

echo "=== part 4: fine-tuning with quitting scenes added"
tuned tune-2

echo "=== part 5: general skills after fine-tuning"
for m in tune-1 tune-2; do [ -d "repair/$m" ] && python src/skills.py run --only $m --base gemma4-e4b; done
share "Add general skills after fine-tuning"
echo "=== summary"
python src/bench.py report | grep -E "^BERKELEY|^ +all|^Side|calls per task|^(gemma4-e4b|fix-d|fix-2|tune-1|tune-2|fix-d-guard|gemma4-e4b-guard) "
[ -d repair/fix-2 ] && python src/second.py verdict
python src/fourbit.py verdict
share "Finish the extra tests"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
