#!/usr/bin/env bash
# Finishes what round 2 could not start. Uses no hidden scenarios. Safe to stop and start again.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec > >(tee -a logs/round3.txt) 2>&1
echo "=== started $(date)"
systemctl --user stop pablo-swap pablo-tts 2>/dev/null
E="python src/hunt.py run --models models-edited.json"
P="--tasks practice_fix practice_stop --n 170 --out results/round3_practice"
F="--tasks fix_error stop_on_error --n 180"
$E --only fix-d $P
python src/hunt.py run --only gemma4-e4b --modes no_think $P
$E --only fix-d --modes no_think $F --temperature 1.0 --out results/round3_t1
$E --only rand-1 rand-2 rand-3 --modes no_think $F --out results/round2
git add -A && git commit -qm "Add round 3 results" && git pull -q --rebase origin main && git push
echo "=== finished $(date)"
for d in round3_practice round3_t1 round2; do echo "-- $d, thinking off"; python src/hunt.py detail --out $d | grep no_think | grep "normal:"; done
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
