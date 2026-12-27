#!/usr/bin/env python3
"""Seventeen more random edits, so fix-d is compared with twenty.

  python src/randoms.py make             work out the changed matrix for each (one model load, about 50 MB each)
  python src/randoms.py use 7            put random edit 7 into the working copy, so bench.py can test it as rand-7
  python src/randoms.py report

Each random edit fires at the same moments as fix-d, in the same matrix and with the same size, but pushes in a random
direction. One working copy of the model (16 GB) is reused, with only that matrix swapped.
"""
import json, shutil, sys
from pathlib import Path

import bench

HERE = Path(__file__).resolve().parent.parent                # the top of the repository
STORE, WORK = HERE / "repair" / "randoms", HERE / "repair" / "rand-work"
FIRST, LAST = 1, 20


def header(path):
    with open(path, "rb") as f:
        n = int.from_bytes(f.read(8), "little")
        return json.loads(f.read(n)), 8 + n


def locate(folder, layer):
    """(file, tensor name, start, end) of the edited matrix."""
    import re
    for f in sorted(Path(folder).glob("*.safetensors")):
        table, base = header(f)
        for k, v in table.items():
            if re.search(rf"(?:^|\.)layers\.{layer}\.mlp\.down_proj\.weight$", k) and not re.search(r"vision|visual|audio|mtp", k):
                return f, k, base + v["data_offsets"][0], base + v["data_offsets"][1]
    sys.exit(f"no matrix for layer {layer} in {folder}")


def stored(folder, layer):
    f, _, a, b = locate(folder, layer)
    with open(f, "rb") as h:
        h.seek(a)
        return h.read(b - a)


def settings():
    """Everything the random edits share with fix-d: layer, size and the moments they fire at."""
    return json.loads((HERE / "repair" / "fix-d" / "edit.json").read_text())


def make(args=None):
    import argparse, torch, repair
    edit = settings()
    layer, gain = edit["layers"][0], edit["gain"]
    want = [s for s in range(FIRST, LAST + 1) if not (STORE / f"{s}.bin").exists()]
    if not want:
        return print("all random edits are ready")
    STORE.mkdir(parents=True, exist_ok=True)
    lab, src = repair.load(args or argparse.Namespace(model="google/gemma-4-E4B-it", download=False, device="cuda", batch=8))
    study = repair.Study(lab, ridge=edit["ridge"], recipe=edit.get("recipe") or "v2", use=[layer])
    for s in want:
        study.seed = s
        study.apply([layer], gain, "random")
        data = lab.down(layer).detach().cpu().clone().contiguous()     # a copy, before the next line undoes the edit
        study.lab.restore()
        (STORE / f"{s}.partial").write_bytes(data.view(torch.uint8).numpy().tobytes())
        (STORE / f"{s}.partial").rename(STORE / f"{s}.bin")
    # The first three were made before, so they show whether this gives the same edits.
    shape = tuple(data.shape)
    plain = lab.down(layer).detach().cpu().float()
    read = lambda b: torch.frombuffer(bytearray(b), dtype=data.dtype).reshape(shape).float() - plain
    for s in (1, 2, 3):
        if not (HERE / "repair" / f"rand-{s}").exists():
            print(f"random edit {s}: the old copy is gone, so it was not compared")
            continue
        old, new = read(stored(HERE / "repair" / f"rand-{s}", layer)), read((STORE / f"{s}.bin").read_bytes())
        match = torch.nn.functional.cosine_similarity(old.flatten(), new.flatten(), 0).item()
        print(f"random edit {s}: {100 * match:.2f}% the same as the one tested before; size {new.norm():.2f} against {old.norm():.2f}")
        if match < .98 or not .95 < new.norm() / old.norm() < 1.05:
            sys.exit("these are not the same kind of edit as before, so nothing more was run. Send this to Claude.")
    print(f"made {len(want)} random edits")


def use(seed):
    layer = settings()["layers"][0]
    if not (WORK / "ready").exists():
        shutil.rmtree(WORK, ignore_errors=True)
        source = HERE / "repair" / "fix-d"
        if shutil.disk_usage(HERE).free < 1.2 * sum(f.stat().st_size for f in source.iterdir()):
            sys.exit("not enough disk space for the working copy")
        shutil.copytree(source, WORK)                   # a true copy: the originals must never change
        (WORK / "ready").touch()
    f, _, a, b = locate(WORK, layer)
    data = (STORE / f"{seed}.bin").read_bytes()
    assert len(data) == b - a and f.stat().st_nlink == 1
    with open(f, "r+b") as h:
        h.seek(a)
        h.write(data)
    assert stored(WORK, layer) == data
    (WORK / "edit.json").write_text(json.dumps({"write": "random", "seed": seed, "layers": [layer]}))
    table = HERE / "models-edited.json"
    models = [m for m in json.loads(table.read_text()) if m["name"] != f"rand-{seed}"]
    models.append({"name": f"rand-{seed}", "id": str(WORK), "vllm_args": ["--language-model-only"],
                   "modes": {"no_think": {"enable_thinking": False}}})
    table.write_text(json.dumps(models, indent=1))
    print(f"rand-{seed} is in place")


def report():
    from fourbit import solved
    base, fix = sum(solved("gemma4-e4b").values()), sum(solved("fix-d").values())
    done = {s: v for s in range(FIRST, LAST + 1) if len(v := solved(f"rand-{s}")) == 800}
    scores = sorted(sum(v.values()) for v in done.values())
    print(f"BFCL, 800 tasks: original {base}, fix-d {fix}, {len(done)} random edits: {scores}")
    if scores:
        n, beat = len(scores), sum(x >= fix for x in scores)
        print(f"best random edit {max(scores)} ({max(scores) / 8:.1f}%), average {sum(scores) / n:.0f} ({sum(scores) / n / 8:.1f}%)")
        print(f"random edits that match or beat fix-d: {beat} of {n}; chance of that if the direction did not matter: "
              f"at most {100 * (beat + 1) / (n + 1):.1f}%")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "use" and len(sys.argv) == 3:
        use(int(sys.argv[2]))
    elif command in ("make", "report") and len(sys.argv) == 2:
        {"make": make, "report": report}[command]()
    else:
        sys.exit(__doc__)
