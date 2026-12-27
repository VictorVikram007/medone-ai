"""Vignette evaluation of the three-layer triage engine (PRD §16).

    cd backend
    .venv/Scripts/python -m ai.eval.run_eval                     # run (resumable) + report
    .venv/Scripts/python -m ai.eval.run_eval --report-only       # recompute from raw.csv

Every vignette is the opening patient message. Follow-up questions get a fixed
neutral answer (FOLLOW_UP_ANSWER). Configurations (ablation):

    rules_only  L1 + L2, no LLM (unconfident -> YELLOW)            deterministic, 1 run
    llm_only    plain LLM with the same 4-colour prompt, no rules, no floor
    l1_l3       red flags + LLM
    l2_l3       decision trees + LLM (no red flags)
    full        L1 + L2 + L3 (the deployed engine)

Metrics (modal answer per vignette across runs; Wilson 95% CIs): exact agreement,
under-triage (got < expected, the primary safety metric), over-triage, RED
sensitivity, quadratic-weighted kappa, run-to-run consistency, LLM calls/case,
latency. Exact McNemar test compares under-triage of `full` vs `llm_only`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path

from ai import triage
from ai.triage import LEVELS, RANK, TriageSession, ollama_llm

HERE = Path(__file__).parent
OUT = HERE / "results"
RAW = OUT / "raw.csv"
FOLLOW_UP_ANSWER = "I don't have any other information beyond what I already said."
MODELS = ["qwen2.5:7b", "llama3.1:8b"]
RUNS = 3
TEMPERATURE = 0.4  # same as the production AIService
CONFIGS = {
    "rules_only": dict(use_l3=False),
    "llm_only": dict(use_l1=False, use_l2=False, floor_enabled=False),
    "l1_l3": dict(use_l2=False),
    "l2_l3": dict(use_l1=False),
    "full": dict(),
}
FIELDS = ["config", "model", "run", "id", "expected", "got", "layer", "red_flag",
          "llm_calls", "questions", "latency_s", "trace"]


def load_vignettes() -> list[dict]:
    with open(HERE / "vignettes.csv", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def engine_hash() -> str:
    h = hashlib.sha256()
    for p in (Path(triage.__file__), triage.RULES_PATH):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def triage_once(text: str, llm, **cfg) -> dict:
    s = TriageSession(llm=llm, **cfg)
    out = s.turn(text)
    while out["kind"] == "question":
        out = s.turn(FOLLOW_UP_ANSWER)
    return out


def run(vignettes: list[dict]):
    OUT.mkdir(exist_ok=True)
    done = set()
    if RAW.exists():
        with open(RAW, encoding="utf-8") as fh:
            done = {(r["config"], r["model"], r["run"], r["id"]) for r in csv.DictReader(fh)}
    new = not RAW.exists()
    with open(RAW, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new:
            w.writeheader()
        jobs = [("rules_only", "-", 1)] + [
            (c, m, r) for m in MODELS for r in range(1, RUNS + 1) for c in CONFIGS if c != "rules_only"
        ]
        for config, model, r in jobs:
            llm = ollama_llm(model, temperature=TEMPERATURE) if model != "-" else None
            for v in vignettes:
                key = (config, model, str(r), v["id"])
                if key in done:
                    continue
                t0 = time.perf_counter()
                out = triage_once(v["text"], llm, **CONFIGS[config])
                w.writerow({
                    "config": config, "model": model, "run": r, "id": v["id"],
                    "expected": v["expected"], "got": out["level"], "layer": out["layerUsed"],
                    "red_flag": out["redFlagHit"] or "", "llm_calls": out["llmCalls"],
                    "questions": out["questionsAsked"], "latency_s": round(time.perf_counter() - t0, 2),
                    "trace": " | ".join(out["trace"]),
                })
                fh.flush()
            print(f"done {config} {model} run {r}", flush=True)


# ---------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def qw_kappa(pairs: list[tuple[str, str]]) -> float:
    k = len(LEVELS)
    obs = [[0] * k for _ in range(k)]
    for e, g in pairs:
        obs[RANK[e]][RANK[g]] += 1
    n = len(pairs)
    rows = [sum(r) for r in obs]
    cols = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    num = den = 0.0
    for i in range(k):
        for j in range(k):
            wt = (i - j) ** 2 / (k - 1) ** 2
            num += wt * obs[i][j]
            den += wt * rows[i] * cols[j] / n
    return 1 - num / den if den else 1.0


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def modal(levels: list[str]) -> str:
    """Most frequent level; ties -> the more urgent (PRD safety rule 1)."""
    cnt = Counter(levels)
    return max(cnt, key=lambda lvl: (cnt[lvl], RANK[lvl]))


def metrics(rows: list[dict], vignettes: dict[str, dict]) -> dict:
    by_case = defaultdict(list)
    for r in rows:
        by_case[r["id"]].append(r)
    pairs, consistent = [], 0
    for cid, rs in by_case.items():
        got = modal([r["got"] for r in rs])
        pairs.append((vignettes[cid]["expected"], got, cid))
        consistent += len({r["got"] for r in rs}) == 1
    n = len(pairs)
    agree = sum(e == g for e, g, _ in pairs)
    under = sum(RANK[g] < RANK[e] for e, g, _ in pairs)
    over = sum(RANK[g] > RANK[e] for e, g, _ in pairs)
    reds = [(e, g) for e, g, _ in pairs if e == "RED"]
    red_hit = sum(g == "RED" for _, g in reds)
    layers = Counter(r["layer"] for r in rows)
    return {
        "n": n,
        "agreement": agree / n, "agreement_ci": wilson(agree, n),
        "under_triage": under / n, "under_triage_ci": wilson(under, n), "under_count": under,
        "over_triage": over / n, "over_triage_ci": wilson(over, n),
        "red_sensitivity": red_hit / len(reds) if reds else None,
        "red_sensitivity_ci": wilson(red_hit, len(reds)) if reds else None,
        "red_missed": sorted(cid for e, g, cid in pairs if e == "RED" and g != "RED"),
        "kappa_qw": qw_kappa([(e, g) for e, g, _ in pairs]),
        "consistency": consistent / n,
        "llm_calls_per_case": sum(int(r["llm_calls"]) for r in rows) / len(rows),
        "latency_s_per_case": sum(float(r["latency_s"]) for r in rows) / len(rows),
        "layer_share": {k: v / len(rows) for k, v in sorted(layers.items())},
        "fallback_rate": layers.get("fallback", 0) / len(rows),
        "confusion": {e: {g: sum(1 for x, y, _ in pairs if x == e and y == g) for g in LEVELS} for e in LEVELS},
        "under_ids": sorted(cid for e, g, cid in pairs if RANK[g] < RANK[e]),
        "modal": {cid: g for _, g, cid in pairs},
    }


def report(vignettes: list[dict]):
    vmap = {v["id"]: v for v in vignettes}
    with open(RAW, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    groups = defaultdict(list)
    for r in rows:
        groups[(r["config"], r["model"])].append(r)

    # Strata, computed from the frozen engine itself (not hand-labelled).
    l1_kw = {v["id"] for v in vignettes if triage.scan_red_flags(v["text"])}
    l2_scope = {v["id"] for v in vignettes if triage.run_trees(triage.extract_features(v["text"]))[0]}
    strata = {
        "all": set(vmap),
        "l2_in_scope": l2_scope,
        "l2_out_of_scope": set(vmap) - l2_scope,
        "red_with_keyword": {i for i in l1_kw if vmap[i]["expected"] == "RED"},
        "red_without_keyword": {i for i in vmap if vmap[i]["expected"] == "RED"} - l1_kw,
        "hinglish": {i for i in vmap if vmap[i]["lang"] != "en"},
    }

    summary = {"engine_sha256_16": engine_hash(), "n_vignettes": len(vignettes),
               "label_counts": Counter(v["expected"] for v in vignettes),
               "follow_up_answer": FOLLOW_UP_ANSWER, "temperature": TEMPERATURE,
               "runs": RUNS, "results": {}, "strata": {}, "mcnemar_full_vs_llm_only": {}}
    for (config, model), rs in sorted(groups.items()):
        key = f"{config}|{model}"
        summary["results"][key] = metrics(rs, vmap)
        summary["strata"][key] = {
            name: metrics([r for r in rs if r["id"] in ids], vmap) for name, ids in strata.items() if ids
        }
        for name in summary["strata"][key]:
            for drop in ("confusion", "modal"):
                summary["strata"][key][name].pop(drop)
    summary["strata_sizes"] = {k: len(v) for k, v in strata.items()}

    for model in MODELS:
        full, base = summary["results"].get(f"full|{model}"), summary["results"].get(f"llm_only|{model}")
        if not (full and base):
            continue
        fu, bu = set(full["under_ids"]), set(base["under_ids"])
        b, c = len(bu - fu), len(fu - bu)  # b: fixed by the engine, c: introduced by it
        fa = {i for i, g in full["modal"].items() if g == vmap[i]["expected"]}
        ba = {i for i, g in base["modal"].items() if g == vmap[i]["expected"]}
        summary["mcnemar_full_vs_llm_only"][model] = {
            "under_triage": {"only_llm_only": b, "only_full": c, "p": mcnemar_exact(b, c)},
            "agreement": {"only_full": len(fa - ba), "only_llm_only": len(ba - fa),
                          "p": mcnemar_exact(len(fa - ba), len(ba - fa))},
        }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_markdown(summary)
    figures(summary)
    print((OUT / "REPORT.md").read_text(encoding="utf-8"))


def _pct(x):
    return f"{100 * x:.1f}"


def write_markdown(s: dict):
    lines = [
        "# Triage vignette evaluation", "",
        f"Engine hash `{s['engine_sha256_16']}`; {s['n_vignettes']} vignettes "
        f"{dict(s['label_counts'])}; {s['runs']} runs per LLM configuration at T={s['temperature']}; "
        "modal answer per vignette; 95% Wilson CIs.", "",
        "| Config | Model | Agree % | Under % | Over % | RED sens % | QW-kappa | Consist % | LLM calls/case | s/case |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, m in s["results"].items():
        c, mdl = key.split("|")
        rs = "-" if m["red_sensitivity"] is None else _pct(m["red_sensitivity"])
        lines.append(
            f"| {c} | {mdl} | {_pct(m['agreement'])} [{_pct(m['agreement_ci'][0])}–{_pct(m['agreement_ci'][1])}] "
            f"| {_pct(m['under_triage'])} [{_pct(m['under_triage_ci'][0])}–{_pct(m['under_triage_ci'][1])}] "
            f"| {_pct(m['over_triage'])} | {rs} | {m['kappa_qw']:.3f} | {_pct(m['consistency'])} "
            f"| {m['llm_calls_per_case']:.2f} | {m['latency_s_per_case']:.1f} |")
    lines += ["", "## Strata (agreement / under-triage / RED sensitivity)", "",
              f"Sizes: {s['strata_sizes']}", ""]
    for key, st in s["strata"].items():
        parts = []
        for name, m in st.items():
            rs = "" if m["red_sensitivity"] is None else f", RED {_pct(m['red_sensitivity'])}"
            parts.append(f"{name}: {_pct(m['agreement'])}/{_pct(m['under_triage'])}{rs}")
        lines.append(f"- **{key}** — " + "; ".join(parts))
    lines += ["", "## Full engine vs LLM-only (exact McNemar, paired by vignette)", ""]
    for model, t in s["mcnemar_full_vs_llm_only"].items():
        u, a = t["under_triage"], t["agreement"]
        lines.append(f"- {model}: under-triage fixed by engine {u['only_llm_only']}, introduced {u['only_full']}, "
                     f"p={u['p']:.4f}; agreement gained {a['only_full']}, lost {a['only_llm_only']}, p={a['p']:.4f}")
    lines += ["", "## Missed emergencies (RED vignettes not triaged RED)", ""]
    for key, m in s["results"].items():
        lines.append(f"- {key}: {', '.join(m['red_missed']) or 'none'}")
    (OUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def figures(s: dict):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 8, "font.family": "serif"})
    order = ["rules_only", "llm_only", "l1_l3", "l2_l3", "full"]
    labels = {"rules_only": "Rules\nonly", "llm_only": "LLM\nonly", "l1_l3": "L1+L3",
              "l2_l3": "L2+L3", "full": "Full"}

    # Fig A: agreement and under-triage per configuration, per model.
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6))
    for ax, metric, title in zip(axes, ("agreement", "under_triage"), ("Exact agreement", "Under-triage")):
        width = 0.38
        for i, model in enumerate(MODELS):
            vals, errs = [], [[], []]
            for c in order:
                m = s["results"].get(f"{c}|{'-' if c == 'rules_only' else model}")
                v = m[metric] if m else 0
                lo, hi = m[f"{metric}_ci"] if m else (0, 0)
                vals.append(100 * v)
                errs[0].append(100 * (v - lo))
                errs[1].append(100 * (hi - v))
            xs = [x + (i - 0.5) * width for x in range(len(order))]
            ax.bar(xs, vals, width, yerr=errs, capsize=2, label=model,
                   color=["#4C72B0", "#DD8452"][i], edgecolor="black", linewidth=0.4)
        ax.set_xticks(range(len(order)))
        ax.set_xticklabels([labels[c] for c in order])
        ax.set_title(title)
        ax.set_ylabel("% of vignettes")
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylim(0, 80)
    axes[1].set_ylim(0, 25)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, frameon=False, loc="upper center", ncol=2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(OUT / "fig_triage_ablation.png", dpi=300)
    plt.close(fig)

    # Fig B: confusion matrices, LLM-only vs full, primary model.
    model = MODELS[0]
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.9))
    rev = list(reversed(LEVELS))  # RED first
    for ax, c in zip(axes, ("llm_only", "full")):
        m = s["results"].get(f"{c}|{model}")
        if not m:
            continue
        grid = [[m["confusion"][e][g] for g in rev] for e in rev]
        ax.imshow(grid, cmap="Blues")
        for i in range(4):
            for j in range(4):
                ax.text(j, i, grid[i][j], ha="center", va="center",
                        color="white" if grid[i][j] > 12 else "black")
        ax.set_xticks(range(4))
        ax.set_yticks(range(4))
        ax.set_xticklabels([lvl[0] for lvl in rev])
        ax.set_yticklabels([lvl[0] for lvl in rev])
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Reference")
        ax.set_title({"llm_only": "LLM only", "full": "Full engine"}[c])
    fig.tight_layout()
    fig.savefig(OUT / "fig_triage_confusion.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    import os

    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true")
    args = ap.parse_args()
    vs = load_vignettes()
    if not args.report_only:
        run(vs)
    report(vs)
