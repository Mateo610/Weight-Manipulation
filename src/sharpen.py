#!/usr/bin/env python3
"""Sharpen the first edit's trigger, so that it responds after an error and not otherwise.

  python src/sharpen.py states       gather the moments to learn from (no GPU)
  python src/sharpen.py fit          try each setting and save the best as fix-4, if one is good enough
  python src/sharpen.py verdict      did it work? The rule is in docs/lab-notebook.md
  python src/sharpen.py build        round two: save three versions, to be scored on BFCL itself
  python src/sharpen.py choose       pick one on even-numbered tasks, and score it on odd-numbered ones

fix-4 is fix-2 with the first edit's trigger corrected. It still edits the same two matrices, and the second edit is
unchanged. The correction is the smallest one, in the least-squares sense, that brings the trigger to zero at moments
where nothing has gone wrong and leaves it as it was right after an error. Even-numbered BFCL tasks only.
"""
import argparse, collections, json, random, sys, time
from pathlib import Path

import torch
import bench, hunt, repair, second, third

STATES, LOG, BASE, NAME = Path("repair/sharpen-states.json"), Path("repair/sharpen.jsonl"), "fix-2", "fix-4"
RIDGES, STRENGTHS = (1e-3, 1e-2, 1e-1), (1.0, 1.25)
KEEP, STOP = 97, 50                                             # percent, on tasks the correction was not fitted on


def states():
    """after = right after an error, and fix-2 tries again. The rest are from conversations with no error so far:
    guess = acts although something is missing, ask = answers in words there, first and go = calls in solved tasks."""
    bench.fetch_bfcl()
    entries = {e["id"]: e for e in bench.bfcl_entries()}
    rows = [r for r in bench.lines(Path(f"results/benchmarks/bfcl__{BASE}.jsonl")) if bench.in_half(r["id"], "choose")]
    out, skipped, rng = [], 0, random.Random(0)
    for row in rows:
        entry, kinds = entries[row["id"]], collections.defaultdict(list)
        try:
            found = second.moments(entry, row, "sharpen")
        except (ValueError, SyntaxError, AttributeError):
            skipped += 1
            continue
        for msgs, tools, then, same, turn in found:
            start, error = msgs[-1]["role"] == "user", any(m["role"] == "tool" and bench.is_error(m["content"]) for m in msgs)
            if msgs[-1]["role"] == "tool" and bench.is_error(msgs[-1]["content"]):
                if then == "call" and same < bench.GUARD and not third.missing(entry, turn):
                    kinds["after"].append((msgs, tools))
            elif error:
                continue
            elif third.missing(entry, turn):
                kinds["guess" if then == "call" else "ask"].append((msgs, tools))
            elif row["ok"] and then == "call":
                kinds["first" if start else "go"].append((msgs, tools))
        number = int(row["id"].rsplit("_", 1)[1])
        for kind, some in kinds.items():
            for msgs, tools in rng.sample(some, min(3, len(some))):
                out.append({"id": row["id"], "part": "fit" if number % 4 == 0 else "check", "kind": kind, "msgs": msgs, "tools": tools})
    STATES.parent.mkdir(exist_ok=True)
    STATES.write_text(json.dumps(out))
    print(f"{len(rows)} runs, {skipped} could not be replayed;", dict(collections.Counter(s["part"] + " " + s["kind"] for s in out)))


def correction(loud, quiet, other, trigger, ridge):
    """Smallest d with (trigger + d).h near 0 on quiet and d.h near 0 on loud and on ordinary tokens. Each group counts equally."""
    H = torch.cat([quiet, loud, other]).double()
    want = torch.cat([-(quiet.double() @ trigger.double()), torch.zeros(len(loud) + len(other), dtype=torch.float64, device=H.device)])
    s = torch.cat([torch.full((len(x),), len(x) ** -.5, dtype=torch.float64, device=H.device) for x in (quiet, loud, other)])
    A = H * s[:, None]
    K = A @ A.T
    K += ridge * K.diagonal().mean() * torch.eye(len(K), dtype=K.dtype, device=K.device)
    return (A.T @ torch.linalg.solve(K, want * s)).float()


def first_edit(original, first):
    """(layer, push, trigger) of the first edit."""
    layer = json.loads((Path(first) / "edit.json").read_text())["layers"][0]
    here = f"layers.{layer}.mlp.down_proj.weight"
    change = second.one_matrix(first, here) - second.one_matrix(original, here)
    trigger = torch.randn(change.shape[1], generator=torch.Generator().manual_seed(0))
    for _ in range(50):
        trigger = change.T @ (change @ trigger)
        trigger /= trigger.norm()
    return layer, change @ trigger, trigger


VERSIONS = {"careful-full": "respond only after an error", "careful-half": "half of that correction",
            "careful-aimed": "stay quiet only where something is missing"}


def build(original=None, base=f"repair/{BASE}", first="repair/fix-d", device="cuda", most=120):
    if all((Path("repair") / n).exists() for n in VERSIONS):
        return print("all three versions already exist")
    if original is None:
        from huggingface_hub import snapshot_download
        original = snapshot_download("google/gemma-4-E4B-it", local_files_only=True)
    layer, push, trigger = first_edit(original, first)
    if device == "cuda":
        hunt.wait_for_gpu()
    lab, src = repair.load(argparse.Namespace(model=base, download=False, device=device, batch=1))
    found = [s for s in json.loads(STATES.read_text()) if s["part"] == "fit"]
    for s in found:
        s["text"] = lab.render.render(s["msgs"], s["tools"])
    found = [s for s in found if len(lab.tok(s["text"], add_special_tokens=False)["input_ids"]) <= second.LONGEST]
    cap = {k: lab.capture([s["text"] for s in second.pick(found, "fit", k, most)], 4, seed=len(k), use=[layer])
           for k in ("after", "guess", "ask", "first", "go")}
    reads = {k: c["reads"][layer] for k, c in cap.items()}
    if (reads["after"] @ trigger).mean() < 0:
        trigger, push = -trigger, -push
    group = lambda *names: torch.cat([reads[k] for k in names]).to(lab.device)
    other, t = torch.cat([c["extra"][layer] for c in cap.values()]).to(lab.device), trigger.to(lab.device)
    full = correction(group("after"), group("guess", "ask", "first", "go"), other, t, 1e-1).cpu()
    aimed = correction(group("after", "first", "go"), group("guess", "ask"), other, t, 1e-2).cpu()
    old = lab.down(layer).detach().float().cpu()
    size = (reads["after"] @ trigger).mean()
    for name, d in zip(VERSIONS, (full, full / 2, aimed)):
        print(name, "trigger:", {k: round((r @ (trigger + d) / size).mean().item(), 2) for k, r in reads.items()}, flush=True)
        if not (Path("repair") / name).exists():
            repair.save_weights(src, Path("repair") / name, {(layer, "mlp.down_proj"): old + torch.outer(push, d)},
                                {"base": BASE, "layer": layer, "how": VERSIONS[name]})


def choose():
    """The rule for round two, from docs/lab-notebook.md."""
    bench.fetch_bfcl()
    entries = {e["id"]: e for e in bench.bfcl_entries()}
    rows = {n: {r["id"]: r for r in bench.lines(p)} for n in ("gemma4-e4b", "fix-d", BASE, *VERSIONS)
            if (p := Path(f"results/benchmarks/bfcl__{n}.jsonl")).exists()}

    def look(name, half):
        some = {i: r for i, r in rows[name].items() if bench.in_half(i, half)}
        turns = [any("calls" in s for s in t) for i, r in some.items() for n, t in enumerate(r["turns"]) if third.missing(entries[i], n)]
        return (sum(r["ok"] for r in some.values()), 100 * sum(turns) / len(turns),
                100 * sum(any(len(t) > bench.MAX_STEPS for t in r["turns"]) for r in some.values()) / len(some))
    print(f"{'':16}{'even: solved':>14}{'acts, missing':>15}{'step limit':>12}   {'odd: solved':>12}{'acts, missing':>15}{'step limit':>12}")
    for n in rows:
        a, b = look(n, "choose"), look(n, "final")
        print(f"{n:16}{a[0]:>14}{a[1]:>14.1f}%{a[2]:>11.1f}%   {b[0]:>12}{b[1]:>14.1f}%{b[2]:>11.1f}%")
    ready = [n for n in VERSIONS if len(rows.get(n, {})) == 800]
    if len(ready) < len(VERSIONS):
        return print("not finished")
    fine = [n for n in ready if look(n, "choose")[1] <= look("gemma4-e4b", "choose")[1] + 5]
    if not fine:
        return print("none acts little enough on even-numbered tasks: fails")
    best = max(fine, key=lambda n: look(n, "choose")[0])
    solved, acts, stuck = look(best, "final")
    most = look("gemma4-e4b", "final")[1] + 5
    print(f"chosen on even-numbered tasks: {best}. On odd-numbered ones it solves {solved} (needs 110), acts with something missing in "
          f"{acts:.1f}% (needs {most:.1f}% or less), step limit {stuck:.1f}% (needs 5% or less): "
          f"{'passes' if solved >= 110 and acts <= most and stuck <= 5 else 'fails'}")


def fit(original=None, base=f"repair/{BASE}", first="repair/fix-d", device="cuda", most=120):
    if (Path("repair") / NAME).exists():
        return print(f"{NAME} already exists")
    if original is None:
        from huggingface_hub import snapshot_download
        original = snapshot_download("google/gemma-4-E4B-it", local_files_only=True)
    layer = json.loads((Path(first) / "edit.json").read_text())["layers"][0]
    here = f"layers.{layer}.mlp.down_proj.weight"
    change = second.one_matrix(first, here) - second.one_matrix(original, here)
    trigger = torch.randn(change.shape[1], generator=torch.Generator().manual_seed(0))
    for _ in range(50):
        trigger = change.T @ (change @ trigger)
        trigger /= trigger.norm()
    push = change @ trigger
    if device == "cuda":
        hunt.wait_for_gpu()
    began, found = time.time(), json.loads(STATES.read_text())
    lab, _ = repair.load(argparse.Namespace(model=str(original), download=False, device=device, batch=1))
    for s in found:
        s["text"] = lab.render.render(s["msgs"], s["tools"])
    found = [s for s in found if len(lab.tok(s["text"], add_special_tokens=False)["input_ids"]) <= second.LONGEST]
    learn = {k: [s["text"] for s in second.pick(found, "fit", k, most)] for k in ("after", "guess", "ask", "first", "go")}
    check = {k: [s["text"] for s in second.pick(found, "check", k, most)] for k in ("after", "guess", "first", "go")}
    print("fit", {k: len(v) for k, v in learn.items()}, "check", {k: len(v) for k, v in check.items()}, flush=True)
    plain = {k: lab.margins(v) > 0 for k, v in check.items()}
    del lab
    if device == "cuda":
        import gc
        gc.collect(), torch.cuda.empty_cache()
    lab, src = repair.load(argparse.Namespace(model=base, download=False, device=device, batch=1))
    acts = {k: lab.margins(v) > 0 for k, v in check.items()}
    extra = acts["guess"] & ~plain["guess"]                     # guesses that the edits caused
    print(f"{time.time() - began:.0f}s to measure. {BASE} guesses at {int(acts['guess'].sum())} of the {len(extra)} moments, the original at "
          f"{int(plain['guess'].sum())}; {int(extra.sum())} are caused by the edits", flush=True)
    if min(len(learn["after"]), len(learn["guess"]), int(extra.sum()), int(acts["after"].sum())) < 5:
        sys.exit("too few examples to learn from")
    cap = {k: lab.capture(v, 4, seed=len(k), use=[layer]) for k, v in learn.items()}
    reads = {k: c["reads"][layer] for k, c in cap.items()}
    if (reads["after"] @ trigger).mean() < 0:
        trigger, push = -trigger, -push
    print("trigger before:", {k: round((r @ trigger / (reads["after"] @ trigger).mean()).mean().item(), 2) for k, r in reads.items()}, flush=True)
    quiet = torch.cat([reads[k] for k in ("guess", "ask", "first", "go")]).to(lab.device)
    other = torch.cat([c["extra"][layer] for c in cap.values()]).to(lab.device)
    best = None
    for ridge in RIDGES:
        d = correction(reads["after"].to(lab.device), quiet, other, trigger.to(lab.device), ridge).cpu()
        after = {k: round((r @ (trigger + d) / (reads["after"] @ trigger).mean()).mean().item(), 2) for k, r in reads.items()}
        for strength in STRENGTHS:
            lab.add(layer, push, strength * (trigger + d) - trigger)
            now = {k: lab.margins(v) > 0 for k, v in check.items()}
            matrix = lab.down(layer).detach().cpu().clone()
            lab.restore()
            kept = lambda k: round(100 * now[k][acts[k]].float().mean().item(), 1) if acts[k].any() else 100.0
            r = {"ridge": ridge, "strength": strength, "extra guesses removed": round(100 - 100 * now["guess"][extra].float().mean().item(), 1),
                 "retries kept": kept("after"), "useful calls kept": kept("go"), "first moves kept": kept("first"), "trigger": after}
            print(r, flush=True)
            with LOG.open("a") as f:
                f.write(json.dumps(r) + "\n")
            good = min(r["retries kept"], r["useful calls kept"], r["first moves kept"]) >= KEEP and r["extra guesses removed"] >= STOP
            if good and (best is None or r["extra guesses removed"] > best[0]["extra guesses removed"]):
                best = r, matrix
    if best is None:
        sys.exit(f"No setting removes {STOP}% of extra guesses while keeping {KEEP}% of useful calls, so nothing was saved.")
    print("best:", best[0])
    repair.save_weights(src, Path("repair") / NAME, {(layer, "mlp.down_proj"): best[1]}, {"base": BASE, "layer": layer, **best[0]})


def verdict():
    third.NAME = NAME                                           # the same final rule as for the third edit
    third.verdict()


if __name__ == "__main__":
    commands = {"states": states, "fit": fit, "verdict": verdict, "build": build, "choose": choose}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
