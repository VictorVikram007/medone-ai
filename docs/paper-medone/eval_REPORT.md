# Triage vignette evaluation

Engine hash `860b3de99a5ccafa`; 106 vignettes {'RED': 37, 'YELLOW': 26, 'BLUE': 22, 'GREEN': 21}; 3 runs per LLM configuration at T=0.4; modal answer per vignette; 95% Wilson CIs.

| Config | Model | Agree % | Under % | Over % | RED sens % | QW-kappa | Consist % | LLM calls/case | s/case |
|---|---|---|---|---|---|---|---|---|---|
| full | llama3.1:8b | 54.7 [45.2–63.9] | 12.3 [7.3–19.9] | 33.0 | 81.1 | 0.718 | 90.6 | 0.99 | 6.4 |
| full | qwen2.5:7b | 55.7 [46.2–64.8] | 14.2 [8.8–22.0] | 30.2 | 75.7 | 0.688 | 97.2 | 0.51 | 2.8 |
| l1_l3 | llama3.1:8b | 53.8 [44.3–63.0] | 5.7 [2.6–11.8] | 40.6 | 91.9 | 0.682 | 87.7 | 1.73 | 11.5 |
| l1_l3 | qwen2.5:7b | 53.8 [44.3–63.0] | 5.7 [2.6–11.8] | 40.6 | 83.8 | 0.679 | 92.5 | 0.88 | 4.6 |
| l2_l3 | llama3.1:8b | 58.5 [49.0–67.4] | 13.2 [8.0–21.0] | 28.3 | 78.4 | 0.744 | 94.3 | 1.16 | 7.6 |
| l2_l3 | qwen2.5:7b | 58.5 [49.0–67.4] | 15.1 [9.5–23.1] | 26.4 | 73.0 | 0.738 | 98.1 | 0.59 | 3.2 |
| llm_only | llama3.1:8b | 52.8 [43.4–62.1] | 9.4 [5.2–16.5] | 37.7 | 83.8 | 0.747 | 86.8 | 1.96 | 13.3 |
| llm_only | qwen2.5:7b | 54.7 [45.2–63.9] | 7.5 [3.9–14.2] | 37.7 | 81.1 | 0.762 | 85.8 | 1.00 | 5.4 |
| rules_only | - | 46.2 [37.0–55.7] | 25.5 [18.1–34.5] | 28.3 | 40.5 | 0.405 | 100.0 | 0.00 | 0.0 |

## Strata (agreement / under-triage / RED sensitivity)

Sizes: {'all': 106, 'l2_in_scope': 53, 'l2_out_of_scope': 53, 'red_with_keyword': 9, 'red_without_keyword': 28, 'hinglish': 4}

- **full|llama3.1:8b** — all: 54.7/12.3, RED 81.1; l2_in_scope: 56.6/22.6, RED 58.8; l2_out_of_scope: 52.8/1.9, RED 100.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 75.0/25.0, RED 75.0; hinglish: 50.0/0.0, RED 100.0
- **full|qwen2.5:7b** — all: 55.7/14.2, RED 75.7; l2_in_scope: 58.5/22.6, RED 58.8; l2_out_of_scope: 52.8/5.7, RED 90.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 67.9/32.1, RED 67.9; hinglish: 75.0/0.0, RED 100.0
- **l1_l3|llama3.1:8b** — all: 53.8/5.7, RED 91.9; l2_in_scope: 50.9/7.5, RED 88.2; l2_out_of_scope: 56.6/3.8, RED 95.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 89.3/10.7, RED 89.3; hinglish: 75.0/0.0, RED 100.0
- **l1_l3|qwen2.5:7b** — all: 53.8/5.7, RED 83.8; l2_in_scope: 50.9/5.7, RED 82.4; l2_out_of_scope: 56.6/5.7, RED 85.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 78.6/21.4, RED 78.6; hinglish: 75.0/0.0, RED 100.0
- **l2_l3|llama3.1:8b** — all: 58.5/13.2, RED 78.4; l2_in_scope: 58.5/26.4, RED 52.9; l2_out_of_scope: 58.5/0.0, RED 100.0; red_with_keyword: 88.9/11.1, RED 88.9; red_without_keyword: 75.0/25.0, RED 75.0; hinglish: 50.0/0.0, RED 100.0
- **l2_l3|qwen2.5:7b** — all: 58.5/15.1, RED 73.0; l2_in_scope: 60.4/26.4, RED 52.9; l2_out_of_scope: 56.6/3.8, RED 90.0; red_with_keyword: 88.9/11.1, RED 88.9; red_without_keyword: 67.9/32.1, RED 67.9; hinglish: 75.0/0.0, RED 100.0
- **llm_only|llama3.1:8b** — all: 52.8/9.4, RED 83.8; l2_in_scope: 52.8/9.4, RED 82.4; l2_out_of_scope: 52.8/9.4, RED 85.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 78.6/21.4, RED 78.6; hinglish: 75.0/0.0, RED 100.0
- **llm_only|qwen2.5:7b** — all: 54.7/7.5, RED 81.1; l2_in_scope: 52.8/7.5, RED 82.4; l2_out_of_scope: 56.6/7.5, RED 80.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 75.0/25.0, RED 75.0; hinglish: 50.0/25.0, RED 0.0
- **rules_only|-** — all: 46.2/25.5, RED 40.5; l2_in_scope: 60.4/26.4, RED 47.1; l2_out_of_scope: 32.1/24.5, RED 35.0; red_with_keyword: 100.0/0.0, RED 100.0; red_without_keyword: 21.4/78.6, RED 21.4; hinglish: 50.0/25.0, RED 0.0

## Full engine vs LLM-only (exact McNemar, paired by vignette)

- qwen2.5:7b: under-triage fixed by engine 4, introduced 11, p=0.1185; agreement gained 16, lost 15, p=1.0000
- llama3.1:8b: under-triage fixed by engine 4, introduced 7, p=0.5488; agreement gained 14, lost 12, p=0.8450

## Missed emergencies (RED vignettes not triaged RED)

- full|llama3.1:8b: R17, R24, Y01, Y02, Y09, Y21, Y25
- full|qwen2.5:7b: R17, R24, Y01, Y02, Y09, Y15, Y21, Y24, Y25
- l1_l3|llama3.1:8b: Y01, Y15, Y25
- l1_l3|qwen2.5:7b: R15, Y01, Y15, Y16, Y24, Y25
- l2_l3|llama3.1:8b: R07, R17, R24, Y01, Y02, Y09, Y21, Y25
- l2_l3|qwen2.5:7b: R07, R17, R24, Y01, Y02, Y09, Y15, Y21, Y24, Y25
- llm_only|llama3.1:8b: Y01, Y15, Y16, Y19, Y21, Y25
- llm_only|qwen2.5:7b: R15, R28, Y01, Y15, Y16, Y24, Y25
- rules_only|-: R02, R04, R06, R08, R09, R12, R13, R17, R20, R24, R25, R28, Y01, Y02, Y09, Y15, Y16, Y18, Y19, Y21, Y24, Y25
