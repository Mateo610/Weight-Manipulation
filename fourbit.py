#!/usr/bin/env python3
"""Make and judge the 4-bit files (GGUF, Q4_K_M) that people run in llama.cpp, Ollama and LM Studio.

  python fourbit.py setup            find or build llama.cpp (once, up to about 15 minutes)
  python fourbit.py make             original-q4 and fix-d-q4
  python fourbit.py make --whole     fix-d-q4w: 4-bit, but with the one edited matrix left at 16 bits
  python fourbit.py verdict          does fix-d keep its gain in 4 bits? The rule is in README.md

Files go to 4bit/ (not in git). hunt.py and bench.py can then test them by name.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

import bench

HERE = Path(__file__).resolve().parent
SOURCE, OUT = HERE / "bench" / "llama.cpp", HERE / "4bit"
URL, COMMIT = "https://github.com/ggml-org/llama.cpp", "3f463db4e79139350ce5ab235de63bcc4bb5efdd"
BASE = "google/gemma-4-E4B-it"
KEEP = 0.75                                         # share of the full-size gain that the small file must keep


def run(*cmd):
    print("  $", " ".join(map(str, cmd)), flush=True)
    Path("logs").mkdir(exist_ok=True)
    with open("logs/fourbit.log", "w+") as log:         # hundreds of lines, only interesting if something fails
        if subprocess.run([str(c) for c in cmd], stdout=log, stderr=subprocess.STDOUT).returncode:
            log.seek(0)
            sys.exit("".join(log.readlines()[-25:]) + "\nThat command failed. Send this to Claude.")


def sees_gpu(server):
    try:
        p = subprocess.run([str(server), "--list-devices"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(x in p.stdout + p.stderr for x in ("CUDA0", "Vulkan0"))


def find_nvcc():
    found = [shutil.which("nvcc"), *sorted(Path("/usr/local").glob("cuda*/bin/nvcc"), reverse=True)]
    return next((str(x) for x in found if x and Path(x).exists()), None)


def find_server():
    """A llama-server that can use the GPU: ours, then $LLAMA_SERVER, then any already on this computer."""
    places = [SOURCE / "build" / "bin" / "llama-server", os.environ.get("LLAMA_SERVER"), shutil.which("llama-server")]
    for root in (Path.home(), Path("/opt"), Path("/usr/local")):
        p = subprocess.run(["find", str(root), "-name", "llama-server", "-type", "f", "-perm", "-u+x", "-not", "-path", "*/proc/*"],
                           capture_output=True, text=True)
        places += p.stdout.split("\n")
    return next((str(p) for p in places if p and Path(p).exists() and sees_gpu(p)), None)


def compile_llama(build, nvcc):
    print("building llama.cpp", "for the GPU" if nvcc else "(converter only)", flush=True)
    gpu = ["-DGGML_CUDA=ON", f"-DCMAKE_CUDA_COMPILER={nvcc}"] if nvcc else []
    run("cmake", "-S", SOURCE, "-B", build, "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_CURL=OFF", "-DLLAMA_BUILD_TESTS=OFF",
        "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_USE_PREBUILT_UI=OFF", *gpu)
    run("cmake", "--build", build, "-j", os.cpu_count() or 4, "--target", "llama-quantize", *(["llama-server"] if nvcc else []))


def setup():
    if not (SOURCE / "convert_hf_to_gguf.py").exists():
        SOURCE.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", SOURCE)
        run("git", "-C", SOURCE, "fetch", "-q", "--depth", "1", URL, COMMIT)
        run("git", "-C", SOURCE, "checkout", "-q", "FETCH_HEAD")
    for tool in ("cmake", "g++"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing. Run: sudo apt install -y cmake g++   then try again.")
    build, nvcc = SOURCE / "build", find_nvcc()
    if not (build / "bin" / "llama-quantize").exists() or not (nvcc is None or sees_gpu(build / "bin" / "llama-server") or find_server()):
        try:
            compile_llama(build, nvcc)
        except SystemExit as e:
            if not nvcc:
                raise
            print(e, "\nCould not build for the GPU. Building only the converter, and looking for a llama-server already here.", flush=True)
            shutil.rmtree(build, ignore_errors=True)
            compile_llama(build, None)
    server = find_server()
    if not server:
        sys.exit("No llama-server that can use the GPU was found, and there is no CUDA compiler to build one.\n"
                 "Run: sudo apt install -y nvidia-cuda-toolkit   then try again, or send this to Claude.")
    print("ready:", server, flush=True)
    return server


def make(whole):
    server = setup()
    OUT.mkdir(exist_ok=True)
    from huggingface_hub import snapshot_download
    edit = json.loads((HERE / "repair" / "fix-d" / "edit.json").read_text())
    jobs = {"fix-d-q4w": HERE / "repair" / "fix-d"} if whole else {
        "original-q4": Path(snapshot_download(BASE, local_files_only=True)), "fix-d-q4": HERE / "repair" / "fix-d"}
    for name, folder in jobs.items():
        small, big = OUT / f"{name}.gguf", OUT / f"{folder.name if folder.name == 'fix-d' else 'original'}.bf16.gguf"
        if not small.exists():
            if shutil.disk_usage(OUT).free < 25e9:
                sys.exit("less than 25 GB of disk space is free; clear some and try again")
            if not big.exists():
                run(sys.executable, SOURCE / "convert_hf_to_gguf.py", folder, "--outtype", "bf16", "--outfile", f"{big}.partial")
                Path(f"{big}.partial").rename(big)
            extra = [f"--tensor-type=blk.{l}.ffn_down=f16" for l in edit["layers"]] if whole else []
            extra = [x for e in extra for x in e.split("=", 1)]
            run(SOURCE / "build" / "bin" / "llama-quantize", *extra, big, f"{small}.partial", "Q4_K_M")
            Path(f"{small}.partial").rename(small)
            if name == "original-q4":
                big.unlink()                            # 16 GB, not needed again
        register(name, str(folder), str(small), server)
        print(f"made {small.name}: {small.stat().st_size / 1e9:.2f} GB", flush=True)


def register(name, folder, file, server):
    table = HERE / "models-edited.json"
    models = [m for m in (json.loads(table.read_text()) if table.exists() else []) if m["name"] != name]
    models.append({"name": name, "id": folder, "gguf": file, "server": server, "max_len": 32768,
                   "modes": {"no_think": {"enable_thinking": False}}})
    table.write_text(json.dumps(models, indent=1))


def solved(name, out=Path("benchmarks")):
    path = out / f"bfcl__{name}.jsonl"
    return {r["id"]: r["ok"] for r in bench.lines(path)} if path.exists() else {}


def verdict():
    big, big_fix, small = solved("gemma4-e4b"), solved("fix-d"), solved("original-q4")
    need = KEEP * (sum(big_fix.values()) - sum(big.values()))
    print(f"full size: {sum(big.values())} -> {sum(big_fix.values())} of {len(big)}; 4-bit must gain at least {need:.0f}")
    share = sum(small.values()) / max(1, len(small))
    if len(small) == len(big) and not .12 <= share <= .20:
        print(f"The 4-bit original solves {100 * share:.1f}%, outside 12% to 20%, so something is off. Send this to Claude.")
        return print("suspect")
    passed = None
    for name in ("fix-d-q4", "fix-d-q4w"):
        fix = solved(name)
        if len(fix) != len(big) or len(small) != len(big):
            print(f"{name}: not finished ({len(fix)}/{len(big)}; original-q4 {len(small)}/{len(big)})")
            continue
        gain = sum(fix.values()) - sum(small.values())
        ok = gain >= need
        print(f"{name}: {sum(small.values())} -> {sum(fix.values())}, gain {gain}: {'passes' if ok else 'fails'}. "
              + bench.versus(small, fix))
        passed = passed or (name if ok else None)
    print(passed or "none")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["setup", "make", "verdict"])
    p.add_argument("--whole", action="store_true", help="leave the edited matrix at 16 bits")
    a = p.parse_args()
    {"setup": setup, "make": lambda: make(a.whole), "verdict": verdict}[a.command]()
