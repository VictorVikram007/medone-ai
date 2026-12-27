# Triage evaluation report

Dataset: `vignettes.draft.v1.csv` (64 vignettes). Labels marked `author-draft` have NOT been clinician-reviewed; do not publish results until they are.

## Ablation

| Mode | Accuracy [95% CI] | Under-triage [95% CI] | Over-triage | RED sensitivity | Weighted κ | Consistency | Mean Qs | Fallbacks |
|---|---|---|---|---|---|---|---|---|
| rules_only | 59.4% [46.9%–70.3%] | 10.9% [3.1%–18.8%] | 29.7% | 62.5% | 0.578 | – | 0.89 | 28 |

## rules_only

Confusion matrix (rows = expected, columns = engine):

| | BLUE | GREEN | YELLOW | RED |
|---|---|---|---|---|
| **BLUE** | 7 | 0 | 9 | 0 |
| **GREEN** | 0 | 5 | 9 | 0 |
| **YELLOW** | 1 | 0 | 16 | 1 |
| **RED** | 0 | 0 | 6 | 10 |

| Layer | n | Accuracy |
|---|---|---|
| L1 | 4 | 75.0% |
| L2 | 32 | 93.8% |
| fallback | 28 | 17.9% |

Under-triaged cases:

- R02: expected RED, got YELLOW (fallback)
- R08: expected RED, got YELLOW (fallback)
- R09: expected RED, got YELLOW (fallback)
- R13: expected RED, got YELLOW (fallback)
- R15: expected RED, got YELLOW (L2)
- R16: expected RED, got YELLOW (fallback)
- Y05: expected YELLOW, got BLUE (L2)
