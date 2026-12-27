"""Single-column (3.5 in) IEEE architecture figure for the AISIGH-SD camera-ready.

Vector PDF with embedded TrueType Times (PDF eXpress rejects Type-3), greyscale-safe.
Run: py -3.10 make_fig_architecture.py  ->  fig_architecture.pdf / .png
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams.update({
    'font.family': 'serif',
    'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
    'pdf.fonttype': 42, 'ps.fonttype': 42,
})

W = 3.5                       # IEEE column width (in)
FS, FS_HEAD = 7.2, 7.2        # box text / layer headings (pt)
INK, BAND, BOX, OUT = '#000000', '#EDEDED', '#FFFFFF', '#D4D4D4'
X0, X1 = 0.02, W - 0.02
PADX, HEAD, BOXH, GAP = 0.06, 0.14, 0.28, 0.09
BAND_H = HEAD + BOXH + 0.05
H = 5 * BAND_H + 4 * GAP + 0.04

fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')


def box(x, y, w, h, text, fc=BOX, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.025',
                                fc=fc, ec=INK, lw=0.6))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=FS,
            fontweight='bold' if bold else 'normal', linespacing=1.05)


def arrow(x0, y0, x1, y1):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=6,
                                 lw=0.6, color=INK, shrinkA=0, shrinkB=0))


def band(top, title):
    """Grey band with its layer name as a heading; returns (bottom, box_y)."""
    bottom = top - BAND_H
    ax.add_patch(FancyBboxPatch((X0, bottom), X1 - X0, BAND_H, boxstyle='square,pad=0', fc=BAND, ec='none'))
    ax.text(X0 + PADX, top - 0.075, title, ha='left', va='center', fontsize=FS_HEAD, fontweight='bold')
    return bottom, bottom + 0.04


def row(y, labels, gap=0.05, fcs=None):
    n = len(labels)
    w = (X1 - X0 - 2 * PADX - gap * (n - 1)) / n
    xs = []
    for i, t in enumerate(labels):
        x = X0 + PADX + i * (w + gap)
        box(x, y, w, BOXH, t, fc=(fcs or [BOX] * n)[i], bold=bool(fcs and fcs[i] == OUT))
        xs.append((x, x + w))
    return xs


mid = W / 2
top = H - 0.02

b, y = band(top, 'Presentation layer')
row(y, ['Patient\napp', 'Doctor\nconsole', 'Pharmacy\nconsole', 'Admin\nconsole'])
prev = b

b, y = band(prev - GAP, 'Interaction layer (text / voice)')
xs = row(y, ['Symptom\nintake', 'Structured\nassessment', 'Context-aware\nfollow-up'], gap=0.16)
for (_, r), (l, _) in zip(xs, xs[1:]):
    arrow(r + 0.015, y + BOXH / 2, l - 0.015, y + BOXH / 2)
arrow(mid, prev, mid, b + BAND_H)
prev = b

b, y = band(prev - GAP, 'Clinical reasoning layer')
row(y, ['Three-layer triage: urgency\nlevel + explanation trace', 'Disease-risk screening\n(5 calibrated models)'],
    gap=0.08, fcs=[OUT, BOX])
arrow(mid, prev, mid, b + BAND_H)
prev = b

b, y = band(prev - GAP, 'Care-delivery layer')
row(y, ['Doctor matching\nand booking', 'Video\nteleconsultation', 'Pharmacy stock\nverification'])
arrow(mid, prev, mid, b + BAND_H)
prev = b

b, y = band(prev - GAP, 'Data and services layer')
row(y, ['Clinical rule\nbase', 'Health records,\nprescriptions', 'REST API\n(role-based access)'])
arrow(mid, prev, mid, b + BAND_H)

for ext in ('pdf', 'png'):
    fig.savefig(f'fig_architecture.{ext}', dpi=600)
print(f'wrote fig_architecture.pdf / .png  {W} x {H:.2f} in')
