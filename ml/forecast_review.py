"""Extra scores for the GB forecast study: the error of the model-NESO average with a confidence interval, and where
the calibrated 10-90 % range falls short (by season, time of day and demand level).

Usage:  python ml/forecast_review.py     -> docs/results/forecast_review.json
"""
import json
import pathlib

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).parent


def main():
    p = pd.read_csv(sorted((HERE / 'runs').glob('20*'))[-1] / 'predictions.csv', parse_dates=['date'])
    y = p.outturn; p['avg'] = (p.point + p.neso) / 2
    err = lambda k: {'MAE': round(float((p[k] - y).abs().mean()), 1), 'MAPE': round(float(100 * ((p[k] - y).abs() / y).mean()), 3)}
    day = ((p.avg - y).abs() - (p.neso - y).abs()).groupby(p.date).mean().values      # one paired difference per day
    rng = np.random.default_rng(0); n = len(day); b = 7
    boot = [day[(rng.integers(0, n - b, n // b)[:, None] + np.arange(b)).ravel()].mean() for _ in range(4000)]
    c = p[p.date.dt.to_period('M') > p.date.dt.to_period('M').min()].copy()            # the first month has no calibration
    c['in'] = (c.outturn >= c.q10c) & (c.outturn <= c.q90c); c['w'] = c.q90c - c.q10c; c['up'] = c.outturn > c.q90c
    cov = lambda g: {str(k): {'coverage': round(float(v['in'].mean()), 3), 'width': round(float(v.w.mean())), 'above': round(float(v.up.mean()), 3), 'n': len(v)} for k, v in g}
    season = c.date.dt.month.map(lambda m: 'winter' if m in (12, 1, 2) else 'spring' if m < 6 else 'summer' if m < 9 else 'autumn')
    part = pd.cut((c.sp - 1) / 2, [-1, 5.9, 11.9, 15.9, 19.9, 24], labels=['00-06', '06-12', '12-16', '16-20', '20-24'])
    J = {'scores': {k: err(k) for k in ('neso', 'point', 'avg', 'lag_d7')}, 'avg_vs_neso_MW': [round(float(v), 1) for v in (day.mean(), *np.quantile(boot, (.025, .975)))],
         'coverage': {'all': round(float(c['in'].mean()), 3), 'season': cov(c.groupby(season)), 'time': cov(c.groupby(part, observed=True)),
                      'demand': cov(c.groupby(pd.qcut(c.outturn, [0, .1, .9, .99, 1], labels=['lowest 10 %', 'middle', 'top 10 %', 'top 1 %'])))}}
    (HERE.parent / 'docs' / 'results' / 'forecast_review.json').write_text(json.dumps(J, indent=1)); print(json.dumps(J))


if __name__ == '__main__':
    main()
