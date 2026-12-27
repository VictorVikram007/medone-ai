"""Single-column held-out ROC-AUC / recall chart (values from backend/ai/ml/reports/summary.json)."""
import json, pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
                     'pdf.fonttype': 42, 'font.size': 7.5})

REPORTS = pathlib.Path(__file__).resolve().parents[3] / 'backend' / 'ai' / 'ml' / 'reports' / 'summary.json'
s = json.loads(REPORTS.read_text())
order = [('heart', 'Heart'), ('lungs', 'Lung'), ('kidney', 'Kidney'), ('diabetes', 'Diabetes'), ('liver', 'Liver')]
auc = [s[k]['held_out']['roc_auc'] for k, _ in order]
rec = [s[k]['held_out']['recall'] for k, _ in order]

fig, ax = plt.subplots(figsize=(3.5, 1.32))
x = np.arange(len(order)); w = 0.36
ax.bar(x - w / 2, auc, w, color='#4D4D4D', edgecolor='black', lw=0.5, label='ROC-AUC')
ax.bar(x + w / 2, rec, w, color='#D0D0D0', edgecolor='black', lw=0.5, label='Recall')
ax.axhline(0.90, color='black', lw=0.7, ls='--', label='Recall target (0.90)')
for i, (a, r) in enumerate(zip(auc, rec)):
    ax.text(i - w / 2, a + 0.008, f'{a:.3f}', ha='center', va='bottom', fontsize=5.2)
    ax.text(i + w / 2, r + 0.008, f'{r:.3f}', ha='center', va='bottom', fontsize=5.2)
ax.set_xticks(x, [n for _, n in order])
ax.set_ylim(0.6, 1.07); ax.set_yticks([0.6, 0.7, 0.8, 0.9, 1.0]); ax.set_ylabel('Score')
ax.spines[['top', 'right']].set_visible(False)
ax.legend(ncol=3, frameon=False, loc='upper left', bbox_to_anchor=(0.0, 1.17), fontsize=6.8)
fig.tight_layout(pad=0.2)
fig.savefig('fig_screening_v2.png', dpi=600)
print('auc', [round(v, 3) for v in auc], 'recall', [round(v, 3) for v in rec])
