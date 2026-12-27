#!/usr/bin/env bash
# The last tests before a release, on questions nothing here was fitted on.
# The rules are in docs/lab-notebook.md. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 4> logs/fresh.lock
flock -n 4 || { echo "fresh.sh is already running. Watch it with: tail -f logs/fresh.live.log"; exit 1; }
exec > >(tee -a logs/fresh.live.log 4>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze|last|third|fourth|sharp|careful)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
# The live log stays out of git, because an update arriving mid-run would replace the file and cut it off.
share() { cp logs/fresh.live.log logs/fresh.txt; git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/fix-2 ] || [ ! -d repair/careful-aimed ]; then echo "repair/fix-2 or repair/careful-aimed is missing. Nothing was run. Send this to Claude."; exit 1; fi

NEW=careful-aimed
if ! python src/fresh.py check; then echo "The check failed, so nothing was run. Send this to Claude."; exit 1; fi

echo "=== part 1: new questions and new wordings"
python src/fresh.py run --only gemma4-e4b $NEW fix-2
share "Add the fresh tests"
python src/fresh.py run --only gemma4-e4b --think
python src/fresh.py report
share "Add the fresh tests with thinking on"

echo "=== part 2: the usual checks for $NEW"
[ -f "results/benchmarks/rrq__${NEW}__json.json" ] || bench --only $NEW --tests rrq
python src/hunt.py run --only $NEW --modes no_think --tasks hidden_fix hidden_stop hidden_quit hidden_step --n 170 --out results/extra
python src/skills.py run --only $NEW
python src/skills.py run --only $NEW --tests ifeval --samples 5 --temperature 1.0 --out results/skills_more
python src/fresh.py verdict | tee logs/fresh-verdict.txt
share "Add the usual checks and the verdict on $NEW"

if grep -q "^$NEW passes" logs/fresh-verdict.txt; then
  echo "=== part 3: the 6-bit file"
  finished $NEW-q6 || { python src/fourbit.py make --of $NEW --size q6 && bench --only $NEW-q6 --tests bfcl; }
  python src/fourbit.py verdict | grep "^$NEW" | tee -a logs/fresh-verdict.txt
fi
share "Finish the fresh tests"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
