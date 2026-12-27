#!/usr/bin/env bash
# Three sharpened versions of the first edit, scored on BFCL itself.
# The rules are in docs/lab-notebook.md. Waits for the runs before it. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 4> logs/careful.lock
flock -n 4 || { echo "careful.sh is already running. Watch it with: tail -f logs/careful.live.log"; exit 1; }
exec > >(tee -a logs/careful.live.log 4>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze|last|third|fourth|sharp)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
# The live log stays out of git, because an update arriving mid-run would replace the file and cut it off.
share() { cp logs/careful.live.log logs/careful.txt; git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/fix-2 ] || [ ! -d repair/fix-d ]; then echo "repair/fix-2 or repair/fix-d is missing. Nothing was run. Send this to Claude."; exit 1; fi

echo "=== part 1: three careful versions"
[ -f repair/sharpen-states.json ] || python src/sharpen.py states
if ! python src/sharpen.py build; then echo "They could not be made. Send this to Claude."; share "The careful versions could not be made"; exit 1; fi
for m in careful-full careful-half careful-aimed; do
  finished $m || bench --only $m --tests bfcl
  share "Add $m"
done
python src/sharpen.py choose | tee logs/careful-verdict.txt
share "Choose a careful version"
BEST=$(grep "passes$" logs/careful-verdict.txt | sed -n 's/^chosen on even-numbered tasks: \(careful-[a-z]*\)\..*/\1/p')
if [ -n "$BEST" ]; then
  echo "=== part 2: the full set of tests for $BEST"
  bench --only $BEST
  python src/hunt.py run --only $BEST --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra
  python src/skills.py run --only $BEST --base gemma4-e4b
  share "Add the full tests of $BEST"
  finished $BEST-guard || bench --only $BEST --guard
  finished $BEST-q6 || { python src/fourbit.py make --of $BEST --size q6 && bench --only $BEST-q6 --tests bfcl; }
fi
share "Finish the careful versions"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
