#!/usr/bin/env python3
"""Make and judge the 4-bit files (GGUF, Q4_K_M) that people run in llama.cpp, Ollama and LM Studio.

  python src/fourbit.py setup            find or build llama.cpp (once, up to about 15 minutes)
  python src/fourbit.py make             original-q4 and fix-d-q4
  python src/fourbit.py make --whole     fix-d-q4w: 4-bit, but with the one edited matrix left at 16 bits
  python src/fourbit.py make --eight     original-q8 and fix-d-q8: 8-bit files, about 60% larger
  python src/fourbit.py make --size q6   the same at 6 bits (q5 for 5 bits)
  python src/fourbit.py make --size q8 --of fix-2      the same for another edit (only the edited file)
  python src/fourbit.py verdict          does fix-d keep its gain in 4 bits? The rule is in docs/lab-notebook.md

Files go to 4bit/ (not in git). hunt.py and bench.py can then test them by name.
"""
import argparse, ctypes.util, importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path

import bench

HERE = Path(__file__).resolve().parent.parent                # the top of the repository
SOURCE, CUDA, OUT = HERE / "bench" / "llama.cpp", HERE / "bench" / "cuda", HERE / "4bit"
URL, COMMIT = "https://github.com/ggml-org/llama.cpp", "3f463db4e79139350ce5ab235de63bcc4bb5efdd"
BASE = "google/gemma-4-E4B-it"
KINDS = {"q4": "Q4_K_M", "q5": "Q5_K_M", "q6": "Q6_K", "q8": "Q8_0"}
KEEP = 0.75                                         # share of the full-size gain that the small file must keep


def run(*cmd):
    print("  $", " ".join(map(str, cmd)), flush=True)
    Path("logs").mkdir(exist_ok=True)
    with open("logs/fourbit.log", "w+") as log:         # hundreds of lines, only interesting if something fails
        if subprocess.run([str(c) for c in cmd], stdout=log, stderr=subprocess.STDOUT).returncode:
            log.seek(0)
            lines = log.readlines()
            sys.exit("".join([x for x in lines[:-25] if "error" in x.lower()][:10] + lines[-25:]) + "\nThat command failed. Send this to Claude.")


def sees_gpu(server):
    try:
        p = subprocess.run([str(server), "--list-devices"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(x in p.stdout + p.stderr for x in ("CUDA0", "Vulkan0"))


def get_cuda():
    """NVIDIA's compiler and libraries, from their own pip packages. They go in bench/cuda, apart from everything else."""
    root, folder = CUDA / "nvidia" / "cu13", CUDA.with_name("cuda.partial")
    if not CUDA.exists():
        shutil.rmtree(folder, ignore_errors=True)
        pip = [sys.executable, "-m", "pip"] if importlib.util.find_spec("pip") else ["uv", "pip"]
        run(*pip, "install", "--target", folder, "cuda-toolkit[nvcc,crt,cudart,cublas,cccl,nvml]==13.0.2", "nvidia-nvvm==13.0.88")
        lib = folder / "nvidia" / "cu13" / "lib"
        for name in ("cudart", "cublas", "cublasLt"):            # the plain names that a build looks for
            if not (lib / f"lib{name}.so").exists():
                (lib / f"lib{name}.so").symlink_to(f"lib{name}.so.13")
        if not (lib.parent / "lib64").exists():
            (lib.parent / "lib64").symlink_to("lib")
        driver = ctypes.util.find_library("cuda")                # comes with the graphics driver
        where = next((p for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/lib/x86_64-linux-gnu", "/usr/lib")
                      if (p := Path(d) / (driver or "libcuda.so.1")).exists()), None)
        if where and not (lib / "libcuda.so").exists():
            (lib / "libcuda.so").symlink_to(where)
        folder.rename(CUDA)
    return root


def find_server():
    """A llama-server that can use the GPU: ours, then $LLAMA_SERVER, then any already on this computer."""
    places = [SOURCE / "build" / "bin" / "llama-server", os.environ.get("LLAMA_SERVER"), shutil.which("llama-server")]
    for root in (Path.home(), Path("/opt"), Path("/usr/local")):
        p = subprocess.run(["find", str(root), "-name", "llama-server", "-type", "f", "-perm", "-u+x", "-not", "-path", "*/proc/*"],
                           capture_output=True, text=True)
        places += p.stdout.split("\n")
    return next((str(p) for p in places if p and Path(p).exists() and sees_gpu(p)), None)


def compile_llama(build, gpu):
    print("building llama.cpp", "for the GPU, up to 15 minutes" if gpu else "(converter only)", flush=True)
    shutil.rmtree(build, ignore_errors=True)
    extra = []
    if gpu:
        cuda = get_cuda()                               # 86 = the RTX 30 series
        extra = ["-DGGML_CUDA=ON", f"-DCMAKE_CUDA_COMPILER={cuda}/bin/nvcc", f"-DCUDAToolkit_ROOT={cuda}", "-DCMAKE_CUDA_ARCHITECTURES=86-real"]
    run("cmake", "-S", SOURCE, "-B", build, "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_CURL=OFF", "-DLLAMA_BUILD_TESTS=OFF",
        "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_USE_PREBUILT_UI=OFF", *extra)
    run("cmake", "--build", build, "-j", os.cpu_count() or 4, "--target", "llama-quantize", *(["llama-server"] if gpu else []))


def setup():
    if not (SOURCE / "convert_hf_to_gguf.py").exists():
        SOURCE.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", SOURCE)
        run("git", "-C", SOURCE, "fetch", "-q", "--depth", "1", URL, COMMIT)
        run("git", "-C", SOURCE, "checkout", "-q", "FETCH_HEAD")
    for tool in ("cmake", "g++"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing. Run: sudo apt install -y cmake g++   then try again.")
    build = SOURCE / "build"
    if not (build / "bin" / "llama-quantize").exists() or not find_server():
        try:
            compile_llama(build, True)
        except SystemExit as e:
            print(e, "\nCould not build for the GPU. Building only the converter, and looking for a llama-server already here.", flush=True)
            compile_llama(build, False)
    server = find_server()
    if not server:
        sys.exit("No llama-server that can use the GPU could be built or found. Send this to Claude.")
    print("ready:", server, flush=True)
    return server


def make(whole, size="q4", of="fix-d"):
    server = setup()
    OUT.mkdir(exist_ok=True)
    from huggingface_hub import snapshot_download
    edit = json.loads((HERE / "repair" / "fix-d" / "edit.json").read_text())
    jobs = {"fix-d-q4w": HERE / "repair" / "fix-d"} if whole else {
        "original-q4": Path(snapshot_download(BASE, local_files_only=True)), "fix-d-q4": HERE / "repair" / "fix-d"}
    if size != "q4":
        jobs = {f"fix-d-{size}": HERE / "repair" / "fix-d", f"original-{size}": Path(snapshot_download(BASE, local_files_only=True))}
    if of != "fix-d":
        jobs = {f"{of}-{size}": HERE / "repair" / of}
    subprocess.run([server, "--version"])
    for name, folder in jobs.items():
        small, big = OUT / f"{name}.gguf", OUT / f"{'original' if name.startswith('original') else folder.name}.bf16.gguf"
        if not small.exists():
            if shutil.disk_usage(OUT).free < 25e9:
                sys.exit("less than 25 GB of disk space is free; clear some and try again")
            if not big.exists():
                run(sys.executable, SOURCE / "convert_hf_to_gguf.py", folder, "--outtype", "bf16", "--outfile", f"{big}.partial")
                Path(f"{big}.partial").rename(big)
            extra = [f"--tensor-type=blk.{l}.ffn_down=f16" for l in edit["layers"]] if whole else []
            extra = [x for e in extra for x in e.split("=", 1)]
            run(SOURCE / "build" / "bin" / "llama-quantize", *extra, big, f"{small}.partial", KINDS[size])
            Path(f"{small}.partial").rename(small)
            if name.startswith("original"):
                big.unlink()                            # 16 GB, not needed again
        register(name, str(folder), str(small), server)
        print(f"made {small.name}: {small.stat().st_size / 1e9:.2f} GB", flush=True)


def register(name, folder, file, server):
    table = HERE / "models-edited.json"
    models = [m for m in (json.loads(table.read_text()) if table.exists() else []) if m["name"] != name]
    models.append({"name": name, "id": folder, "gguf": file, "server": server, "max_len": 32768, "slots": 4 if name.endswith(("q6", "q8")) else 6,
                   "modes": {"no_think": {"enable_thinking": False}}})
    table.write_text(json.dumps(models, indent=1))


def solved(name, out=Path("results/benchmarks")):
    path = out / f"bfcl__{name}.jsonl"
    return {r["id"]: r["ok"] for r in bench.lines(path)} if path.exists() else {}


def verdict():
    big, big_fix, small = solved("gemma4-e4b"), solved("fix-d"), solved("original-q4")
    for size in ("q8", "q6", "q5"):
        plain, fix = solved(f"original-{size}"), solved(f"fix-d-{size}")
        if len(plain) == len(fix) == len(big):
            gain = sum(fix.values()) - sum(plain.values())
            print(f"fix-d-{size}: {sum(plain.values())} -> {sum(fix.values())}, gain {gain}: "
                  f"{'passes' if gain >= KEEP * (sum(big_fix.values()) - sum(big.values())) else 'fails'}. " + bench.versus(plain, fix))
    for of, size in [(m, z) for m in ("fix-2", "careful-aimed") for z in ("q8", "q6", "q5", "q4")]:
        second, plain, fix = solved(of), solved(f"original-{size}"), solved(f"{of}-{size}")
        if len(plain) == len(fix) == len(big) == len(second):
            gain, want = sum(fix.values()) - sum(plain.values()), KEEP * (sum(second.values()) - sum(big.values()))
            print(f"{of}-{size}: {sum(plain.values())} -> {sum(fix.values())}, gain {gain} (needs {want:.0f}): "
                  f"{'passes' if gain >= want else 'fails'}. " + bench.versus(plain, fix))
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
    p.add_argument("--eight", action="store_true", help="8-bit files")
    p.add_argument("--size", choices=list(KINDS), default="q4")
    p.add_argument("--of", default="fix-d", help="which edited model, by its name in repair/")
    a = p.parse_args()
    {"setup": setup, "make": lambda: make(a.whole, "q8" if a.eight else a.size, a.of), "verdict": verdict}[a.command]()
