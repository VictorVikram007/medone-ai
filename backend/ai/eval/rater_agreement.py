"""Second-rater check on the vignette reference labels.

    cd backend
    .venv/Scripts/python -m ai.eval.rater_agreement            # writes results/blind_sheet.csv
    # rater fills the empty `level` column (RED/YELLOW/GREEN/BLUE) without seeing vignettes.csv
    .venv/Scripts/python -m ai.eval.rater_agreement results/blind_sheet.csv   # kappa + disagreements
"""
import csv
import random
import sys
from pathlib import Path

from ai.eval.run_eval import HERE, load_vignettes, qw_kappa, wilson
from ai.triage import ADVICE, RANK

SHEET = HERE / "results" / "blind_sheet.csv"
KEY = HERE / "results" / "blind_key.csv"  # blind id -> vignette id; do not give to the rater


def write_sheet():
    vs = load_vignettes()
    random.Random(7).shuffle(vs)  # hide the RED/YELLOW/GREEN/BLUE ordering of the ids
    SHEET.parent.mkdir(exist_ok=True)
    with open(SHEET, "w", newline="", encoding="utf-8") as fh, open(KEY, "w", newline="", encoding="utf-8") as kh:
        w, k = csv.writer(fh), csv.writer(kh)
        w.writerow(["id", "text", "level"])
        k.writerow(["blind_id", "id"])
        for n, v in enumerate(vs, 1):
            w.writerow([f"V{n:03d}", v["text"], ""])
            k.writerow([f"V{n:03d}", v["id"]])
    print(f"wrote {SHEET}\nLevels to use:")
    for lvl in ("RED", "YELLOW", "GREEN", "BLUE"):
        print(f"  {lvl:6} = {ADVICE[lvl]}")


def score(path: str):
    by_id = {v["id"]: v for v in load_vignettes()}
    with open(KEY, encoding="utf-8") as fh:
        ref = {r["blind_id"]: by_id[r["id"]] for r in csv.DictReader(fh)}
    with open(path, encoding="utf-8") as fh:
        rated = {r["id"]: r["level"].strip().upper() for r in csv.DictReader(fh)}
    missing = [i for i in ref if rated.get(i) not in RANK]
    if missing:
        sys.exit(f"{len(missing)} rows without a valid level, e.g. {missing[:5]}")
    pairs = [(ref[i]["expected"], rated[i]) for i in ref]
    n, agree = len(pairs), sum(a == b for a, b in pairs)
    # Unweighted Cohen's kappa.
    po = agree / n
    pe = sum(sum(a == l for a, _ in pairs) * sum(b == l for _, b in pairs) for l in RANK) / n / n
    lo, hi = wilson(agree, n)
    print(f"agreement {agree}/{n} = {100 * po:.1f}% [95% CI {100 * lo:.1f}-{100 * hi:.1f}]")
    print(f"Cohen kappa {(po - pe) / (1 - pe):.3f}; quadratic-weighted kappa {qw_kappa(pairs):.3f}")
    print("\nDisagreements (resolve by discussion, then update vignettes.csv):")
    for i, v in ref.items():
        if v["expected"] != rated[i]:
            print(f"  {v['id']}: author {v['expected']} vs rater {rated[i]} — {v['text']}")


if __name__ == "__main__":
    score(sys.argv[1]) if len(sys.argv) > 1 else write_sheet()
