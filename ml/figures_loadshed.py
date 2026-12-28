"""Figures for docs/loadshed-paper.md, as SVG from the result files (same drawing helpers as ml/figures.py).

Usage:  ml/.venv/Scripts/python ml/figures_loadshed.py      -> docs/figures/ls_fig*.svg
"""
import json
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from figures import C, INK, MUTE, Svg, axes  # noqa: E402

DATA = HERE / 'data' / 'pgcb'
R = json.loads((HERE.parent / 'docs' / 'results' / 'loadshed_review.json').read_text())
FORM = {'h1': 'twd+persist', 'h2': 'twd+hub+persist'}


def fig_series():
    d = pd.read_csv(DATA / 'long_daily.csv', parse_dates=['date']).set_index('date')
    m = d.eve_shed.resample('MS').mean()
    s = Svg(760, 260)
    x0, x1, y0, y1 = 60, 740, 20, 210
    top = 1800
    Y = axes(s, x0, y0, x1, y1, 0, top, (0, 600, 1200, 1800), label='MW')
    bw = (x1 - x0) / len(m)
    for i, (t, v) in enumerate(m.items()):
        if pd.notna(v) and v > 0:
            s.rect(x0 + i * bw, Y(min(v, top)), max(bw - 0.6, 0.8), y1 - Y(min(v, top)), C['ours'])
        if t.month == 1:
            s.line(x0 + i * bw, y1, x0 + i * bw, y1 + 4, MUTE)
            s.text(x0 + i * bw + 2, y1 + 15, str(t.year), 9.5, 'start', MUTE)
    at = lambda day: x0 + list(m.index).index(pd.Timestamp(day)) * bw
    for day, left, right in (('2018-01-01', 'first training years', 'selection'), ('2023-01-01', '', 'test')):
        s.line(at(day), y0, at(day), y1, INK, 1, '3 3')
        if left: s.text(at(day) - 4, y0 + 10, left, 9, 'end', MUTE)
        s.text(at(day) + 4, y0 + 10, right, 9, 'start', MUTE)
    s.text(400, 250, 'Monthly mean load shed at the evening peak', 10, 'middle', MUTE)
    s.save('ls_fig1_series.svg')


def pair_bars(name, groups, value, top, ticks, foot):
    """Two panels (tonight, tomorrow); per group, persistence against the chosen forecast."""
    s = Svg(760, 280)
    for p, (h, title) in enumerate((('h1', 'Tonight'), ('h2', 'Tomorrow'))):
        x0, x1, y0, y1 = 60 + p * 360, 370 + p * 360, 34, 220
        Y = axes(s, x0, y0, x1, y1, 0, top, ticks, label='MAE, MW' if p == 0 else None)
        s.text((x0 + x1) / 2, 18, title, 11, 'middle', INK, 'bold')
        bw = (x1 - x0) / len(groups)
        for i, (k, lab) in enumerate(groups):
            for j, (who, col) in enumerate((('persist', C['base']), (FORM[h], C['ours']))):
                v = value(R[h], k, who); w = (bw - 14) / 2; x = x0 + i * bw + 7 + j * w
                s.rect(x, Y(v), w - 1, y1 - Y(v), col); s.text(x + w / 2, Y(v) - 4, f'{v:.0f}', 8.5, 'middle', MUTE)
            s.text(x0 + i * bw + bw / 2, y1 + 13, lab, 9.5, 'middle', MUTE)
    s.rect(230, 247, 11, 11, C['base']); s.text(246, 256, 'Persistence', 10)
    s.rect(350, 247, 11, 11, C['ours']); s.text(366, 256, 'Trees averaged with persistence', 10)
    s.text(380, 275, foot, 9.5, 'middle', MUTE)
    s.save(name)


def fig_years():
    pair_bars('ls_fig2_years.svg', [(y, y) for y in ('2023', '2024', '2025', '2026')], lambda r, k, w: r['years'][k][w], 480, (0, 150, 300, 450), 'Mean absolute error in each test year')


def fig_depth():
    pair_bars('ls_fig3_depth.svg', [('none', 'none'), ('1-250', '1–250'), ('250-1000', '250–1,000'), ('>1000', 'over 1,000')],
              lambda r, k, w: r['by_depth'][k][w]['MAE'], 1000, (0, 250, 500, 750, 1000), 'Mean absolute error by how much was actually shed that evening, MW')


def fig_interval():
    o = pd.read_csv(DATA / 'review_test_h1.csv', parse_dates=['date']).set_index('date').loc['2026-03-15':]
    s = Svg(760, 290)
    x0, x1, y0, y1 = 60, 740, 16, 226
    top = 4000
    Y = axes(s, x0, y0, x1, y1, 0, top, (0, 1000, 2000, 3000, 4000), label='MW')
    X = lambda t: x0 + (t - o.index[0]).days / (o.index[-1] - o.index[0]).days * (x1 - x0)
    w = (x1 - x0) / ((o.index[-1] - o.index[0]).days + 1)
    for t, r in o.iterrows():
        if pd.notna(r.hi): s.rect(X(t) - w / 2, Y(min(r.hi, top)), w + .3, Y(max(r.lo, 0)) - Y(min(r.hi, top)), '#e9dcc4')
    pts = [(X(t), Y(min(v, top))) for t, v in o.model.items() if pd.notna(v)]
    for a, b in zip(pts, pts[1:]): s.line(*a, *b, C['ours'], 1.6)
    for t, v in o.actual.items():
        if pd.notna(v): s.rect(X(t) - 1.2, Y(min(v, top)) - 1.2, 2.4, 2.4, INK)
    for t in pd.date_range(o.index[0], o.index[-1], freq='MS'):
        s.line(X(t), y1, X(t), y1 + 4, MUTE); s.text(X(t) + 2, y1 + 15, t.strftime('%b'), 9.5, 'start', MUTE)
    s.rect(150, 257, 3, 3, INK); s.text(160, 262, 'Actual', 10)
    s.line(230, 259, 250, 259, C['ours'], 2); s.text(256, 262, 'Forecast for tonight', 10)
    s.rect(390, 253, 20, 11, '#e9dcc4'); s.text(416, 262, '80 % interval, set from earlier errors', 10)
    s.text(400, 283, '2026, from the last quiet weeks through the surge', 9.5, 'middle', MUTE)
    s.save('ls_fig4_interval.svg')


def fig_window():
    r = R['plan']['scores']
    who = [('persist', 'Persistence', C['base']), ('nldc', "NLDC's plan", C['neso']), ('m', 'Trees + persistence, no plan', C['ours']), ('mp', 'Trees with the plan + persistence', C['ours']),
           ('avg2', 'Plan + persistence (no learning)', C['base']), ('three', 'Trees, plan and persistence', C['ours'])]
    s = Svg(760, 236)
    x0, x1, y0 = 250, 700, 10
    X = lambda v: x0 + v / 300 * (x1 - x0)
    for t in (0, 100, 200, 300):
        s.line(X(t), y0, X(t), y0 + len(who) * 30, '#ddd'); s.text(X(t), y0 + len(who) * 30 + 14, f'{t}', 9.5, 'middle', MUTE)
    for i, (k, lab, col) in enumerate(who):
        y = y0 + i * 30 + 5; v = r[k]['MAE']
        s.rect(x0, y, X(v) - x0, 20, col); s.text(x0 - 8, y + 14, lab, 10.5, 'end'); s.text(X(v) + 6, y + 14, f'{v:.0f}', 10)
    s.text(475, 226, f"Mean absolute error for tonight, MW; {R['plan']['days']} days with a published plan", 10, 'middle', MUTE)
    s.save('ls_fig5_plan.svg')


if __name__ == '__main__':
    fig_series(); fig_years(); fig_depth(); fig_interval(); fig_window()
