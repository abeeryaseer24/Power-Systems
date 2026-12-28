"""Second round of the load-shedding study: the tests a reviewer asked for.

Differences from ml/loadshed_long.py, whose backtest stays as the first round:
  1. No target-day weather in the main models. ERA5 for the target day is what the weather turned out to be, which
     nobody has at 11:00. The ERA5 variant is kept only to measure how much it flattered the score, and a third
     variant feeds the archived day-ahead forecast (2024 on) to the ERA5-trained models, as the live page does.
  2. Choices are made on 2018-2022 and scored on 2023-01 onward: LightGBM settings, the form of the ensemble.
  3. More baselines: exponential smoothing and a linear ARX model (ridge on the same inputs).
  4. Every regression averaged with persistence, and blend weights learned from earlier months only.
  5. Severe evenings with alarm thresholds set on earlier data instead of 0.5.
  6. Prediction intervals: split conformal on past errors, scaled by the recent error level.
  7. Zone forecasts scored against zone persistence, instead of an unscored share rule.
  8. Sensitivity to the entry-error cleaning thresholds.

Usage:  python ml/loadshed_review.py tune | run 1 | run 2 | sens | zones | score
Writes ml/data/pgcb/review_*.csv and docs/results/loadshed_review.json
"""
import json
import pathlib
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.linear_model import LogisticRegression, RidgeCV
from sklearn.metrics import roc_auc_score

import loadshed_final as LF
import loadshed_long as LL

HERE = pathlib.Path(__file__).parent
D = HERE / 'data' / 'pgcb'
OUT = HERE.parent / 'docs' / 'results'
WX = ['tmax', 'rh', 'tmax_chg']           # the target day's weather
SELECT_TO, TEST_FROM, PLAN_FROM = '2022-12-31', '2023-01-01', '2025-07-01'
SEVERE, JOBS = 1000.0, 7
GRID = [(nl, lr, r) for nl in (7, 15, 31) for lr, r in ((0.03, 200), (0.03, 400), (0.015, 400))]


def lgbm(params, X, y, rounds, seeds=3):
    return [lgb.train({**params, 'seed': s, 'num_threads': 1}, lgb.Dataset(X, y), rounds) for s in range(seeds)]


def linear(X, extra=()):
    """Design matrix for the linear models: gaps filled with 0 after standardising, i.e. with the training mean."""
    return X.drop(columns=[c for c in extra if c in X])


class Lin:
    def __init__(self, X, y, kind):
        self.m, self.s = X.mean(), X.std().replace(0, 1).fillna(1)
        Z = self._z(X)
        self.f = RidgeCV(np.logspace(-1, 4, 16)).fit(Z, y) if kind == 'ridge' else LogisticRegression(C=0.1, max_iter=2000).fit(Z, y)

    def _z(self, X):
        return ((X - self.m) / self.s).fillna(0).clip(-8, 8).values

    def __call__(self, X):
        return self.f.predict_proba(self._z(X))[:, 1] if hasattr(self.f, 'predict_proba') else self.f.predict(self._z(X))


def frames(h, d=None):
    if d is None:
        d, fc = LF.load()
    else:
        fc = LF.load()[1]
    X = LL.features(d, h)
    w = pd.read_csv(LL.DATA / 'pgcb_hourly' / 'weather_bd_fc.csv', parse_dates=['date']).set_index('date').reindex(d.index)
    Xf = X.copy()
    Xf['tmax'], Xf['rh'] = w[f'tmax_d{h}'], w[f'rh_d{h}']
    Xf['tmax_chg'] = Xf['tmax'] - d.tmax.shift(h)
    return d, X, Xf, (LF.plan_features(d, fc) if h == 1 else None)


def split(d, X, h, mo):
    y = d.eve_shed
    ok = y.notna() & X['shed_l0'].notna()
    return ok & (d.index < mo.start_time - pd.Timedelta(days=h - 1)), ok & (d.index >= mo.start_time) & (d.index <= mo.end_time.normalize())


def months(d, a, b=None):
    return pd.period_range(a, b or d.index[d.eve_shed.notna()].max(), freq='M')


# ------------------------------------------------------------------ choose LightGBM settings on 2018-2022
def tune():
    d, X, _, _ = frames(1)
    N = X.drop(columns=WX); y = d.eve_shed; p = X['shed_l0']

    def one(mo, g):
        tr, te = split(d, X, 1, mo)
        if not te.any(): return None
        nl, lr, r = g
        o = pd.DataFrame({'a': y[te], 'p': p[te]}); o['g'] = str(g)
        o['twd'] = np.mean([m.predict(N[te]) for m in lgbm({**LL.TWD, 'num_leaves': nl, 'learning_rate': lr}, N[tr], y[tr], r, 1)], 0)
        o['hub'] = np.clip(p[te] + np.mean([m.predict(N[te]) for m in lgbm({**LL.REG, 'num_leaves': nl, 'learning_rate': lr}, N[tr], (y - p)[tr], r, 1)], 0), 0, None)
        return o
    o = pd.concat(Parallel(JOBS * 2)(delayed(one)(mo, g) for mo in months(d, '2022-01', '2022-12') for g in GRID))
    res = {k: {g: float((v[k] - v.a).abs().mean()) for g, v in o.groupby('g')} for k in ('twd', 'hub')}
    best = {k: min(v, key=v.get) for k, v in res.items()}
    print(json.dumps(res, indent=1), best)
    (D / 'review_tune.json').write_text(json.dumps({'mae_2022': res, 'best': best}))


def settings():
    b = json.loads((D / 'review_tune.json').read_text())['best']
    out = {}
    for k, base in (('twd', LL.TWD), ('hub', LL.REG)):
        nl, lr, r = eval(b[k])
        out[k] = ({**base, 'num_leaves': nl, 'learning_rate': lr}, r)
    return out


# ------------------------------------------------------------------ the monthly backtest
def month(d, X, Xf, P, h, mo, S, full=True):
    tr, te = split(d, X, h, mo)
    if not te.any(): return None
    y, p, N = d.eve_shed, X['shed_l0'], X.drop(columns=WX)
    o = pd.DataFrame({'actual': y[te], 'persist': p[te], 'mean7': X.loc[te, 'shed_mean7']})
    avg = lambda ms, Z: np.mean([m.predict(Z) for m in ms], 0)

    def regs(A, B, tag):
        o['twd' + tag] = avg(lgbm(S['twd'][0], A[tr], y[tr], S['twd'][1]), B[te])
        o['hub' + tag] = np.clip(p[te] + avg(lgbm(S['hub'][0], A[tr], (y - p)[tr], S['hub'][1]), B[te]), 0, None)
    regs(N, N, '')
    if not full: return o
    for k in ('twd', 'hub'):                       # one fit with ERA5, read twice: with ERA5 and with the forecast
        ms = lgbm(S[k][0], X[tr], (y if k == 'twd' else y - p)[tr], S[k][1])
        for tag, Z in (('_era5', X), ('_fc', Xf)):
            v = avg(ms, Z[te])
            o[k + tag] = v if k == 'twd' else np.clip(p[te] + v, 0, None)
    o.loc[Xf.loc[te, 'tmax'].isna().values, ['twd_fc', 'hub_fc']] = np.nan
    o['arx'] = np.clip(p[te] + Lin(N[tr], (y - p)[tr], 'ridge')(N[te]), 0, None)
    a, s = (y[tr] > 0).astype(int), (y[tr] > SEVERE).astype(int)
    o['p_any'] = avg(lgbm(LL.CLS, N[tr], a, LL.ROUNDS['cls']), N[te])
    o['p_any_lin'] = Lin(N[tr], a, 'logit')(N[te])
    if s.sum() > 5:
        o['p_sev'] = avg(lgbm(LL.CLS, N[tr], s, LL.ROUNDS['cls']), N[te])
        o['p_sev_lin'] = Lin(N[tr], s, 'logit')(N[te])
    if h == 1 and mo.start_time >= pd.Timestamp(PLAN_FROM):
        Q = pd.concat([N, P], axis=1)
        regs(Q, Q, '_plan')
        o['p_any_plan'] = avg(lgbm(LL.CLS, Q[tr], a, LL.ROUNDS['cls']), Q[te])
        o['p_sev_plan'] = avg(lgbm(LL.CLS, Q[tr], s, LL.ROUNDS['cls']), Q[te])
        o['nldc'] = P.loc[te, 'f_ls_total_mw']
    return o


def run(h):
    d, X, Xf, P = frames(h); S = settings()
    o = pd.concat(Parallel(JOBS, verbose=1)(delayed(month)(d, X, Xf, P, h, mo, S) for mo in months(d, '2018-01')))
    e = pd.DataFrame({f'ema{a}': d.eve_shed.ffill(limit=7).ewm(alpha=a / 10).mean().shift(h) for a in (3, 5, 7, 9)})
    o = o.join(e); o.to_csv(D / f'review_h{h}.csv', index_label='date')
    print(h, len(o), o.loc[TEST_FROM:].drop(columns='actual').sub(o.loc[TEST_FROM:].actual, axis=0).abs().mean().round(1).to_dict())


def sens():
    b, S, res = LL.report_daily(), settings(), []
    base = LF.load()[0]
    for share, mult in ((0.4, 1.6), (0.3, 1.6), (0.5, 1.6), (0.4, 1.4), (0.4, 2.0)):
        a = LL.hourly_daily(share, mult)
        d = pd.concat([a[a.index < b.index.min()], b]).sort_index().asfreq('D').join(base[['tmax', 'rh']])
        d, X, Xf, P = frames(1, d)
        o = pd.concat(Parallel(JOBS)(delayed(month)(d, X, Xf, P, 1, mo, S, False) for mo in months(d, '2023-01')))
        o.to_csv(D / f'review_sens_{share}_{mult}.csv', index_label='date'); print(share, mult, len(o), flush=True)


# ------------------------------------------------------------------ zones, 2025-07 on
def zones():
    d = pd.read_csv(D / 'daily.csv', parse_dates=['date']).set_index('date').asfreq('D')
    f = pd.read_csv(D / 'forecast.csv', parse_dates=['date']).set_index('date').reindex(d.index)
    nat = pd.read_csv(D / 'review_h1.csv', parse_dates=['date']).set_index('date')
    nf = (nat[FORM].mean(axis=1)).reindex(d.index)
    parts = []
    for i, z in enumerate(LF.ZONES):
        s, t = d[f'ls_{z}_mw'], d.ls_total_mw
        x = pd.DataFrame({f'l{k}': s.shift(k + 1) for k in range(7)})
        x['m7'], x['m30'] = s.shift(1).rolling(7, min_periods=3).mean(), s.shift(1).rolling(30, min_periods=10).mean()
        x['dem'] = d[f'dem_{z}_mw'].shift(1); x['nat_l0'] = t.shift(1); x['nat_fc'] = nf
        share = s.shift(1).rolling(7, min_periods=1).sum() / t.shift(1).rolling(7, min_periods=1).sum()
        x['share7'] = share; x['by_share'] = (share.fillna(1 / 9) * nf)
        x['plan'], x['nat_plan'] = f[f'f_ls_{z}_mw'], f.f_ls_total_mw
        x['zone'], x['y'], x['z'] = i, s, z
        parts.append(x)
    A = pd.concat(parts); A = A[A.y.notna() & A.l0.notna() & A.nat_fc.notna()]
    cols = [c for c in A if c not in ('y', 'z')]; S = settings()

    def one(mo):
        tr, te = A.index < mo.start_time, (A.index >= mo.start_time) & (A.index <= mo.end_time.normalize())
        o = A.loc[te, ['z', 'y', 'l0', 'by_share', 'plan']].copy()
        o['model'] = np.mean([m.predict(A.loc[te, cols]) for m in lgbm({**S['twd'][0], 'min_data_in_leaf': 60}, A.loc[tr, cols], A.y[tr], S['twd'][1])], 0)
        return o
    o = pd.concat(Parallel(JOBS * 2)(delayed(one)(mo) for mo in pd.period_range('2025-07', d.index.max(), freq='M')))
    o['model_p'] = (o.model + o.l0) / 2
    o.to_csv(D / 'review_zones.csv', index_label='date')
    print(o.drop(columns=['z', 'y']).sub(o.y, axis=0).abs().mean().round(1).to_dict(), len(o))


FORM = ['twd', 'persist']  # tonight's form, chosen on 2018-2022 (loadshed_review_score.py)

if __name__ == '__main__':
    a = sys.argv[1]
    if a == 'run': run(int(sys.argv[2]))
    elif a == 'score':
        import loadshed_review_score as R; R.main()
    else: {'tune': tune, 'sens': sens, 'zones': zones}[a]()
