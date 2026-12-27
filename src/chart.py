#!/usr/bin/env python3
"""Draw the chart in README.md from the saved results: python src/chart.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
LOOK = {"light": dict(ink="#191919", quiet="#666666", bar="#c4c4c4", accent="#257de0", line="#d9d9d9", page="#ffffff"),
        "dark": dict(ink="#efefef", quiet="#9c9c9c", bar="#5c5c5c", accent="#338ced", line="#3a3a3a", page="#191919")}


def solved(name):
    rows = {r["id"]: r["ok"] for r in map(json.loads, (ROOT / f"results/benchmarks/bfcl__{name}.jsonl").open())}
    assert len(rows) == 800, name
    return 100 * sum(rows.values()) / 800


def bars():
    return [("Original", solved("gemma4-e4b")), ("Original, told to try again", solved("gemma4-e4b-rule")),
            ("Best of 20 random edits", max(solved(f"rand-{i}") for i in range(1, 21))), ("Ordinary fine-tune (LoRA)", solved("tune-1")),
            ("Two edits, final version", solved("careful-aimed")), ("Original, thinking on (slower)", solved("gemma4-e4b-think"))]


def draw(look, rows, star="Two edits, final version"):
    left, top, step, thick, right, width = 236, 74, 36, 20, 700, 760
    x = lambda v: left + (right - left) * v / 35
    bottom = top + step * len(rows)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {bottom + 20}" font-family="{FONT}" role="img" '
           f'aria-label="Tasks solved out of 800: ' + "; ".join(f"{n} {v:.1f}%" for n, v in rows) + '">',
           f'<rect width="100%" height="100%" fill="{look["page"]}"/>',
           f'<text x="16" y="28" font-size="17" font-weight="600" fill="{look["ink"]}">Two edited matrices nearly double the score, with no training</text>',
           f'<text x="16" y="50" font-size="13" fill="{look["quiet"]}">Gemma 4 E4B, share of 800 multi-turn tool tasks solved (BFCL v4)</text>']
    for i, (name, v) in enumerate(rows):
        y, bold = top + step * i + (step - thick) / 2, name == star
        end = x(v)
        out += [f'<text x="{left - 12}" y="{y + 15}" font-size="13" text-anchor="end" fill="{look["ink"] if bold else look["quiet"]}"'
                f'{" font-weight=" + chr(34) + "600" + chr(34) if bold else ""}>{name}</text>',
                f'<path d="M{left} {y}H{end - 4:.1f}a4 4 0 0 1 4 4v{thick - 8}a4 4 0 0 1 -4 4H{left}z" fill="{look["accent"] if bold else look["bar"]}"/>',
                f'<text x="{end + 8:.1f}" y="{y + 15}" font-size="13" fill="{look["ink"]}"{" font-weight=" + chr(34) + "600" + chr(34) if bold else ""}>{v:.1f}%</text>']
    out += [f'<path d="M{left} {top}V{bottom}" stroke="{look["line"]}" stroke-width="1"/>', "</svg>"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    rows = bars()
    for mode, look in LOOK.items():
        path = ROOT / "docs" / f"score-{mode}.svg"
        path.write_text(draw(look, rows))
        print(path.relative_to(ROOT), [f"{v:.1f}" for _, v in rows])
