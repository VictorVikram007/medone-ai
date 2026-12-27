"""IEEE-ready system architecture figure (double-column, figure*).

Vector PDF with embedded TrueType fonts (IEEE PDF eXpress rejects Type-3),
greyscale-safe, Times to match the body text. Run:
    python make_fig_architecture.py   ->  fig_architecture.pdf / .png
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

W = 7.16                          # IEEE text width (in)
FS, FS_LBL, FS_SIDE = 9.5, 8, 9   # box text / arrow labels / layer names (pt)
INK, BAND, BOX, OUT = '#000000', '#EDEDED', '#FFFFFF', '#D4D4D4'

# vertical layout (in): band heights and gaps, top to bottom
M, PAD, GAP = 0.03, 0.08, 0.24
H_ROW = 0.50                      # ordinary box height
B_ROW = H_ROW + 2 * PAD           # ordinary band height
H_TRI, H_OUT = 0.62, 0.42
B_TRI = PAD + H_OUT + 0.36                  # triage band: output box, note
H = 2 * M + 4 * B_ROW + B_TRI + 4 * GAP

fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')

X0, X1 = 0.03, W - 0.03           # band edges
SIDE = 1.02                       # layer-name column
CX0, CX1 = X0 + SIDE, X1 - 0.08   # content area


def box(x, y, w, h, text, fc=BOX, lw=0.8, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.04',
                                fc=fc, ec=INK, lw=lw))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=FS,
            fontweight='bold' if bold else 'normal', linespacing=1.15)


def arrow(x0, y0, x1, y1, label=None, lx=0, ly=0, ha='center'):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=9,
                                 lw=0.8, color=INK, shrinkA=0, shrinkB=0))
    if label:
        ax.text((x0 + x1) / 2 + lx, (y0 + y1) / 2 + ly, label, ha=ha, va='center',
                fontsize=FS_LBL, style='italic')


def band(top, h, name):
    ax.add_patch(FancyBboxPatch((X0, top - h), X1 - X0, h, boxstyle='square,pad=0', fc=BAND, ec='none'))
    ax.text(X0 + 0.07, top - h / 2, name, ha='left', va='center', fontsize=FS_SIDE,
            fontweight='bold', linespacing=1.1)
    return top - h


def row(y, labels, gap=0.10):
    """Equal-width boxes across the content area; returns (centres, width)."""
    n = len(labels)
    w = (CX1 - CX0 - gap * (n - 1)) / n
    for i, t in enumerate(labels):
        box(CX0 + i * (w + gap), y, w, H_ROW, t)
    return [CX0 + i * (w + gap) + w / 2 for i in range(n)], w


mid = (CX0 + CX1) / 2
top = H - M

# 1. presentation
b1 = band(top, B_ROW, 'Presentation\nlayer')
row(b1 + PAD, ['Patient app', 'Doctor console', 'Pharmacy console', 'Admin console'])

# 2. interaction
b2 = band(b1 - GAP, B_ROW, 'Interaction\nlayer')
xs2, w2 = row(b2 + PAD, ['Voice / text\nsymptom intake', 'Symptom extraction\n(structured assessment)',
                         'Context-aware\nfollow-up questions'], gap=0.34)
for a, b in zip(xs2, xs2[1:]):
    arrow(a + w2 / 2 + 0.04, b2 + PAD + H_ROW / 2, b - w2 / 2 - 0.04, b2 + PAD + H_ROW / 2)
arrow(mid, b1, mid, b2 + B_ROW)

# 3. three-layer triage engine
b3 = band(b2 - GAP, B_TRI, 'Clinical\nreasoning layer\n(three-layer\ntriage engine)')
oy = b3 + B_TRI - PAD - H_OUT
ox, ow = CX0 + 0.20, CX1 - CX0 - 0.40
box(ox, oy, ow, H_OUT, 'Urgency level  RED / YELLOW / GREEN / BLUE  +  explanation trace',
    fc=OUT, bold=True)
arrow(xs2[1], b2 + PAD, xs2[1], oy + H_OUT)           # assessment into the engine
ax.text(mid, b3 + 0.15, 'Monotone level floor: a later layer may raise, never lower, the urgency level',
        ha='center', va='center', fontsize=FS_LBL, style='italic')

# 4. care delivery
b4 = band(b3 - GAP, B_ROW, 'Care-delivery\nlayer')
row(b4 + PAD, ['Doctor matching\nand booking', 'Video\nteleconsultation', 'Pharmacy stock\nverification'],
    gap=0.30)
arrow(mid, b3, mid, b4 + B_ROW)

# 5. data and services
b5 = band(b4 - GAP, B_ROW, 'Data and\nservices layer')
row(b5 + PAD, ['Clinical knowledge\nbase (rules, trees)', 'Health record /\nprescription store',
               'Explanation\ngenerator', 'REST API gateway\n(role-based access)'])
arrow(mid, b4, mid, b5 + B_ROW)

for ext in ('pdf', 'png'):
    fig.savefig(f'fig_architecture.{ext}', dpi=600)
print('wrote fig_architecture.pdf / .png', round(W, 2), 'x', round(H, 2), 'in')
