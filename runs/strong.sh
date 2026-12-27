#!/usr/bin/env bash
# Two last checks on fix-d: does it survive 4-bit, and does it beat twenty random edits? The rules are in docs/lab-notebook.md.
# Safe to stop and start again: finished parts are skipped.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 9> logs/strong.lock
flock -n 9 || { echo "strong.sh is already running. Watch it with: tail -f logs/strong.txt"; exit 1; }
exec > >(tee -a logs/strong.txt 9>&-) 2>&1
echo "=== started $(date)"
# The right Python, whichever terminal this was started from.
[ -f "$HOME/venv/bin/activate" ] && . "$HOME/venv/bin/activate"
if ! command -v vllm > /dev/null || ! python -c "from transformers import Gemma4ForConditionalGeneration" 2> /dev/null; then
  echo "This Python has no vLLM or cannot open Gemma 4: $(command -v python). Nothing was run. Send this to Claude."
  exit 1
fi
while pgrep -f "bash ./(next|more|qwen).sh" > /dev/null; do echo "waiting for the run before this one to finish"; sleep 60; done
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
share() { git add -A && git commit -qm "$1"; git pull -q --rebase origin main && git push -q && echo "pushed: $1"; }
bench() { python src/bench.py run "$@" | sed -u '/^RETRY, REPEAT OR QUIT/,$d'; }   # the tables are in results/benchmarks/report.txt
finished() { [ "$(cat "results/benchmarks/bfcl__$1.jsonl" 2>/dev/null | wc -l)" -ge 800 ]; }
own() { python src/hunt.py run --only "$@" --modes no_think --tasks fix_error stop_on_error practice_fix practice_stop --n 170 --out results/fourbit; }

echo "=== part 1: 4-bit"
FOUR=""
if python src/fourbit.py make; then
  bench --only original-q4 fix-d-q4
  own original-q4 fix-d-q4
  python src/fourbit.py verdict | tee logs/fourbit-verdict.txt
  FOUR=$(tail -1 logs/fourbit-verdict.txt)
  share "Add 4-bit results"
  if [ "$FOUR" = none ] && finished original-q4 && finished fix-d-q4; then
    echo "4-bit loses too much of the gain, so trying again with the edited matrix left at 16 bits"
    if python src/fourbit.py make --whole; then
      bench --only fix-d-q4w
      own fix-d-q4w
      python src/fourbit.py verdict | tee logs/fourbit-verdict.txt
      FOUR=$(tail -1 logs/fourbit-verdict.txt)
      share "Add 4-bit results with the edited matrix left at 16 bits"
    fi
  fi
else
  echo "The 4-bit files could not be made. Send this to Claude. Carrying on with the random edits."
fi

echo "=== part 2: random edits 4 to 20"
if python src/randoms.py make; then
  for s in $(seq 4 20); do
    finished "rand-$s" && continue
    python src/randoms.py use "$s" && bench --only "rand-$s" --tests bfcl
    share "Add random edit $s"
  done
  python src/randoms.py report
else
  echo "The random edits were not made. Send this to Claude."
fi

echo "=== part 3: general skills in 4-bit"
if [ -n "$FOUR" ] && [ "$FOUR" != none ] && [ "$FOUR" != suspect ]; then
  python src/skills.py run --only original-q4 "$FOUR" --base original-q4 --out results/skills_4bit
  share "Add 4-bit general skills"
fi
echo "=== summary"
python src/fourbit.py verdict
python src/randoms.py report
share "Finish the 4-bit and random-edit run"
echo "=== finished $(date)"
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
