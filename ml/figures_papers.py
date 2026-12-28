"""Figures for docs/portfolio.md, paper-powerflow.md, paper-dispatch.md and paper-cascades.md, from docs/results/*.json.

Usage:  ml/.venv/Scripts/python ml/figures_papers.py [b c d]     -> docs/figures/{b,c,d}_fig*.svg
"""
import json
import math
import pathlib
import sys
from decimal import ROUND_HALF_UP, Decimal

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from figures import C, INK, MUTE, Svg, axes, legend  # noqa: E402

RES = pathlib.Path(__file__).parent.parent / 'docs' / 'results'
load = lambda n: json.loads((RES / f'{n}_review.json').read_text(encoding='utf8'))
GRID = {'dhaka': 'Bangladesh', 'adelaide': 'South Australia', 'ieee118': 'IEEE 118-bus', 'london': 'London area'}
CITY = {'adelaide': 'South Australia', 'caracas': 'Venezuela', 'colombo': 'Sri Lanka', 'delhi': 'Delhi', 'dhaka': 'Bangladesh', 'dhaka-metro': 'Dhaka metro', 'houston': 'Houston', 'istanbul': 'Türkiye',
        'karachi': 'Karachi', 'london': 'London area', 'madrid': 'Madrid', 'moscow': 'Moscow', 'newyork': 'New York', 'rome': 'Rome', 'saopaulo': 'São Paulo', 'sapporo': 'Hokkaido', 'tashkent': 'Central Asia'}


def fig_b():
    r = load('powerflow'); gs = [g for g in GRID if g in r]
    who = [('surrogate', 'Surrogate', C['ours']), ('graph', 'Graph network', '#2f6f8f'), ('ridge', 'Ridge regression', '#a3b8c2'), ('one_hot', 'Network given the line number', '#d6c6a8'), ('dc', 'DC screening', '#8a8a8a')]
    s = Svg(760, 300); x0, x1, y0, y1 = 60, 740, 14, 216; lo, hi = math.log10(0.02), math.log10(20)
    Y = lambda v: y1 - (math.log10(v) - lo) / (hi - lo) * (y1 - y0)
    for t in (0.02, 0.1, 0.5, 2, 10): s.line(x0, Y(t), x1, Y(t)); s.text(x0 - 6, Y(t) + 4, f'{t:g}', 10, 'end', MUTE)
    s.text(18, 115, 'Mean loading error, % of rating (log scale)', 10, 'middle', MUTE, rotate=-90); gw = (x1 - x0) / len(gs)
    for i, g in enumerate(gs):
        w = (gw - 30) / len(who)
        for j, (k, _, col) in enumerate(who):
            v = np.mean([q['unseen'][k]['loading_MAE_pct'] for q in r[g]['seeds']]); x = x0 + i * gw + 15 + j * w
            s.rect(x, Y(v), w - 2, y1 - Y(v), col); s.text(x + w / 2 - 1, Y(v) - 4, f'{v:.2f}', 8, 'middle', MUTE)
        s.text(x0 + (i + .5) * gw, y1 + 16, GRID[g], 10.5, 'middle')
    x = 90
    for _, lab, col in who: s.rect(x, 256, 11, 11, col); s.text(x + 15, 265, lab, 10); x += 40 + 6.1 * len(lab)
    s.text(400, 291, 'Outages never seen in training; mean of three seeds', 9.5, 'middle', MUTE); s.save('b_fig1_error.svg')


def fig_c():
    a, d = load('dispatch')['A'], json.loads((RES / 'dispatch_real.json').read_text(encoding='utf8')); r = d['real']
    rows = [('Rolling optimisation (MPC)', a['mpc@1.0'], r['mpc']), ('MPC with learned storage value', a['mpc_value@1.0'], r['mpc_value_real']), ('Learned policy, synthetic training', a['ppo_bc@1.0'], r['ppo_bc'])]
    if 'policy' in d: rows.append(('Learned policy, refined on recorded days', None, d['policy']['refined_on_real']))
    s = Svg(760, 60 + 52 * len(rows) + 26); x0, x1, y0 = 250, 720, 34; y1 = y0 + 52 * len(rows); X = lambda v: x0 + v / 50 * (x1 - x0)
    for t in range(0, 51, 10): s.line(X(t), y0, X(t), y1); s.text(X(t), y1 + 15, f'{t} %', 9.5, 'middle', MUTE)
    for i, (lab, syn, rec) in enumerate(rows):
        y = y0 + 52 * i + 8; s.text(x0 - 10, y + 22, lab, 10.5, 'end')
        for k, (v, col) in enumerate(((syn, '#a3b8c2'), (rec, C['ours']))):
            if v: s.rect(x0, y + 18 * k, X(v['over_floor_pct']) - x0, 15, col); s.text(X(v['over_floor_pct']) + 5, y + 18 * k + 11.5, f"{Decimal(str(v['over_floor_pct'])).quantize(Decimal('0.1'), ROUND_HALF_UP)} %", 9.5)
    for x, lab, col in ((270, 'Synthetic days', '#a3b8c2'), (400, 'Recorded days', C['ours'])): s.rect(x, 10, 11, 11, col); s.text(x + 16, 19.5, lab, 10)
    s.text((x0 + x1) / 2, y1 + 32, 'Cost above perfect foresight', 10, 'middle', MUTE); s.save('c_fig1_error.svg')


def fig_d():
    m = load('cascade')['study']['per_grid_MAE']; gs = sorted(m, key=lambda g: m[g]['gnn'] - m[g]['gbm']); s = Svg(760, 40 + 22 * len(gs) + 34)
    x0, x1, y0 = 150, 730, 32; X = lambda v: x0 + v / 80 * (x1 - x0); y1 = y0 + 22 * len(gs)
    for t in (0, 20, 40, 60, 80): s.line(X(t), y0, X(t), y1); s.text(X(t), y1 + 14, f'{t} %', 9.5, 'middle', MUTE)
    for i, g in enumerate(gs):
        y = y0 + 22 * i + 11; s.text(x0 - 10, y + 4, CITY[g], 10.5, 'end'); s.line(X(m[g]['gnn']), y, X(m[g]['gbm']), y, '#b9b9b9', 2)
        s.rect(X(m[g]['mean']) - 1, y - 6, 2, 12, INK); s.rect(X(m[g]['gbm']) - 4, y - 4, 8, 8, '#2f6f8f'); s.rect(X(m[g]['gnn']) - 4, y - 4, 8, 8, C['ours'])
    for x, lab, col in ((230, 'Graph network', C['ours']), (350, 'Boosted trees', '#2f6f8f'), (465, 'Training average (black line)', INK)): s.rect(x, 9, 9, 9, col); s.text(x + 14, 17.5, lab, 10)
    s.text(440, y1 + 30, 'Mean error of the share of load lost, each grid held out of training', 10, 'middle', MUTE); s.save('d_fig1_grids.svg')


if __name__ == '__main__':
    for k in sys.argv[1:] or 'bcd': {'b': fig_b, 'c': fig_c, 'd': fig_d}[k]()
