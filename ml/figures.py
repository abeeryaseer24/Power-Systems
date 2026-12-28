"""Network map and demand-forecast figures for docs/portfolio.md, and the drawing helpers the other figure scripts use, written as SVG from the committed result files (no plotting library).

Usage:  ml/.venv/Scripts/python ml/figures.py     -> docs/figures/fig*.svg
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).parent.parent
OUT = ROOT / 'docs' / 'figures'
OUT.mkdir(parents=True, exist_ok=True)
FONT = "font-family='Georgia, serif'"
INK, MUTE, GRID = '#1b1b1b', '#6b6b6b', '#e2e2e2'
C = {'ours': '#c8611b', 'neso': '#2f6f8f', 'base': '#8a8a8a', 'trees': '#2f6f8f', 'dc': '#8a8a8a', 'ridge': '#a3b8c2', 'bb': '#d6c6a8', 'out': '#1b1b1b'}


def load(p):
    return json.loads((ROOT / p).read_text(encoding='utf8'))


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=11, anchor='start', color=INK, weight='normal', rotate=None):
        tr = f" transform='rotate({rotate} {x} {y})'" if rotate else ''
        s = str(s).replace('&', '&amp;').replace('<', '&lt;')
        self.add(f"<text x='{x:.1f}' y='{y:.1f}' font-size='{size}' text-anchor='{anchor}' fill='{color}' font-weight='{weight}' {FONT}{tr}>{s}</text>")

    def line(self, x1, y1, x2, y2, color=GRID, w=1, dash=None):
        d = f" stroke-dasharray='{dash}'" if dash else ''
        self.add(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{color}' stroke-width='{w}'{d}/>")

    def poly(self, pts, color, w=1.6, dash=None, fill='none', opacity=1):
        d = f" stroke-dasharray='{dash}'" if dash else ''
        p = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
        tag = 'polygon' if fill != 'none' else 'polyline'
        stroke = 'none' if fill != 'none' else color
        self.add(f"<{tag} points='{p}' fill='{fill}' stroke='{stroke}' stroke-width='{w}' opacity='{opacity}'{d} stroke-linejoin='round'/>")

    def rect(self, x, y, w, h, color, opacity=1):
        self.add(f"<rect x='{x:.1f}' y='{y:.1f}' width='{max(0, w):.1f}' height='{max(0, h):.1f}' fill='{color}' opacity='{opacity}'/>")

    def save(self, name):
        (OUT / name).write_text(f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {self.w} {self.h}' width='{self.w}' height='{self.h}'><rect width='100%' height='100%' fill='white'/>" + ''.join(self.parts) + '</svg>', encoding='utf8')
        print('wrote', name)


def axes(s, x0, y0, x1, y1, ymin, ymax, ticks, fmt=lambda v: f'{v:g}', label=None):
    Y = lambda v: y1 - (v - ymin) / (ymax - ymin) * (y1 - y0)
    for t in ticks:
        s.line(x0, Y(t), x1, Y(t)); s.text(x0 - 6, Y(t) + 4, fmt(t), 10, 'end', MUTE)
    if label: s.text(x0 - 40, (y0 + y1) / 2, label, 10.5, 'middle', MUTE, rotate=-90)
    return Y


def legend(s, x, y, items):
    for i, (label, color, dash) in enumerate(items):
        yy = y + i * 16
        s.line(x, yy - 4, x + 22, yy - 4, color, 2.4, dash); s.text(x + 28, yy, label, 10.5)


# ---------------------------------------------------------------- Fig. 1: the 17 grids
def fig_grids():
    idx = load('public/data/regions/index.json')
    cols, cw, ch = 6, 160, 150
    rows = (len(idx) + cols - 1) // cols
    s = Svg(cols * cw, rows * ch + 10)
    for k, r in enumerate(idx):
        d = load(f"public/data/regions/{r['id']}.json")
        bx = [b['x'] for b in d['buses']]; bz = [b['z'] for b in d['buses']]
        x0, x1, z0, z1 = min(bx), max(bx), min(bz), max(bz)
        span = max(x1 - x0, z1 - z0, 1e-6)
        ox, oy = (k % cols) * cw + 10, (k // cols) * ch + 8
        P = lambda x, z: (ox + 5 + (x - x0) / span * (cw - 30) + (span - (x1 - x0)) / span * (cw - 30) / 2, oy + 5 + (z - z0) / span * (ch - 45) + (span - (z1 - z0)) / span * (ch - 45) / 2)
        for b in d['branches']:
            a, c = P(bx[b['a']], bz[b['a']]), P(bx[b['b']], bz[b['b']])
            s.line(*a, *c, '#c8611b' if b['kv'] >= 300 else '#7b8794', 1.1 if b['kv'] >= 300 else 0.6)
        s.text(ox + (cw - 20) / 2, oy + ch - 22, r['city'], 11, 'middle', INK, 'bold')
        s.text(ox + (cw - 20) / 2, oy + ch - 9, f"{r['buses']} buses · {r['branches']} lines", 9, 'middle', MUTE)
    s.save('fig1_grids.svg')


# ---------------------------------------------------------------- Fig. 2-3: forecaster
def fig_forecast():
    b = load('public/data/forecast/gb_backtest.json')
    # winter week with the calibrated band
    w = b['samples']['winter']
    s = Svg(760, 300); x0, x1, y0, y1 = 60, 600, 20, 250
    lo = min(min(r) for r in w) // 2000 * 2000; hi = (max(max(r) for r in w) // 2000 + 1) * 2000
    Y = axes(s, x0, y0, x1, y1, lo / 1000, hi / 1000, [v / 1000 for v in range(int(lo), int(hi) + 1, 4000)], lambda v: f'{v:g} GW', 'National demand')
    Y2 = lambda mw: Y(mw / 1000)
    X = lambda i: x0 + i / (len(w) - 1) * (x1 - x0)
    band = [(X(i), Y2(r[4])) for i, r in enumerate(w)] + [(X(i), Y2(r[3])) for i, r in reversed(list(enumerate(w)))]
    s.poly(band, '', fill=C['ours'], opacity=0.16)
    s.poly([(X(i), Y2(r[1])) for i, r in enumerate(w)], C['neso'], 1.4, '5 3')
    s.poly([(X(i), Y2(r[2])) for i, r in enumerate(w)], C['ours'], 1.8)
    s.poly([(X(i), Y2(r[0])) for i, r in enumerate(w)], C['out'], 1.3)
    for dday in range(7):
        s.text(X(dday * 48 + 24), y1 + 16, ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][dday], 9.5, 'middle', MUTE)
    legend(s, 615, 40, [('Actual', C['out'], None), ('This model', C['ours'], None), ('NESO day-ahead', C['neso'], '5 3')])
    s.rect(615, 92, 22, 10, C['ours'], 0.16); s.text(643, 101, '10–90 % range', 10.5)
    s.save('fig3_forecast_week.svg')


if __name__ == '__main__':
    fig_grids(); fig_forecast()
