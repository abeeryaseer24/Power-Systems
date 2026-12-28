"""The dispatch study on recorded South Australian days (data: ml/fetch_aemo.py).

Demand, available wind and solar, and the Victorian spot price are what happened; the forecasts are the ones AEMO
issued every half hour (pre-dispatch), including its price forecast. The plant fleet and its costs stay those of
ml/dispatch.py, so this is still a model: only the inputs are real.

Training year: November 2024 - October 2025. Test year: November 2025 - October 2026 (never used to fit anything).
  mpc              rolling 4-hour LP, fixed end value
  mpc_value        the same LP, storage value learned on synthetic days (as published)
  mpc_value_real   the same LP, storage value learned on the training year
  ppo_bc           the policy trained on synthetic days (as published)
  bc_real          a policy that imitates perfect-foresight plans of the training year
  rule, perfect    as before

Usage:  python ml/dispatch_real.py        -> docs/results/dispatch_real.json
        python ml/dispatch_real.py days   only builds and describes the days
        python ml/dispatch_real.py why    adds the error sweep, the causes of the policy's loss, and unit commitment
"""
import glob
import json
import pathlib
import pickle
import sys
import time

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

import dispatch as D

T, K = D.T, D.K
A = D.HERE / 'data' / 'aemo'; OUT = D.HERE.parent / 'docs' / 'results' / 'dispatch_real.json'
HALF = pd.Timedelta('30min')


def table(name, date):
    x = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(A / f'{name}-*.csv')))], ignore_index=True)
    x[date] = pd.to_datetime(x[date], format='%Y/%m/%d %H:%M:%S')
    if 'INTERVENTION' in x: x = x[x.INTERVENTION == 0]
    return x


def build(age=0):
    """Days as ml/dispatch.py expects them. age: 0 uses the run labelled with the current half hour (published about
    two minutes into it), 1 the run before that."""
    d = table('dispatch', 'SETTLEMENTDATE').drop_duplicates('SETTLEMENTDATE').set_index('SETTLEMENTDATE').sort_index()
    p = table('price', 'SETTLEMENTDATE').drop_duplicates('SETTLEMENTDATE').set_index('SETTLEMENTDATE').sort_index()
    five = pd.DataFrame({'L': d.TOTALDEMAND, 'solar': d.SS_SOLAR_UIGF, 'wind': d.SS_WIND_UIGF, 'price': p.RRP})
    act = five.resample('30min', closed='right', label='right').agg(['mean', 'count']); full = (act.xs('count', axis=1, level=1) == 6).all(axis=1); act = act.xs('mean', axis=1, level=1)
    f = table('fc_region', 'DATETIME').merge(table('fc_price', 'DATETIME')[['PREDISPATCHSEQNO', 'DATETIME', 'RRP']], on=['PREDISPATCHSEQNO', 'DATETIME'])
    q = f.PREDISPATCHSEQNO.astype(str); f['start'] = pd.to_datetime(q.str[:8]) + pd.Timedelta('4h') + (q.str[8:].astype(int) - 1) * HALF   # start of the run's first half hour
    late = (pd.to_datetime(f.LASTCHANGED) - f.start).dt.total_seconds() / 60
    f['lead'] = ((f.DATETIME - f.start) / HALF).round().astype(int) - 1 - age; f['t0'] = f.start + age * HALF
    f = f[(f.lead >= 0) & (f.lead < K)].drop_duplicates(['t0', 'lead'], keep='last'); f['R'] = f.SS_SOLAR_UIGF + f.SS_WIND_UIGF
    F = {c: f.pivot(index='t0', columns='lead', values=c) for c in ('TOTALDEMAND', 'R', 'RRP')}
    rows, skipped = [], []
    for day in pd.date_range(act.index[0].normalize(), act.index[-1].normalize() - pd.Timedelta('1D')):
        ends = pd.date_range(day + HALF, periods=T, freq='30min'); beg = ends - HALF
        ok = ends.isin(act.index).all() and full.reindex(ends, fill_value=False).all() and all(beg.isin(v.index).all() and v.loc[beg].notna().all(axis=None) for v in F.values())
        if not ok: skipped.append(str(day.date())); continue
        a = act.loc[ends]; r = {'date': str(day.date()), 'L': a.L.values, 'R': np.clip((a.wind + a.solar).values, 0, None), 'price': a.price.values, 'wind': a.wind.values, 'usol': a.solar.values}
        ix = np.minimum(np.arange(T)[:, None] + np.arange(K), T - 1); lead = ix - np.arange(T)[:, None]                 # beyond midnight: the day's last value, as in the synthetic days
        for k, c, x in (('eL', 'TOTALDEMAND', r['L']), ('eR', 'R', r['R']), ('eP', 'RRP', r['price'])): r[k] = np.take_along_axis(F[c].loc[beg].values, lead, 1) - x[ix]
        rows.append(r)
    out = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    return out, skipped, float(late.median())


pick = lambda d, i: {k: v[i] for k, v in d.items()}


def total(d, who, model=None):
    import torch
    torch.set_num_threads(1)
    if who in ('mpc', 'rule'): pol = getattr(D, who)
    elif who.startswith('mpc_value'): pol = D.mpc_learned(model)
    elif who == 'perfect': pol = D.perfect_policy(d)
    else: n = D.Policy(); n.load_state_dict(model); pol = D.ppo_policy(n)
    tr = D.run(d, pol)
    return np.stack([tr['total'], tr['uns'].sum(1) * D.DT, tr['oc'].sum(1) * D.DT])


def par(d, who, model=None, jobs=3):
    n = len(d['L']); return np.concatenate(Parallel(jobs)(delayed(total)(pick(d, c), who, model) for c in np.array_split(np.arange(n), jobs)), 1)


def boot(x, block=7, n=4000):
    """Mean and 95 % interval, $k per day; whole weeks are resampled because neighbouring days are alike."""
    g = np.random.default_rng(0); N = len(x); s = g.integers(0, N, (n, N // block + 1)); ix = ((s[..., None] + np.arange(block)) % N).reshape(n, -1)[:, :N]; b = x[ix].mean(1)
    return [round(float(v) / 1e3, 2) for v in (x.mean(), *np.quantile(b, (.025, .975)))]


def describe(d):
    ix = np.minimum(np.arange(T)[:, None] + np.arange(K), T - 1); ok = (np.arange(T)[:, None] + np.arange(K)) < T; r = {'days': len(d['L']), 'from': str(d['date'][0]), 'to': str(d['date'][-1])}
    for k in ('L', 'R', 'price'): r[k] = {'mean': round(float(d[k].mean()), 1), 'min': round(float(d[k].min()), 1), 'max': round(float(d[k].max()), 1)}
    r['net_demand_mean'] = round(float((d['L'] - d['R']).mean()), 1); r['price_above_300_pct'] = round(float((d['price'] > 300).mean() * 100), 2); r['price_below_0_pct'] = round(float((d['price'] < 0).mean() * 100), 1)
    for k in ('eL', 'eR', 'eP'): r[k] = {f'lead_{j + 1}': {'std': round(float(d[k][:, ok[:, j], j].std()), 1), 'MAE': round(float(np.abs(d[k][:, ok[:, j], j]).mean()), 1), 'bias': round(float(d[k][:, ok[:, j], j].mean()), 1)} for j in (0, 3, 7)}
    e = d['eR'][:, :T - 8, 3]; r['eR_persistence'] = round(float(np.corrcoef(e[:, :-1].ravel(), e[:, 1:].ravel())[0, 1]), 2); e = d['eL'][:, :T - 8, 3]; r['eL_persistence'] = round(float(np.corrcoef(e[:, :-1].ravel(), e[:, 1:].ravel())[0, 1]), 2)
    return r


def learn(tr):
    """Perfect-foresight plans of the training year -> what stored energy was worth, and the decisions to imitate."""
    real, D.make_days = D.make_days, lambda i: pick(tr, i)
    r = Parallel(2)(delayed(chunk)(pick(tr, c)) for c in np.array_split(np.arange(len(tr["L"])), 2)); D.make_days = real
    X, Ac, V = (np.concatenate([q[i] for q in r]) for i in range(3))
    # hyper-parameters as published, with fewer trees: one year is a tenth of the synthetic training set
    import lightgbm as lgb
    m = lgb.LGBMRegressor(n_estimators=200, learning_rate=.05, num_leaves=31, min_child_samples=100, verbose=-1, n_jobs=5).fit(X, np.clip(V, -50, 600)); m.set_params(n_jobs=1)
    return m, D.imitate(X, Ac, 40).state_dict()


def chunk(d):
    D.make_days = lambda _: d
    return D.hindsight(np.arange(len(d['L'])))


def main():
    import torch
    t0 = time.time(); d, skipped, late = build(); yr = np.array([x < '2025-11' for x in d['date']]); tr, te = pick(d, yr), pick(d, ~yr); syn = D.make_days(np.arange(1, 101))
    J = {'published_min_after_start': late, 'skipped_days': skipped, 'train': describe(tr), 'test': describe(te)}; syn['eP'] = np.zeros((100, T, K)); syn['date'] = ['', '']; J['synthetic'] = describe(syn)
    print(json.dumps(J, indent=1), f'{time.time() - t0:.0f} s', flush=True)
    if sys.argv[1:] == ['days']: return
    val = pickle.load(open(D.HERE / 'data' / 'dispatch_value.pkl', 'rb')); val.set_params(n_jobs=1); ppo = torch.load(D.HERE / 'data' / 'dispatch_ppo_bc.pt')
    vr, bc = learn(tr); print('learned', f'{time.time() - t0:.0f} s', flush=True)
    M = {'rule': None, 'mpc': None, 'mpc_value': val, 'mpc_value_real': vr, 'ppo_bc': ppo, 'bc_real': bc, 'perfect': None}
    old = pick(build(1)[0], slice(None)); common = np.isin(te['date'], old['date']); old = pick(old, np.isin(old['date'], te['date']))
    calm = te['price'].max(1) <= 300
    for label, days, who in (('real', te, list(M)), ('older_run', old, ['mpc', 'mpc_value', 'mpc_value_real', 'ppo_bc', 'bc_real'])):
        R = {w: par(days, w, M[w]) for w in who}; f = R['perfect'][0] if label == 'real' else floor[common]; floor = R['perfect'][0] if label == 'real' else floor; m = R['mpc'][0]; c = calm if label == 'real' else calm[common]; J[label] = {'days': len(m), 'calm_days': int(c.sum())}
        for w, x in R.items():
            J[label][w] = {'cost_M': round(float(x[0].mean() / 1e6), 4), 'over_floor_k': round(float((x[0] - f).mean() / 1e3), 1), 'over_floor_pct': round(float((x[0].sum() / f.sum() - 1) * 100), 2), 'unserved_MWh': round(float(x[1].mean()), 3), 'ocgt_MWh': round(float(x[2].mean())),
                           'saving_vs_mpc_k': boot(m - x[0]), 'better_days': int((x[0] < m - 1).sum()), 'median_saving_k': round(float(np.median(m - x[0]) / 1e3), 2), 'calm_saving_k': boot((m - x[0])[c]), 'calm_over_floor_k': round(float((x[0] - f)[c].mean() / 1e3), 1)}
            print(label, w, J[label][w], f'{time.time() - t0:.0f} s', flush=True)
        OUT.write_text(json.dumps(J, indent=1))


def unit_day(d, i, who, value):
    import dispatch_review as V
    D.make_days = lambda _: pick(d, [i]); return V.day(0, who, value)


def why():
    import torch
    J = json.loads(OUT.read_text()); t0 = time.time(); d = build()[0]; yr = np.array([x < '2025-11' for x in d['date']]); tr, te = pick(d, yr), pick(d, ~yr)
    val = pickle.load(open(D.HERE / 'data' / 'dispatch_value.pkl', 'rb')); val.set_params(n_jobs=1); ppo = torch.load(D.HERE / 'data' / 'dispatch_ppo_bc.pt'); vr = learn(tr)[0]
    ix = np.minimum(np.arange(T)[:, None] + np.arange(K), T - 1); lead = np.sqrt(np.arange(1, K + 1)); g = np.random.default_rng(0); n = len(te['L'])
    indep = {**te, 'eL': g.normal(0, 1, (n, T, K)) * te['eL'].std((0, 1)), 'eR': g.normal(0, 1, (n, T, K)) * te['eR'].std((0, 1))}
    usual = {**te, 'price': np.clip(te['price'], -40, 300)}; usual['eP'] = np.clip(te['price'][:, ix] + te['eP'], -40, 300) - usual['price'][:, ix]
    scale = lambda e: {**te, **{k: te[k] * e for k in ('eL', 'eR', 'eP')}}
    cases = {'errors_x0.5': scale(.5), 'errors_x1.5': scale(1.5), 'errors_independent': indep, 'price_known': {**te, 'eP': te['eP'] * 0}, 'price_in_training_range': usual}
    jobs = [(c, w, m) for c in cases for w, m in (('mpc', None), ('mpc_value_real', vr), ('ppo_bc', ppo))]
    parts = np.array_split(np.arange(n), 3); r = Parallel(3)(delayed(total)(pick(cases[c], p), w, m) for c, w, m in jobs for p in parts); J['causes'] = {}
    tot = {(c, w): np.concatenate(r[3 * i:3 * i + 3], 1)[0] for i, (c, w, _) in enumerate(jobs)}
    for (c, w), x in tot.items():
        J['causes'].setdefault(c, {})[w] = {'cost_M': round(float(x.mean() / 1e6), 4), 'saving_vs_mpc_k': boot(tot[(c, 'mpc')] - x)}
    print(json.dumps(J['causes'], indent=1), f'{time.time() - t0:.0f} s', flush=True)
    net = te['L'] - te['R']; m, p, f = (np.concatenate(Parallel(3)(delayed(total)(pick(te, q), w, k) for q in parts), 1)[0] for w, k in (('mpc', None), ('ppo_bc', ppo), ('perfect', None)))
    top = net.max(1); q = np.quantile(top, (.25, .5, .75)); b = np.searchsorted(q, top); J['by_peak_net_demand'] = [{'days': int((b == j).sum()), 'peak_MW': [round(float(top[b == j].min())), round(float(top[b == j].max()))], 'policy_loss_k': round(float((p - m)[b == j].mean() / 1e3), 1), 'mpc_over_floor_k': round(float((m - f)[b == j].mean() / 1e3), 1)} for j in range(4)]
    syn = D.make_days(np.arange(1, 101)); J['peak_net_demand'] = {'synthetic_median': round(float(np.median((syn['L'] - syn['R']).max(1)))), 'real_median': round(float(np.median(top)))}
    print(J['by_peak_net_demand'], J['peak_net_demand'], flush=True); OUT.write_text(json.dumps(J, indent=1))
    days = np.arange(0, n, 4); U = {}                                                      # unit commitment on every fourth test day
    for w, v in (('milp', None), ('learned', vr), ('perfect', None)):
        U[w] = np.array([x if x else [np.nan] * 6 for x in Parallel(3)(delayed(unit_day)(te, i, w, v) for i in days)], float); print(w, np.nanmean(U[w], 0).round(2), f'{time.time() - t0:.0f} s', flush=True)
    f = U['perfect'][:, 0]; ok = ~np.isnan(f)
    J['units'] = {'days': int(ok.sum())} | {w: {'cost_M': round(float(x[ok, 0].mean() / 1e6), 4), 'over_floor_pct': round(float((x[ok, 0].sum() / f[ok].sum() - 1) * 100), 2), 'starts': round(float(x[ok, 1].mean()), 2), 'failed_solves': int(np.nansum(x[:, 4])), 'saving_vs_milp_k': boot((U['milp'][:, 0] - x[:, 0])[ok], block=2), 'better_days': int((x[ok, 0] < U['milp'][ok, 0] - 1).sum())} for w, x in U.items()}
    print(json.dumps(J['units'], indent=1), flush=True); OUT.write_text(json.dumps(J, indent=1))


if __name__ == '__main__':
    why() if sys.argv[1:] == ['why'] else main()
