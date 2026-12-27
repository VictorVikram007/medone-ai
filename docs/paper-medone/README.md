# Medone paper (revised) — Overleaf upload

1. Overleaf → New Project → Upload Project → upload `medone_overleaf.zip`
   (or `main.tex`, `results.tex` and the two `fig_triage_*.png`).
2. Compiler: pdfLaTeX. Overleaf ships IEEEtran, algorithmicx and TikZ.
3. Every triage number is a macro in `results.tex`, generated from the raw runs:

   ```
   cd backend
   .venv/Scripts/python -m ai.eval.run_eval            # runs (resumable) + REPORT.md + figures
   .venv/Scripts/python -m ai.eval.make_results_tex    # -> docs/paper-medone/results.tex
   ```

   Needs a local Ollama with `qwen2.5:7b` and `llama3.1:8b`. Raw per-run output:
   `backend/ai/eval/results/raw.csv`; readable summary: `backend/ai/eval/results/REPORT.md`.
4. Screening numbers (Table on disease-risk models) come from
   `backend/ai/ml/reports/summary.json`.
