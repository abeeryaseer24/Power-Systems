"""Scores for ml/loadshed_review.py -> docs/results/loadshed_review.json (every number in docs/loadshed-paper.md)."""
import json

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.metrics import roc_auc_score

import loadshed_long as LL
import loadshed_review as R

SEL, TEST = slice(None, R.SELECT_TO), slice(R.TEST_FROM, None)
ACTIVE = 25.0   # MW, 30-day mean shed above which the system is in a shedding regime


def boot(a, b, y, block=7):
    return [round(v, 1) for v in LL.block_boot((a - y).abs() - (b - y).abs(), block=block)]


def dm(a, b, y, lags=14):
    """Diebold-Mariano on absolute errors, Newey-West variance."""
    x = ((a - y).abs() - (b - y).abs()).values; T = len(x); u = x - x.mean()
    v = u @ u / T + 2 * sum((1 - k / (lags + 1)) * (u[k:] @ u[:-k]) / T for k in range(1, lags + 1))
    z = x.mean() / np.sqrt(v / T)
    return {'z': round(float(z), 2), 'p': float(f'{2 * norm.sf(abs(z)):.2g}')}


def err(o, k):
    e = (o[k] - o.actual).dropna()
    return {'MAE': round(float(e.abs().mean()), 1), 'RMSE': round(float(np.sqrt((e ** 2).mean())), 1), 'bias': round(float(e.mean()), 1)}


FORMS = {'twd': ['twd'], 'hub': ['hub'], 'arx': ['arx'], 'twd+persist': ['twd', 'persist'], 'hub+persist': ['hub', 'persist'], 'arx+persist': ['arx', 'persist'],
         'twd+hub': ['twd', 'hub'], 'twd+hub+persist': ['twd', 'hub', 'persist']}
BASES = ['persist', 'mean7', 'ema3', 'ema5', 'ema7', 'ema9']


def learned_weight(o, k, h, by_regime=False):
    """Weight on persistence chosen each month as the one with the lowest error on all earlier test days."""
    grid = np.linspace(0, 1, 21); out = pd.Series(index=o.index, dtype=float); ws = []
    reg = (o.m30 > ACTIVE) if by_regime else pd.Series(True, index=o.index)
    for mo, g in o.groupby(o.index.to_period('M')):
        past = o[o.index < mo.start_time - pd.Timedelta(days=h - 1)]
        for r in (True, False):
            gi = g.index[reg[g.index] == r]
            p = past[(reg[past.index] == r)]
            w = 0.5
            if (p.actual > 0).sum() >= 60:
                w = grid[np.argmin([(w_ * p.persist + (1 - w_) * p[k] - p.actual).abs().mean() for w_ in grid])]
            out[gi] = w * o.persist[gi] + (1 - w) * o[k][gi]
            if len(gi): ws.append((str(mo), bool(r), float(w)))
    return out, ws


def conformal(o, f, h, target=0.8, scaled=True):
    """Split conformal on past signed errors. The scale is the forecast's own mean error over the last 30 known days."""
    e = o.actual - o[f]; known = e.shift(h)
    s = (25 + known.abs().rolling(30, min_periods=10).mean()) if scaled else pd.Series(1.0, index=o.index)
    z = (e / s).shift(h)
    a = (1 - target) / 2; W = 365
    n = z.rolling(W, min_periods=120).count()
    lo = z.rolling(W, min_periods=120).apply(lambda v: np.quantile(v[~np.isnan(v)], a, method='lower'), raw=True)
    hi = z.rolling(W, min_periods=120).apply(lambda v: np.quantile(v[~np.isnan(v)], 1 - a, method='higher'), raw=True)
    return (o[f] + lo * s).clip(lower=0), (o[f] + hi * s).clip(lower=0), n


def cover(o, lo, hi):
    ok = lo.notna() & o.actual.notna(); inn = (o.actual >= lo - 1e-6) & (o.actual <= hi + 1e-6)
    r = lambda m: {'days': int(m.sum()), 'coverage': round(float(inn[m].mean()), 3), 'width': round(float((hi - lo)[m].mean())), 'missed_above': round(float((o.actual > hi + 1e-6)[m].mean()), 3)}
    return {'all': r(ok), 'no_shed': r(ok & (o.actual == 0)), 'shed': r(ok & (o.actual > 0)), 'severe': r(ok & (o.actual > R.SEVERE)),
            **{str(y): r(ok & (o.index.year == y)) for y in range(2023, 2027)}}


def alarm(y, s, t):
    s = s - t; t = 0  # t may be one threshold or one per day
    return {'hit': round(float((s[y] > t).mean()), 3), 'false': round(float((s[~y] > t).mean()), 4), 'precision': round(float(y[s > t].mean()), 3) if (s > t).any() else None}


def rolling_threshold(y, s, h, fa):
    """Threshold for each month: the one that kept false alarms at `fa` on all earlier days."""
    t = pd.Series(np.inf, index=s.index)
    for mo, g in s.groupby(s.index.to_period('M')):
        p = s.index < mo.start_time - pd.Timedelta(days=h - 1); q = s[p & ~y.values & s.notna().values]
        if len(q) > 200: t[g.index] = np.quantile(q, 1 - fa)
    return t


def main():
    J = {}
    for h in (1, 2):
        o = pd.read_csv(R.D / f'review_h{h}.csv', parse_dates=['date']).set_index('date').asfreq('D')
        d = R.LF.load()[0]; o['m30'] = d.eve_shed.shift(h).rolling(30, min_periods=10).mean()
        o = o[o.actual.notna()]
        for n, c in FORMS.items(): o[n] = o[c].mean(axis=1)
        a, b = o.loc[SEL], o.loc[TEST]
        cand = list(FORMS) + BASES
        r = {'select': {'days': len(a), 'shed': int((a.actual > 0).sum()), 'severe': int((a.actual > 1000).sum()), 'scores': {k: err(a, k) for k in cand}},
             'test': {'days': len(b), 'from': str(b.index[0].date()), 'to': str(b.index[-1].date()), 'shed': int((b.actual > 0).sum()), 'severe': int((b.actual > 1000).sum()), 'scores': {k: err(b, k) for k in cand}},
             'all': {k: err(o, k) for k in cand}}
        best = min(FORMS, key=lambda k: r['select']['scores'][k]['MAE']); r['chosen'] = best
        bb = min(BASES, key=lambda k: r['select']['scores'][k]['MAE']); r['best_baseline_on_select'] = bb
        r['vs'] = {k: {'diff': boot(b[best], b[k], b.actual), 'dm': dm(b[best], b[k], b.actual)} for k in ('persist', 'arx', 'arx+persist', 'ema7', 'twd+persist', 'hub+persist', 'twd', 'hub') if k != best}
        r['block_30'] = boot(b[best], b.persist, b.actual, 30)
        r['years'] = {int(y): {'days': len(g), 'mean': round(float(g.actual.mean()), 1), **{k: err(g, k)['MAE'] for k in ('persist', 'arx+persist', best)}} for y, g in b.groupby(b.index.year)}
        bins = pd.cut(b.actual, [-1, 0, 250, 1000, 9e9], labels=['none', '1-250', '250-1000', '>1000'])
        r['by_depth'] = {str(k): {'days': len(g), **{m: err(g, m) for m in ('persist', best, 'twd', 'hub')}} for k, g in b.groupby(bins, observed=True)}
        for k in ('twd', 'hub', 'twd+hub', 'arx'):
            for reg in (False, True):
                v, ws = learned_weight(o, k, h, reg); vb = v.loc[TEST]
                r.setdefault('learned_weight', {})[f'{k}{"|regime" if reg else ""}'] = {'MAE': round(float((vb - b.actual).abs().mean()), 1), 'vs_chosen': boot(vb, b[best], b.actual), 'last': ws[-2:]}
        # what observed weather was worth
        w = o[o.twd_fc.notna()].loc[TEST]; r['weather'] = {'days': len(w), 'from': str(w.index[0].date())}
        for tag in ('', '_era5', '_fc'):
            for q in (o, b, w): q[f'c{tag}'] = q[[c + tag if c != 'persist' else c for c in FORMS[best]]].mean(axis=1)
            r['weather'][tag or 'none'] = {'2018-2026': err(o, f'c{tag}')['MAE'] if tag != '_fc' else None, 'test': err(b, f'c{tag}')['MAE'] if tag != '_fc' else None, 'window': err(w, f'c{tag}')['MAE']}
        r['weather']['era5_minus_none'] = boot(o['c_era5'], o['c'], o.actual); r['weather']['fc_minus_era5'] = boot(w['c_fc'], w['c_era5'], w.actual); r['weather']['fc_minus_none'] = boot(w['c_fc'], w['c'], w.actual)
        # any shedding
        y = b.actual > 0
        r['any'] = {k: {'auc': round(float(roc_auc_score(y, b[c])), 3), **alarm(y, b[c], t)} for k, c, t in (('persist', 'persist', 0), ('trees', 'p_any', .5), ('linear', 'p_any_lin', .5))}
        q = d.eve_shed.shift(h).gt(0).where(d.eve_shed.shift(h).notna())
        clim = o.persist.gt(0); past = a.groupby(clim[a.index]).actual.apply(lambda v: (v > 0).mean())
        pp = b.persist.gt(0).map(past); br = lambda p: float(((p - y) ** 2).mean())
        r['any']['brier'] = {'persist_as_probability': round(br(pp), 4), 'trees': round(br(b.p_any), 4), 'linear': round(br(b.p_any_lin), 4)}
        r['any']['reliability'] = [[round(float(g.p_any.mean()), 3), round(float((g.actual > 0).mean()), 3), len(g)] for _, g in b.groupby(pd.cut(b.p_any, np.linspace(0, 1, 11)), observed=True)]
        # severe evenings
        y = b.actual > R.SEVERE; ya = o.actual > R.SEVERE
        o['max3'] = pd.concat([d.eve_shed.shift(h + k) for k in range(3)], axis=1).max(axis=1).reindex(o.index)
        fa = float((a.persist[~(a.actual > R.SEVERE)] > R.SEVERE).mean()); r['severe'] = {'n': int(y.sum()), 'persist_false_alarm_2018_2022': round(fa, 4)}
        for k, c, t in (('persist', 'persist', 1000), ('max of last three', 'max3', 1000), ('chosen forecast', best, 1000), ('trees', 'p_sev', .5), ('linear', 'p_sev_lin', .5)):
            s = o[c]; sb = s.loc[TEST].fillna(0)
            r['severe'][k] = {'auc': round(float(roc_auc_score(y, sb)), 3), 'fixed': alarm(y, sb, t)}
            for f_ in (0.03, 0.10):
                r['severe'][k][f'learned_{f_}'] = alarm(y, sb, rolling_threshold(ya, s, h, f_).loc[TEST])
        r['severe']['onsets'] = {'n': int((y & (b.persist <= 1000)).sum()), 'called_by_chosen': int((y & (b.persist <= 1000) & (b[best] > 1000)).sum())}
        # intervals
        r['interval'] = {}
        for nm, sc in (('scaled', True), ('unscaled', False)):
            lo, hi, _ = conformal(o.asfreq('D'), best, h, .8, sc); lo, hi = lo.reindex(b.index), hi.reindex(b.index)
            r['interval'][nm] = cover(b, lo, hi)
            if sc: b['lo'], b['hi'] = lo, hi
        lo, hi, _ = conformal(o.asfreq('D'), 'persist', h, .8, True); r['interval']['persist_scaled'] = cover(b, lo.reindex(b.index), hi.reindex(b.index))
        b[['actual', 'persist', best, 'lo', 'hi']].rename(columns={best: 'model'}).to_csv(R.D / f'review_test_h{h}.csv')
        J[f'h{h}'] = r
        if h == 1:
            p = b[b.nldc.notna()].copy(); C = FORMS[best]
            p['avg2'] = (p.nldc + p.persist) / 2; p['m'] = p[best]; p['mp'] = p[[c + '_plan' if c != 'persist' else c for c in C]].mean(axis=1)
            p['m+avg2'] = (p.m + p.avg2) / 2; p['three'] = (p.m + p.nldc + p.persist) / 3
            K = ['nldc', 'persist', 'avg2', 'arx+persist', 'm', 'mp', 'three']; y = p.actual > 0
            sv = p.actual > 1000
            J['plan'] = {'days': len(p), 'shed': int(y.sum()), 'severe': int(sv.sum()), 'scores': {k: err(p, k) for k in K},
                         'vs': {f'{i} - {j}': {'diff': boot(p[i], p[j], p.actual), 'dm': dm(p[i], p[j], p.actual)} for i, j in (('avg2', 'nldc'), ('avg2', 'persist'), ('m', 'nldc'), ('m', 'persist'), ('m', 'avg2'), ('mp', 'nldc'), ('mp', 'persist'), ('mp', 'avg2'), ('three', 'avg2'))},
                         'any': {k: {'auc': round(float(roc_auc_score(y, p[c])), 3), **alarm(y, p[c], t)} for k, c, t in (('nldc', 'nldc', 0), ('persist', 'persist', 0), ('avg2', 'avg2', 0), ('trees', 'p_any', .5), ('trees+plan', 'p_any_plan', .5))},
                         'severe_calls': {k: {'auc': round(float(roc_auc_score(sv, p[k])), 3), **alarm(sv, p[k], 1000)} for k in ('nldc', 'persist', 'avg2', 'm', 'mp')},
                         'severe_mae': {k: err(p[sv], k) for k in K}}
            best1 = best
    s = {}
    for f in sorted(R.D.glob('review_sens_*.csv')):
        o = pd.read_csv(f, parse_dates=['date']).set_index('date').loc[TEST]; o['m'] = o[FORMS[best1]].mean(axis=1)
        s[f.stem[12:]] = {'days': len(o), 'persist': err(o, 'persist')['MAE'], 'model': err(o, 'm')['MAE'], 'diff': boot(o.m, o.persist, o.actual)}
    J['sensitivity'] = s
    z = pd.read_csv(R.D / 'review_zones.csv', parse_dates=['date']).set_index('date'); z = z[z.plan.notna()]; K = ['l0', 'plan', 'by_share', 'model', 'model_p']
    day = lambda k: (z[k] - z.y).abs().groupby(level=0).mean()
    J['zones'] = {'days': int(z.index.nunique()), 'MAE': {k: round(float((z[k] - z.y).abs().mean()), 1) for k in K}, 'mean': round(float(z.y.mean()), 1),
                  'vs_persist': {k: [round(v, 2) for v in LL.block_boot(day(k) - day('l0'))] for k in K[1:]}, 'model_p_vs_share': [round(v, 2) for v in LL.block_boot(day('model_p') - day('by_share'))],
                  'by_zone': {n: {'mean': round(float(g.y.mean()), 1), **{k: round(float((g[k] - g.y).abs().mean()), 1) for k in K}} for n, g in z.groupby('z')}}
    R.OUT.mkdir(parents=True, exist_ok=True)
    (R.OUT / 'loadshed_review.json').write_text(json.dumps(J, indent=1))
    print(json.dumps(J, indent=None, separators=(',', ':')))
