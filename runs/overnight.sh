#!/usr/bin/env bash
# The last checks before publishing: normal settings, the exact files, the example on the model page, and thinking on.
# The rules are in docs/lab-notebook.md. Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 4> logs/overnight.lock
flock -n 4 || { echo "overnight.sh is already running. Watch it with: tail -f logs/overnight.live.log"; exit 1; }
exec > >(tee -a logs/overnight.live.log 4>&-) 2>&1
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
echo "=== waiting for its turn since $(date)"
while pgrep -f '^([^ ]*/)?bash (-c )?\./(runs/)?(tonight|maze|last|third|fourth|sharp|careful|fresh)\.sh' > /dev/null; do sleep 20; done
exec 7> logs/extra.lock
flock 7
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
# The live log stays out of git, because an update arriving mid-run would replace the file and cut it off.
share() { cp logs/overnight.live.log logs/overnight.txt; git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }
if [ ! -d repair/careful-aimed ]; then echo "repair/careful-aimed is missing. Nothing was run. Send this to Claude."; exit 1; fi
NEW=careful-aimed

echo "=== part 1: the exact files, and the example on the model page"
python src/release.py same
python -c "import accelerate" 2> /dev/null || python -m pip install -q accelerate || uv pip install -q accelerate      # the example needs it
python src/release.py example
share "Check the files to publish"

echo "=== part 2: normal settings"
for seed in 1 2; do
  for m in gemma4-e4b $NEW; do
    finished $m-n$seed || bench --only $m --tests bfcl --normal $seed
    share "Add $m with normal settings, run $seed"
  done
done
python src/fresh.py run --only gemma4-e4b $NEW --normal 1
python src/release.py verdict | tee logs/overnight-verdict.txt
share "Add the fresh tests with normal settings, and the verdict"

echo "=== part 3: our version with thinking on"
finished $NEW-think || bench --only $NEW --tests bfcl --think
python src/release.py verdict | tee logs/overnight-verdict.txt
share "Add $NEW with thinking on"

if [ -f 4bit/$NEW-q6.gguf ]; then
  echo "=== part 4: the 8-bit file"
  finished $NEW-q8 || { python src/fourbit.py make --of $NEW --size q8 && bench --only $NEW-q8 --tests bfcl; }
  python src/fourbit.py verdict | grep "^$NEW" | tee -a logs/overnight-verdict.txt
fi
share "Finish the last checks"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
