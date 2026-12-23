"""Score speech-to-text systems against reference lines, and compare two of them line by line.

    stt-score lines.tsv --baseline live --system rehear

lines.tsv has one row per caller line: `id`, `group` (the call it came from), `split`
(`dev` or `test`; empty = decided by a hash of `group`), `said` (what was really said;
`-` = can't be made out, left out), then one column per system with what it heard.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from dataclasses import dataclass
from math import comb
from pathlib import Path

from stt_eval import text

SHORT = 3  # words: "Po.", "Jo, faleminderit.", "Mirë, si jeni?"


def read_lines(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for r in rows:
        r["split"] = (r.get("split") or "").strip() or split_of(r.get("group") or r["id"])
    return rows


def write_lines(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def split_of(group: str) -> str:
    """Whole calls go to one side: lines of the same call are not independent."""
    return "dev" if hashlib.sha1(group.encode()).digest()[0] % 2 == 0 else "test"


def scored(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["said"].strip() not in ("", "-")]


@dataclass
class Score:
    lines: int
    wer: float
    short_wer: float | None  # None: no short lines
    exact: int
    flips: int
    yes_no: int
    numbers: int


def errors(said: str, heard: str) -> int:
    return text.edit_distance(text.words(said), text.words(heard))


def score(rows: list[dict], system: str) -> Score:
    rows = scored(rows)
    total = sum(len(text.words(r["said"])) for r in rows)
    short = [r for r in rows if len(text.words(r["said"])) <= SHORT]
    short_total = sum(len(text.words(r["said"])) for r in short)
    return Score(
        lines=len(rows),
        wer=sum(errors(r["said"], r[system]) for r in rows) / total if total else 0.0,
        short_wer=sum(errors(r["said"], r[system]) for r in short) / short_total if short_total else None,
        exact=sum(text.words(r["said"]) == text.words(r[system]) for r in rows),
        flips=sum(text.flipped(r["said"], r[system]) for r in rows),
        yes_no=sum(1 for r in rows if (a := text.yes_no(r["said"])) and (b := text.yes_no(r[system])) and a != b),
        numbers=sum(text.numbers(r["said"]) != text.numbers(r[system]) for r in rows),
    )


def better_worse(rows: list[dict], baseline: str, system: str) -> tuple[int, int]:
    """Lines where `system` has fewer / more word errors than `baseline`."""
    better = worse = 0
    for r in scored(rows):
        a, b = errors(r["said"], r[baseline]), errors(r["said"], r[system])
        better += b < a
        worse += b > a
    return better, worse


def sign_test(better: int, worse: int) -> float:
    """Two-sided exact sign test: how likely a split this uneven is if neither system is better.

    Ties (same errors) are left out. Lines, not words: a few long lines can't carry it.
    """
    n = better + worse
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(max(better, worse), n + 1)) / 2**n
    return min(1.0, 2 * tail)


def report(rows: list[dict], baseline: str, system: str) -> str:
    out = [f"{'split':5} {'lines':>5} {'system':12} {'WER':>6} {'short':>6} {'exact':>5} "
           f"{'flips':>5} {'po/jo':>5} {'nums':>4}"]
    for split in ("dev", "test", "all"):
        part = [r for r in rows if split in ("all", r["split"])]
        if not scored(part):
            continue
        for name in (baseline, system):
            s = score(part, name)
            short = f"{s.short_wer:6.1%}" if s.short_wer is not None else f"{'-':>6}"
            out.append(f"{split:5} {s.lines:>5} {name:12} {s.wer:6.1%} {short} {s.exact:>5} "
                       f"{s.flips:>5} {s.yes_no:>5} {s.numbers:>4}")
        b, w = better_worse(part, baseline, system)
        out.append(f"{'':5} {'':>5} {system} vs {baseline}: {b} lines better, {w} worse, "
                   f"sign test p = {sign_test(b, w):.3f}")
        out.append("")
    out.append("Quote the test split: tune prompts or settings on dev only.")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("lines", type=Path, help="TSV: id, group, split, said, one column per system")
    ap.add_argument("--baseline", required=True, help="column of the system to beat")
    ap.add_argument("--system", required=True, help="column of the system under test")
    a = ap.parse_args(argv)
    rows = read_lines(a.lines)
    for col in (a.baseline, a.system):
        if rows and col not in rows[0]:
            sys.exit(f"no column {col!r} in {a.lines}")
    print(report(rows, a.baseline, a.system))


if __name__ == "__main__":
    main()
