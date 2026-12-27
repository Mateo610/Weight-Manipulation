#!/usr/bin/env python3
"""The last checks on the exact files that will be published.

  python src/release.py same       is every weight except the two edited matrices identical to Google's?
  python src/release.py example    run the code from release/model-card.md, as printed, on the original and on ours
  python src/release.py verdict    the rules in docs/lab-notebook.md
"""
import json, random, re, subprocess, sys
from pathlib import Path

import bench, fresh

OURS, BASE, NEW, OLD = Path("repair/careful-aimed"), "google/gemma-4-E4B-it", "careful-aimed", "gemma4-e4b"
CARD, NOTES = Path("release/model-card.md"), Path("results/release")
EDITED = {"layers.23.mlp.down_proj.weight", "layers.29.mlp.down_proj.weight"}
SEEDS = (1, 2)


def original():
    from huggingface_hub import snapshot_download
    return Path(snapshot_download(BASE, local_files_only=True))


def tensors(folder):
    from safetensors import safe_open
    for f in sorted(folder.glob("*.safetensors")):
        with safe_open(f, "pt") as s:
            for k in s.keys():
                yield k, f


def same(ours=OURS, base=None):
    import torch
    from safetensors import safe_open
    base = base or original()
    a, b = dict(tensors(base)), dict(tensors(ours))
    changed, numbers, total = [], 0, 0
    for k in sorted(a.keys() & b.keys()):
        with safe_open(a[k], "pt") as x, safe_open(b[k], "pt") as y:
            u, v = x.get_tensor(k), y.get_tensor(k)
        total += u.numel()
        if u.shape != v.shape or u.dtype != v.dtype or not torch.equal(u, v):
            changed.append(k)
            numbers += u.numel()
    files = [f.name for f in sorted(base.iterdir()) if f.is_file() and f.suffix in (".json", ".jinja", ".model")
             and not f.name.endswith(".index.json") and (not (ours / f.name).exists() or (ours / f.name).read_bytes() != f.read_bytes())]
    ok = a.keys() == b.keys() and not files and len(changed) == 2 and all(any(k.endswith(e) for e in EDITED) for k in changed)
    print(f"{len(a)} matrices in the original, {len(b)} in ours. Changed: {changed} ({100 * numbers / max(1, total):.2f}% of all numbers)")
    print("other files that differ:", files or "none")
    note("same", {"ok": ok, "changed": changed, "share": numbers / max(1, total), "files": files})


def example():
    """Each run gets its own process, so it starts from nothing, like a reader's would."""
    code = re.search(r"```python\n(.*?)```", CARD.read_text(), re.S)[1]
    name = re.search(r'name = "([^"]+)"', code)[1]
    said = {}
    for who, folder in (("original", original()), ("ours", OURS.resolve())):
        run = subprocess.run([sys.executable, "-c", code.replace(name, str(folder))], capture_output=True, text=True)
        said[who] = run.stdout.strip() if not run.returncode else "CRASHED: " + run.stderr.strip()[-1500:]
        print(f"--- {who}\n{said[who]}", flush=True)
    note("example", {"ok": "06.10.2027" in said["ours"] and "call:" in said["ours"], **said})


def note(name, what):
    NOTES.mkdir(parents=True, exist_ok=True)
    (NOTES / f"{name}.json").write_text(json.dumps(what, indent=1) + "\n")
    print(f"{name}: {'fine' if what['ok'] else 'NOT FINE'}", flush=True)


def tasks(name):
    path = Path(f"results/benchmarks/bfcl__{name}.jsonl")
    return {r["id"]: r for r in bench.lines(path)} if path.exists() else {}


def spread(gaps):
    """gaps: {task number: [differences]}. The 95% range in points, keeping a task's versions and repeats together."""
    groups, rng, seen = list(gaps.values()), random.Random(0), []
    for _ in range(4000):
        pick = [d for g in rng.choices(groups, k=len(groups)) for d in g]
        seen.append(100 * sum(pick) / len(pick))
    seen.sort()
    return f"95% range {seen[100]:+.1f} to {seen[3899]:+.1f}"


def compare(pairs):
    gaps = {}
    for a, b in pairs:
        for i in a:
            gaps.setdefault(i.rsplit("_", 1)[1], []).append(b[i]["ok"] - a[i]["ok"])
    every = [d for g in gaps.values() for d in g]
    return f"{100 * sum(every) / len(every):+.1f} points ({spread(gaps)})"


def verdict():
    good = []

    def rule(name, ok, seen):
        good.append(ok)
        print(f"{'not finished' if ok is None else 'passes' if ok else 'FAILS':14}{name}: {seen}")

    full = sum(r["ok"] for r in tasks(NEW).values()) - sum(r["ok"] for r in tasks(OLD).values())
    runs = [(tasks(f"{OLD}-n{s}"), tasks(f"{NEW}-n{s}")) for s in SEEDS]
    if all(len(x) == 800 for r in runs for x in r):
        old, new = ([sum(x["ok"] for x in r[k].values()) for r in runs] for k in (0, 1))
        gain = (sum(new) - sum(old)) / len(SEEDS)
        rule("1. normal settings, at least 75% of the gain", gain >= .75 * full,
             f"{old} -> {new} of 800, gain {gain:.0f} (needs {.75 * full:.0f}). {compare(runs)}")
        stuck = [100 * sum(any(len(t) > bench.MAX_STEPS for t in x["turns"]) for x in r[1].values()) / 800 for r in runs]
        rule("2. normal settings, at most 5% at the step limit", max(stuck) <= 5, ", ".join(f"{x:.1f}%" for x in stuck))
    else:
        rule("1 and 2. normal settings", None, "")
    single, words = fresh.load(Path("results/fresh"))
    if f"{NEW}-n1" in single and f"{OLD}-n1" in single:
        a, b = (list(fresh.guesses(single[f"{n}-n1"]).values()) for n in (OLD, NEW))
        rule("3. normal settings, guessing on When2Call, at most 5 points more", 100 * (sum(b) / len(b) - sum(a) / len(a)) <= 5,
             f"{bench.pct(a)} -> {bench.pct(b)}")
    else:
        rule("3. guessing", None, "")
    for name, text in (("same", "4. only the two edited matrices differ from Google's files"), ("example", "5. the code on the model page works and shows the fix")):
        f = NOTES / f"{name}.json"
        rule(text, json.loads(f.read_text())["ok"] if f.exists() else None, "")
    print("\n" + ("not finished" if None in good else "all pass: publish it" if all(good) else "something failed: do not publish yet"))
    a, b = tasks(f"{OLD}-think"), tasks(f"{NEW}-think")
    if len(a) == len(b) == 800:
        print(f"\nno rule: with thinking on, {sum(r['ok'] for r in a.values())} -> {sum(r['ok'] for r in b.values())} of 800. {compare([(a, b)])}")


if __name__ == "__main__":
    jobs = {"same": same, "example": example, "verdict": verdict}
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        sys.exit(__doc__)
    jobs[sys.argv[1]]()
