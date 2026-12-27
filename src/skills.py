#!/usr/bin/env python3
"""Did the edit damage anything else? Compares models on maths, instruction following and ordinary tool use.

  python src/skills.py check                                  no GPU: is the scoring right?
  python src/skills.py run --only gemma4-e4b fix-d
  python src/skills.py report

gsm8k   1,319 school maths problems (github.com/openai/grade-school-math, MIT)
ifeval  541 prompts with rules a program can check, such as "no commas" (google-research, Apache 2.0). Google's own
        checker is used unchanged; "strict" score, where every rule in a prompt must be met.
Both are downloaded at a fixed version into bench/. Thinking is off and temperature is 0. Safe to stop and restart.
"""
import argparse, atexit, hashlib, json, os, random, re, subprocess, sys, tempfile, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench, hunt

HERE = Path(__file__).resolve().parent.parent                # the top of the repository
HOME = HERE / "bench" / "skills"
GOOGLE = "https://raw.githubusercontent.com/google-research/google-research/b58316bfe718ba898b4a6f332624186b17140061/instruction_following_eval/"
OPENAI = "https://raw.githubusercontent.com/openai/grade-school-math/3101c7d5072418e28b9008a6636bde82a006892c/grade_school_math/data/"
NLTK = "https://raw.githubusercontent.com/nltk/nltk_data/550b6625bcef1f2abff2ff770a5a0d272c9c6b2a/packages/tokenizers/"
FILES = {
    "gsm8k.jsonl": (OPENAI + "test.jsonl", "3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"),
    "ifeval.jsonl": (GOOGLE + "data/input_data.jsonl", "67ffeee0fcb87c317c5b08a2de85557b4a7e96ada6178aa645b4954fe4b53d49"),
    "instruction_following_eval/instructions.py": (GOOGLE + "instructions.py", "60e086f5342a03ce8e18b64bbcccf86308f523c08aa826707a562150a52f3edf"),
    "instruction_following_eval/instructions_registry.py": (GOOGLE + "instructions_registry.py", "ec92d72c264f6d906978613085db262356174300370a3fffe6fefd5969ce9cfc"),
    "instruction_following_eval/instructions_util.py": (GOOGLE + "instructions_util.py", "a73797261eee5bf447e279d82a2b700b1bdd3cb1193412dbab1270a85832bc6b"),
    "instruction_following_eval/evaluation_lib.py": (GOOGLE + "evaluation_lib.py", "35decc06000718487f44d7deafa6d3f48a8ec0886281edf40162c0265b7d248c"),
    "nltk/tokenizers/punkt_tab.zip": (NLTK + "punkt_tab.zip", "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106"),
}
NEEDS = ["absl-py", "immutabledict", "langdetect==1.0.9", "nltk==3.10.4"]
ASK = "\n\nWork through the problem step by step. Then write the final number on its own last line, like this:\nAnswer: 42"


# ------------------------------------------------------------------ downloads
def fetch():
    for name, (url, sha) in FILES.items():
        path = HOME / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != sha:
                sys.exit(f"{name} is not the version this script was written for")
            path.write_bytes(data)
    deps = HOME / "deps"                            # kept apart, so nothing in the vLLM environment changes
    if not (deps / "nltk").exists():
        pip = [sys.executable, "-m", "pip"]
        if subprocess.run([*pip, "--version"], capture_output=True).returncode:
            pip = ["uv", "pip"]
        subprocess.run([*pip, "install", "-q", "--target", str(deps), *NEEDS], check=True)
    sys.path[:0] = [str(deps), str(HOME)]           # first, so an older nltk in the environment is not picked up
    import langdetect, nltk
    if Path(nltk.__file__).resolve().parent != (deps / "nltk").resolve():
        sys.exit(f"using the wrong copy of nltk: {nltk.__file__}")
    langdetect.DetectorFactory.seed = 0             # it guesses at random otherwise
    # nltk refuses data that other accounts could have changed, and Ubuntu's default lets a user's group write.
    # So unpack a fresh copy that only this user can write, from the download once its checksum is confirmed.
    packed = HOME / "nltk" / "tokenizers" / "punkt_tab.zip"
    if hashlib.sha256(packed.read_bytes()).hexdigest() != FILES["nltk/tokenizers/punkt_tab.zip"][1]:
        sys.exit(f"{packed} has changed since it was downloaded; delete it and try again")
    before = os.umask(0o077)
    try:
        private = tempfile.TemporaryDirectory(prefix="nltk-")
        zipfile.ZipFile(packed).extractall(Path(private.name) / "tokenizers")
    finally:
        os.umask(before)
    atexit.register(private.cleanup)
    nltk.data.path[:] = [private.name]


# -------------------------------------------------------------------- the tests
def number(text):
    text = text.replace(",", "").replace("$", "").rstrip(".")
    try:
        return float(text)
    except ValueError:
        return None


def last_number(reply):
    marked = re.findall(r"answer\s*:?[\s*$]*(-?\$?[\d,]*\.?\d+)", reply, re.I)
    found = marked or re.findall(r"-?\$?\d[\d,]*\.?\d*", reply)
    return number(found[-1]) if found else None


def gsm8k():
    rows = [json.loads(x) for x in (HOME / "gsm8k.jsonl").read_text().splitlines()]
    return [{"id": i, "prompt": r["question"] + ASK, "want": number(r["answer"].split("####")[1].strip()),
             "worked": r["answer"]} for i, r in enumerate(rows)]


def ifeval():
    rows = [json.loads(x) for x in (HOME / "ifeval.jsonl").read_text().splitlines()]
    return [{"id": r["key"], "prompt": r["prompt"], "raw": r} for r in rows]


def grade_gsm8k(item, reply):
    got = last_number(reply)
    return got is not None and abs(got - item["want"]) < 1e-6


def grade_ifeval(item, reply):
    from instruction_following_eval import evaluation_lib as lib
    random.seed(0)                                  # one prompt asks about "#", and the checker swaps in a random letter
    r = item["raw"]
    inp = lib.InputExample(key=r["key"], instruction_id_list=r["instruction_id_list"], prompt=r["prompt"],
                           kwargs=[{k: v for k, v in kw.items() if v is not None} for kw in r["kwargs"]])
    return bool(lib.test_instruction_following_strict(inp, {r["prompt"]: reply}).follow_all_instructions)


TESTS = {"gsm8k": (gsm8k, grade_gsm8k, 1024), "ifeval": (ifeval, grade_ifeval, 2048)}


def check():
    ok = True
    items = gsm8k()
    good = sum(grade_gsm8k(x, x["worked"].split("####")[0] + f"\n**Answer: ${x['want']:,.0f}**" if x["want"] == int(x["want"])
                           else f"Answer: {x['want']}") for x in items)
    bad = sum(grade_gsm8k(x, f"First 12.\nAnswer: {x['want'] + 1:g}") for x in items)
    print(f"gsm8k: {good}/{len(items)} right answers accepted, {bad} wrong ones accepted")
    ok &= good == len(items) == 1319 and bad == 0
    rules = {x["raw"]["instruction_id_list"][0]: x for x in ifeval() if len(x["raw"]["instruction_id_list"]) == 1}
    cases = [("punctuation:no_comma", "No commas here at all.", "One, two, three."),
             ("change_case:english_lowercase", "this whole reply is written in lower case letters.", "This Is Not."),
             ("startend:quotation", '"All of it is in quotes."', "None of it is in quotes.")]
    for name, yes, no in cases:
        a, b = grade_ifeval(rules[name], yes), grade_ifeval(rules[name], no)
        print(f"ifeval {name}: obeying reply {'passes' if a else 'FAILS'}, breaking reply {'PASSES' if b else 'fails'}")
        ok &= a and not b
    every = [grade_ifeval(x, "This is a plain sentence. Here is another one.") for x in ifeval()]
    print(f"ifeval: all {len(every)} prompts can be scored; a lazy two-sentence reply passes {sum(every)}")
    return ok and len(every) == 541 and sum(every) < 200


# --------------------------------------------------------------------- running
def run_model(spec, args, out, make_model=bench.Model):
    label = spec["name"] + ("-again" if args.again else "")
    todo = [t for t in args.tests if not (out / f"{t}__{label}.json").exists()]
    if not todo:
        return print("  already done")
    proc, log, url = None, None, args.server
    try:
        if not url:
            if hunt.port_busy(args.port):
                raise RuntimeError(f"port {args.port} is already in use; pick another with --port")
            url = f"http://127.0.0.1:{args.port}"
            log = open(out / f"{spec['name']}.vllm.log", "w")
            proc = hunt.start_and_wait(spec, args.port, log)
        for name in todo:
            load, grade, limit = TESTS[name]
            model, items, began = make_model(spec, url), load()[:args.limit], time.time()
            model.set_mode("no_think", {"enable_thinking": False})
            model.max_tokens = limit
            tries = [model]
            if args.samples > 1:                    # several different replies to each prompt
                items = [{**x, "id": f"{x['id']}#{s}", "try": s} for s in range(args.samples) for x in items]
                tries = []
                for s in range(args.samples):
                    m = make_model({**spec, "temperature": args.temperature, "seed": s}, url)
                    m.set_mode("no_think", {"enable_thinking": False})
                    m.max_tokens = limit
                    tries.append(m)

            def one(x):
                text, finish = tries[x.get("try", 0)].gen([{"role": "user", "content": x["prompt"]}])
                return hunt.clean_text(text), finish
            with ThreadPoolExecutor(args.workers) as pool:
                replies = list(pool.map(one, items))
            rows = [{"id": x["id"], "ok": grade(x, reply), "cut": finish == "length", "reply": reply}
                    for x, (reply, finish) in zip(items, replies)]
            hunt.save(out / f"{name}__{label}.json", rows)
            print(f"  {name:8} {100 * sum(r['ok'] for r in rows) / len(rows):.1f}%  {time.time() - began:.0f}s", flush=True)
    finally:
        if proc:
            hunt.stop(proc)
        if log:
            log.close()


def report(out, base):
    lines = ["GENERAL SKILLS, thinking off", "", f"{'':10}{'model':18}{'score':>9}{'solved':>13}{'cut off':>9}"]
    notes = []
    for name in TESTS:
        runs = {p.stem.split("__")[1]: {str(r["id"]): r for r in json.loads(p.read_text())} for p in sorted(out.glob(f"{name}__*.json"))}
        for model, rows in sorted(runs.items(), key=lambda x: x[0] != base):
            n, good = len(rows), sum(r["ok"] for r in rows.values())
            lines.append(f"{name:10}{model:18}{100 * good / n:>8.1f}%{f'{good}/{n}':>13}{sum(r['cut'] for r in rows.values()):>9}")
            if model != base and base in runs:
                a = runs[base]
                same = sum(a[i]["reply"] == rows[i]["reply"] for i in a if i in rows)
                notes.append(f"{name}: {model} against {base}: "
                             + bench.versus({i: r["ok"] for i, r in a.items()}, {i: r["ok"] for i, r in rows.items()})
                             + f"; {100 * same / n:.0f}% of replies are word for word the same")
    return "\n".join([*lines, "", *notes])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "run", "report"])
    p.add_argument("--only", nargs="+", default=["gemma4-e4b", "fix-d"])
    p.add_argument("--tests", nargs="+", choices=list(TESTS), default=list(TESTS))
    p.add_argument("--out", type=Path, default=Path("results/skills"))
    p.add_argument("--base", default="gemma4-e4b")
    p.add_argument("--again", action="store_true", help="run the same thing a second time, saved as NAME-again, to see the noise")
    p.add_argument("--samples", type=int, default=1, help="replies per prompt; use with --temperature and another --out")
    p.add_argument("--temperature", type=float, default=1.0, help="only used with --samples")
    p.add_argument("--workers", type=int, default=32)
    p.add_argument("--port", type=int, default=8123)
    p.add_argument("--server", help="use a vLLM server that is already running")
    p.add_argument("--limit", type=int, help="quick trial with this many prompts; use another --out")
    args = p.parse_args()
    if args.command != "report":
        fetch()
    if args.command == "check":
        sys.exit(0 if check() else 1)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        known = {s["name"]: s for f in ("models-scan.json", "models.json", "models-edited.json") if (HERE / f).exists()
                 for s in json.loads((HERE / f).read_text())}
        missing = [n for n in args.only if n not in known]
        if missing:
            p.error(f"unknown model: {', '.join(missing)}")
        for name in args.only:
            print(f"\n{name}", flush=True)
            try:
                run_model(known[name], args, args.out)
            except Exception as e:
                print(f"  stopped: {e!r}", flush=True)
    text = report(args.out, args.base)
    (args.out / "report.txt").write_text(text + "\n")
    print("\n" + text)


if __name__ == "__main__":
    main()
