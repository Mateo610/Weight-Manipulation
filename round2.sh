#!/usr/bin/env bash
# Second version of the edit: it has now been shown what "already fixed" looks like.
# Uses no hidden scenarios. Safe to stop and start again.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
exec > >(tee -a logs/round2.txt) 2>&1
echo "=== started $(date)"
[ -f overnight.log ] && grep -v '^|' overnight.log > logs/overnight-1.txt
for f in edited/fix-c.vllm.log edited/random-*.vllm.log; do [ -f "$f" ] && { echo "== $f"; tail -n 60 "$f"; }; done > logs/overnight-1-servers.txt
systemctl --user stop pablo-swap pablo-tts 2>/dev/null

if [ ! -f repair/grid2.done ]; then
  python repair.py try --layers 25 --gain 1.5 2 3 --write rule &&
  python repair.py try --layers 29 --gain 1.5 2 3 --write rule &&
  python repair.py try --layers 34 --gain 1.5 2 3 --write rule && touch repair/grid2.done
fi
make() { [ -d "repair/$1" ] || python repair.py save "$@" || echo "*** could not save $1"; }
make fix-d --layers 29 --gain 2 --write rule
make fix-e --layers 29 --gain 1.5 --write rule
for s in 1 2 3; do make "rand-$s" --layers 29 --gain 2 --write random --seed "$s"; done

E="python hunt.py run --models models-edited.json"
P="--tasks practice_fix practice_stop --n 170 --out round2_practice"
F="--tasks fix_error stop_on_error --n 180 --out round2"
$E --only fix-d fix-e $P
$E --only fix-d fix-e $F
python hunt.py run --only gemma4-e4b $P
$E --only rand-1 rand-2 rand-3 $F

git add -A && git commit -qm "Add round 2 results" && git pull -q --rebase origin main && git push
echo "=== finished $(date)"
for d in round2_practice round2; do echo "-- $d, thinking off"; python hunt.py detail --out $d | grep no_think | grep "normal:"; done
echo "To bring Pablo back: systemctl --user start pablo-swap pablo-tts"
