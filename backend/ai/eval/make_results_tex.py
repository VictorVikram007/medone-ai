"""summary.json -> docs/paper-medone/results.tex (LaTeX number macros) + figures.

    cd backend && .venv/Scripts/python -m ai.eval.make_results_tex
"""
import json
import re
import shutil
from pathlib import Path

from ai import triage

HERE = Path(__file__).parent
PAPER = HERE.parents[2] / "docs" / "paper-medone"
CFG = {"rules_only": "Rules", "llm_only": "LlmOnly", "l1_l3": "LoneLthree", "l2_l3": "LtwoLthree", "full": "Full"}
MDL = {"qwen2.5:7b": "Q", "llama3.1:8b": "L", "-": ""}
METRIC = {"agreement": "Agree", "under_triage": "Under", "over_triage": "Over",
          "red_sensitivity": "RedSens", "consistency": "Cons"}


def pct(x):
    return f"{100 * x:.1f}"


def main():
    s = json.loads((HERE / "results" / "summary.json").read_text(encoding="utf-8"))
    out = {}
    lc = s["label_counts"]
    out.update(NVig=s["n_vignettes"], NRed=lc["RED"], NYellow=lc["YELLOW"], NGreen=lc["GREEN"],
               NBlue=lc["BLUE"], NRuns=s["runs"], EngineHash=s["engine_sha256_16"],
               NRedNoKw=s["strata_sizes"]["red_without_keyword"], NRedKw=s["strata_sizes"]["red_with_keyword"],
               NOutScope=s["strata_sizes"]["l2_out_of_scope"], NInScope=s["strata_sizes"]["l2_in_scope"],
               FeatureCount=len(re.findall(r'^\s+"(\w+)": \(', Path(triage.__file__).read_text(encoding="utf-8"), re.M)))
    for key, m in s["results"].items():
        c, mdl = key.split("|")
        p = CFG[c] + MDL[mdl]
        for k, name in METRIC.items():
            if m.get(k) is not None:
                out[p + name] = pct(m[k])
            if m.get(k + "_ci"):
                out[p + name + "Lo"], out[p + name + "Hi"] = pct(m[k + "_ci"][0]), pct(m[k + "_ci"][1])
        out[p + "Kappa"] = f"{m['kappa_qw']:.2f}"
        out[p + "Calls"] = f"{m['llm_calls_per_case']:.2f}"
        out[p + "Lat"] = f"{m['latency_s_per_case']:.1f}"
        out[p + "UnderN"] = m["under_count"]
        out[p + "RedMissN"] = len(m["red_missed"])
        for layer, share in m["layer_share"].items():
            out[p + "Layer" + {"L1": "One", "L2": "Two", "L3": "Three", "fallback": "Fb"}[layer]] = pct(share)
        for name, st in s["strata"][key].items():
            tag = "".join(w.capitalize() for w in name.split("_")).replace("L2", "Ltwo")
            out[p + tag + "Agree"] = pct(st["agreement"])
            out[p + tag + "Under"] = pct(st["under_triage"])
            if st["red_sensitivity"] is not None:
                out[p + tag + "RedSens"] = pct(st["red_sensitivity"])
    for model, t in s["mcnemar_full_vs_llm_only"].items():
        q = MDL[model]
        out[f"McUnderFixed{q}"] = t["under_triage"]["only_llm_only"]
        out[f"McUnderNew{q}"] = t["under_triage"]["only_full"]
        out[f"McUnderP{q}"] = f"{t['under_triage']['p']:.3f}"
        out[f"McAgreeGain{q}"] = t["agreement"]["only_full"]
        out[f"McAgreeLoss{q}"] = t["agreement"]["only_llm_only"]
        out[f"McAgreeP{q}"] = f"{t['agreement']['p']:.3f}"

    # Per-layer breakdown: cases grouped by the layer that decided them in `full`
    # (modal over runs), scored for full vs llm_only on the SAME cases.
    import csv
    from collections import Counter

    from ai.triage import RANK

    with open(HERE / "results" / "raw.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    from ai.eval.run_eval import load_vignettes

    exp = {v["id"]: v["expected"] for v in load_vignettes()}  # current reference, not the label stored at run time
    for model, q in (("qwen2.5:7b", "Q"), ("llama3.1:8b", "L")):
        layers = {}
        for r in rows:
            if r["config"] == "full" and r["model"] == model:
                layers.setdefault(r["id"], Counter())["L3" if r["layer"] == "fallback" else r["layer"]] += 1
        decided = {i: c.most_common(1)[0][0] for i, c in layers.items()}
        for cfg, tag in (("full", "Full"), ("llm_only", "Base")):
            m = s["results"][f"{cfg}|{model}"]["modal"]
            for layer, name in (("L1", "One"), ("L2", "Two"), ("L3", "Three")):
                ids = [i for i, d in decided.items() if d == layer]
                out[f"By{name}N"] = len(ids)
                out[f"By{name}{tag}{q}Acc"] = sum(m[i] == exp[i] for i in ids)
                out[f"By{name}{tag}{q}Under"] = sum(RANK[m[i]] < RANK[exp[i]] for i in ids)
                out[f"By{name}{tag}{q}Over"] = sum(RANK[m[i]] > RANK[exp[i]] for i in ids)
            out[f"{tag}{q}BlueCount"] = sum(v == "BLUE" for v in m.values())
        out[f"LlmQuestions{q}"] = f"{sum(int(r['questions']) for r in rows if r['config'] == 'llm_only' and r['model'] == model) / sum(1 for r in rows if r['config'] == 'llm_only' and r['model'] == model):.2f}"

    # Post-hoc "escalation-only L2": take the saved L1+L3 runs and raise each
    # answer to the level of a confident L2 leaf (L2 can never lower or conclude alone).
    from ai.eval.run_eval import load_vignettes, mcnemar_exact, metrics, qw_kappa
    from ai.triage import max_level

    vs = load_vignettes()
    vmap = {v["id"]: v for v in vs}
    leaves = {v["id"]: triage.run_trees(triage.extract_features(v["text"])) for v in vs}
    for model, q in (("qwen2.5:7b", "Q"), ("llama3.1:8b", "L")):
        esc = []
        for r in rows:
            if r["config"] == "l1_l3" and r["model"] == model:
                lvl, conf, _ = leaves[r["id"]]
                raise_ = lvl and conf >= triage.L2_CONFIDENCE and r["layer"] != "L1"
                esc.append({**r, "got": max_level(r["got"], lvl) if raise_ else r["got"]})
        m = metrics(esc, vmap)
        for k, name in METRIC.items():
            out[f"Esc{q}{name}"] = pct(m[k])
        out[f"Esc{q}UnderLo"], out[f"Esc{q}UnderHi"] = (pct(x) for x in m["under_triage_ci"])
        out[f"Esc{q}Kappa"] = f"{m['kappa_qw']:.2f}"
        base = s["results"][f"llm_only|{model}"]
        eu, bu = set(m["under_ids"]), set(base["under_ids"])
        out[f"EscUnderFixed{q}"], out[f"EscUnderNew{q}"] = len(bu - eu), len(eu - bu)
        out[f"EscUnderP{q}"] = f"{mcnemar_exact(len(bu - eu), len(eu - bu)):.3f}"

    # Draft labels (written with the vignettes) vs. the authors' consensus reference.
    pairs = [(v["draft_label"], v["expected"]) for v in vs]
    po = sum(a == b for a, b in pairs) / len(pairs)
    pe = sum(sum(a == l for a, _ in pairs) * sum(b == l for _, b in pairs) for l in RANK) / len(pairs) ** 2
    out.update(DraftAgree=pct(po), DraftKappa=f"{(po - pe) / (1 - pe):.2f}", DraftKappaW=f"{qw_kappa(pairs):.2f}",
               DraftChanged=sum(a != b for a, b in pairs),
               DraftMoreUrgent=sum(RANK[b] > RANK[a] for a, b in pairs))

    PAPER.mkdir(parents=True, exist_ok=True)
    lines = ["% Generated by backend/ai/eval/make_results_tex.py -- do not edit."]
    for k, v in sorted(out.items()):
        assert re.fullmatch(r"[A-Za-z]+", k), k
        lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    (PAPER / "results.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for fig in ("fig_triage_ablation.png", "fig_triage_confusion.png"):
        shutil.copy(HERE / "results" / fig, PAPER / fig)
    print(f"{len(out)} macros -> {PAPER / 'results.tex'}")


if __name__ == "__main__":
    main()
