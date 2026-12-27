"""Single-column block diagram of the three-layer triage engine (matches backend/ai/triage.py)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
                     'pdf.fonttype': 42})
W, H = 3.5, 4.25
BOTTOM = 0.24                        # nothing is drawn below this
fig = plt.figure(figsize=(W, H - BOTTOM)); ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W); ax.set_ylim(BOTTOM, H); ax.axis('off')
INK, GREY, DARK = '#000000', '#EDEDED', '#D0D0D0'
FS, FSL = 7.0, 6.3


def box(x, y, w, h, title, sub='', fc='#FFFFFF', lw=0.7):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.03', fc=fc, ec=INK, lw=lw))
    if sub:
        ax.text(x + w / 2, y + h * 0.68, title, ha='center', va='center', fontsize=FS, fontweight='bold')
        ax.text(x + w / 2, y + h * 0.30, sub, ha='center', va='center', fontsize=FSL, linespacing=1.05)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha='center', va='center', fontsize=FS, fontweight='bold')


def arrow(pts, label=None, lx=0.0, ly=0.0, ha='left'):
    for (x0, y0), (x1, y1) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x0, x1], [y0, y1], color=INK, lw=0.6)
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=6, lw=0.6,
                                 color=INK, shrinkA=0, shrinkB=0))
    if label:
        ax.text(x0 + lx, y0 + ly, label, ha=ha, va='center', fontsize=FSL, style='italic')


MX, MW = 0.30, 2.00                  # main column
cx = MX + MW / 2
RX, RW = 2.78, 0.66                  # exits on the right
y = H - 0.05

h = 0.28; y -= h; box(MX, y, MW, h, 'Patient message (+ follow-up answers)', fc=GREY); y_in = y
h = 0.44; y -= 0.20 + h; y1 = y; box(MX, y1, MW, h, 'Layer 1: red-flag rules', '8 versioned phrase rules on the\nfull accumulated text', lw=1.2)
arrow([(cx, y_in), (cx, y1 + h)])
box(RX, y1 + 0.07, RW, 0.30, 'RED', fc=DARK)
arrow([(MX + MW, y1 + 0.22), (RX, y1 + 0.22)], 'match', lx=0.06, ly=0.08)
h1 = h
h = 0.40; y -= 0.22 + h; y2 = y; box(MX, y2, MW, h, 'Feature extraction', 'age, temperature, duration, 26 symptom\nflags with negation handling')
arrow([(cx, y1), (cx, y2 + h)], 'no match', lx=0.05, ly=-0.11)
h2 = h
h = 0.44; y -= 0.20 + h; y3 = y; box(MX, y3, MW, h, 'Layer 2: decision trees', 'fever, cough/cold, headache, abdominal\npain, diarrhoea/vomiting')
arrow([(cx, y2), (cx, y3 + h)])
box(RX, y3 + 0.07, RW, 0.30, 'Level', fc=DARK)
arrow([(MX + MW, y3 + 0.22), (RX, y3 + 0.22)], 'conf. ≥ 0.8', lx=0.03, ly=0.08)
h3 = h
h = 0.46; y -= 0.30 + h; y4 = y; box(MX, y4, MW, h, 'Layer 3: constrained LLM', '4-level JSON output, ≤ 5 questions,\none retry, then YELLOW fallback')
arrow([(cx, y3), (cx, y4 + h)], 'unresolved (level becomes floor)', lx=0.05, ly=-0.15)
h4 = h
# follow-up loop: L3 left edge -> patient message left edge
LX = 0.12
arrow([(MX, y4 + h4 / 2), (LX, y4 + h4 / 2), (LX, y_in + 0.14), (MX, y_in + 0.14)])
ax.text(LX - 0.06, (y4 + y_in) / 2, 'follow-up question', ha='center', va='center', fontsize=FSL,
        style='italic', rotation=90)
h = 0.30; y -= 0.20 + h; y5 = y; box(MX, y5, MW, h, 'Floor: final = max(proposed, floor)', fc=GREY)
arrow([(cx, y4), (cx, y5 + h)])
h = 0.30; y -= 0.18 + h; y6 = y; box(MX, y6, MW, h, 'Urgency level + explanation trace', fc=DARK)
arrow([(cx, y5), (cx, y6 + h)])
fig.savefig('fig_engine.png', dpi=600)
print('bottom margin', round(y, 2))
