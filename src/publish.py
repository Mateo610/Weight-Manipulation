#!/usr/bin/env python3
"""Upload the model to Hugging Face. It stays private until you say otherwise.

  hf auth login                        once, with a token that can write
  python src/publish.py upload         check everything, then upload to a private page
  python src/publish.py public         make that page public
  python src/publish.py pages          update only the text of both pages, and drop their old versions
"""
import argparse, sys
from pathlib import Path

import json

CARD, LICENSE, MODEL = Path("release/model-card.md"), Path("release/LICENSE"), Path("repair/careful-aimed")
SMALL, SMALL_CARD = {"q6": "Q6_K", "q8": "Q8_0"}, Path("release/gguf-card.md")
WRITTEN_FOR = "Wasabipapi223/Rebound-gemma-4-E4B"               # the name used on the page; replaced by the real one


def problems():
    out = []
    if "⏳" in CARD.read_text() + SMALL_CARD.read_text():
        out.append("the model page still has unfinished parts (⏳)")
    for check in ("same", "example"):
        f = Path(f"results/release/{check}.json")
        if not f.exists() or not json.loads(f.read_text())["ok"]:
            out.append(f"the check '{check}' has not passed: python src/release.py {check}")
    for size, full in SMALL.items():
        if f"| {full} |" in SMALL_CARD.read_text() and not Path(f"4bit/{MODEL.name}-{size}.gguf").exists():
            out.append(f"the {full} file is missing from 4bit/")
    if not list(MODEL.glob("*.safetensors")):
        out.append(f"the model is not in {MODEL}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["upload", "public", "pages"])
    p.add_argument("--name", default=WRITTEN_FOR.split("/")[1])
    args = p.parse_args()
    from huggingface_hub import HfApi
    api = HfApi()
    try:
        repo = f"{api.whoami()['name']}/{args.name}"
    except Exception:
        sys.exit("Not signed in to Hugging Face. Run this first: hf auth login")
    if args.command == "pages":
        for r, card in ((repo, CARD), (f"{repo}-GGUF", SMALL_CARD)):
            api.upload_file(repo_id=r, path_or_fileobj=card.read_text().replace(WRITTEN_FOR, repo).encode(), path_in_repo="README.md",
                            commit_message="Update the page")
            api.super_squash_history(repo_id=r, commit_message="Add the model")
            print(f"Updated: https://huggingface.co/{r}")
    elif args.command == "upload":
        found = problems()
        if found:
            sys.exit("Nothing was uploaded:\n- " + "\n- ".join(found))
        api.create_repo(repo, private=True, exist_ok=True)
        # edit.json holds folder names from this computer, so it stays here.
        api.upload_folder(repo_id=repo, folder_path=MODEL, ignore_patterns=["edit.json", "README.md", ".cache/*"], commit_message="Add the model")
        api.upload_file(repo_id=repo, path_or_fileobj=str(LICENSE), path_in_repo="LICENSE", commit_message="Add the licence")
        api.upload_file(repo_id=repo, path_or_fileobj=CARD.read_text().replace(WRITTEN_FOR, repo).encode(), path_in_repo="README.md",
                        commit_message="Add the model page")
        # Only the sizes that the page lists, so a file without a result is never offered.
        small = f"{repo}-GGUF"
        api.create_repo(small, private=True, exist_ok=True)
        for size, full in SMALL.items():
            if f"| {full} |" in SMALL_CARD.read_text():
                api.upload_file(repo_id=small, path_or_fileobj=f"4bit/{MODEL.name}-{size}.gguf", path_in_repo=f"{args.name}-{full}.gguf",
                                commit_message=f"Add {full}")
        api.upload_file(repo_id=small, path_or_fileobj=str(LICENSE), path_in_repo="LICENSE", commit_message="Add the licence")
        api.upload_file(repo_id=small, path_or_fileobj=SMALL_CARD.read_text().replace(WRITTEN_FOR, repo).encode(), path_in_repo="README.md",
                        commit_message="Add the page")
        print(f"\nUploaded, and private for now. Look them over:\n  https://huggingface.co/{repo}\n  https://huggingface.co/{small}"
              "\nThen: python src/publish.py public")
    else:
        for r in (repo, f"{repo}-GGUF"):
            api.update_repo_settings(r, private=False)
            print(f"Public: https://huggingface.co/{r}")


if __name__ == "__main__":
    main()
