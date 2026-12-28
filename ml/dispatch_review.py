"""Second round of the dispatch study: unit commitment, forecast-error sweep and more test days.

The first round treated combined-cycle gas as one ramp-limited block. Here it is four 325 MW units with a minimum
stable load, start-up cost and minimum up and down times, so an optimiser has to decide which units run (a
mixed-integer programme). Days are still the synthetic ones of ml/dispatch.py: no market data were used.

  A. the original environment, 300 held-out days (seeds never used in training), forecast error scaled by 0.5-1.5
  B. the unit-commitment environment, 100 of those days: rule, rolling MILP with the fixed end value, the same with the
     learned storage value, and a whole-day MILP with the actual values

Usage:  python ml/dispatch_review.py     -> docs/results/dispatch_review.json
"""
import json
import pickle
import sys
import time

import numpy as np
from joblib import Parallel, delayed
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

import dispatch as D

U, UMAX, UMIN, START, UP, DOWN = 4, 325.0, 130.0, 18_000.0, 8, 6   # units, MW, MW, $ per start, half hours
T, K, DT = D.T, D.K, D.DT
SEEDS = np.concatenate([np.arange(1, 101), np.arange(7_000_000, 7_000_200)])
OUT = D.HERE.parent / 'docs' / 'results'


def plan(L, R, pr, soc0, p0, on0, age0, soc_value, gap=1e-3, limit=20):
    """Unit-commitment dispatch over len(L) half hours. Returns commitment, unit output and battery/tie plan."""
    H = len(L); names = ['oc', 'oil', 'ch', 'dis', 'soc', 'imp', 'exp', 'curt', 'bk', 'uns']; nv = (len(names) + 3 * U) * H
    ix = {k: i * H for i, k in enumerate(names)}; b = len(names) * H
    p, on, st = (lambda u, t: b + u * H + t), (lambda u, t: b + (U + u) * H + t), (lambda u, t: b + (2 * U + u) * H + t)
    c, lo, hi, integ = np.zeros(nv), np.zeros(nv), np.full(nv, np.inf), np.zeros(nv)
    for k, v in dict(oc=D.C_OC * DT, oil=D.C_OIL * DT, ch=1e-3, dis=D.C_DEG * DT, curt=1e-3, bk=D.C_BK * DT, uns=D.C_VOLL * DT).items(): c[ix[k]:ix[k] + H] = v
    c[ix['imp']:ix['imp'] + H] = pr * DT; c[ix['exp']:ix['exp'] + H] = -pr * DT; c[ix['soc'] + H - 1] -= soc_value
    for k, v in dict(oc=D.OC, oil=D.OIL, ch=D.BP, dis=D.BP, soc=D.BE, imp=D.IMP, exp=D.EXP).items(): hi[ix[k]:ix[k] + H] = v
    hi[ix['curt']:ix['curt'] + H] = np.maximum(0, R)
    r, q, v, lb, ub = [], [], [], [], []
    def row(terms, l, h):
        for j, w in terms: r.append(len(lb)); q.append(j); v.append(w)
        lb.append(l); ub.append(h)
    ramp = D.CC_RAMP / U
    for t in range(H):
        row([(ix['oc'] + t, 1), (ix['oil'] + t, 1), (ix['dis'] + t, 1), (ix['ch'] + t, -1), (ix['imp'] + t, 1), (ix['exp'] + t, -1), (ix['curt'] + t, -1), (ix['uns'] + t, 1), (ix['bk'] + t, -1)] + [(p(u, t), 1) for u in range(U)], L[t] - R[t], L[t] - R[t])
        row([(ix['soc'] + t, 1), (ix['ch'] + t, -D.ETA * DT), (ix['dis'] + t, DT / D.ETA)] + ([(ix['soc'] + t - 1, -1)] if t else []), 0 if t else soc0, 0 if t else soc0)
        row([(ix['oc'] + t, 1), (ix['oil'] + t, 1)] + [(p(u, t), 1) for u in range(U)], D.SYNC, np.inf)
        for u in range(U):
            integ[on(u, t)] = 1; hi[on(u, t)] = hi[st(u, t)] = 1; c[p(u, t)] = D.C_CC * DT; c[st(u, t)] = START
            row([(p(u, t), 1), (on(u, t), -UMAX)], -np.inf, 0); row([(p(u, t), 1), (on(u, t), -UMIN)], 0, np.inf)
            pre = [(on(u, t - 1), -1)] if t else []; k0 = 0 if t else on0[u]
            row([(st(u, t), 1), (on(u, t), -1)] + [(j, 1) for j, _ in pre], -k0, np.inf)           # start >= on - on_before
            # ramps bind only while running; a unit starts and stops at up to its minimum load plus one ramp
            pp = [(p(u, t - 1), -1)] if t else []; q0 = 0 if t else p0[u]
            row([(p(u, t), 1)] + pp + [(st(u, t), -UMIN)], -np.inf, ramp + q0)
            row([(p(u, t), -1)] + [(j, 1) for j, _ in pp] + [(on(u, t), UMIN)], -np.inf, ramp + UMIN - q0)
            for s in range(t + 1, min(H, t + UP)): row([(on(u, s), 1), (st(u, t), -1)], 0, np.inf)
            for s in range(t + 1, min(H, t + DOWN)):                                             # off stays off
                row([(on(u, s), 1), (on(u, t), -1)] + [(j, 1) for j, _ in pre], -np.inf, 1 - k0 if not t else 1)
    for u in range(U):                                                                         # time already served
        need = (UP if on0[u] else DOWN) - age0[u]
        for t in range(min(H, max(0, int(need)))): lo[on(u, t)] = hi[on(u, t)] = float(on0[u])
    A = coo_matrix((v, (r, q)), shape=(len(lb), nv)).tocsr()
    s = milp(c, constraints=LinearConstraint(A, lb, ub), bounds=Bounds(lo, hi), integrality=integ, options={'mip_rel_gap': gap, 'time_limit': limit})
    if s.x is None: return None
    x = s.x; g = lambda k: x[ix[k]:ix[k] + H]
    return {'on': np.array([[round(x[on(u, t)]) for t in range(H)] for u in range(U)]), 'p': np.array([x[b + u * H:b + (u + 1) * H] for u in range(U)]), 'batt': g('dis') - g('ch'), 'ic': g('imp') - g('exp'), 'soc': g('soc')}


def day(seed, who, value):
    """One day in the unit-commitment environment. Commitment, battery and tie come from the plan; what actually
    arrives is balanced as in ml/dispatch.py (open-cycle, oil, curtailment, then the last resorts)."""
    d = D.make_days(np.array([seed])); soc = D.SOC0; on = np.array([1, 1, 0, 0]); age = np.full(U, 99); pw = np.array([300.0, 300.0, 0, 0]); cost = 0.0; starts = oc_e = uns = 0.0; fail = 0; tm = []
    full = plan(d['L'][0], d['R'][0], d['price'][0], soc, pw, on, age, D.C_SOC * .999, 2e-3, 60) if who == 'perfect' else None
    if who == 'perfect' and full is None: return None
    for t in range(T):
        t0 = time.perf_counter()
        if who == 'perfect': n_on, tgt, batt, ic = full['on'][:, t], full['p'][:, t], full['batt'][t], full['ic'][t]
        elif who == 'rule':
            cc, bt, i = D.rule(d, t, np.array([soc]), np.array([pw.sum()])); batt, ic = bt[0], i[0]
            Lf, Rf, _ = D.forecasts(d, t); want = int(np.clip(np.ceil(max(cc[0], 0.8 * (Lf - Rf)[0].max() - 600) / UMAX), 1, U)); n_on = on.copy()
            for u in range(U):
                if n_on.sum() < want and not on[u] and age[u] >= DOWN: n_on[u] = 1
            for u in range(U)[::-1]:
                if n_on.sum() > want and on[u] and age[u] >= UP and pw[u] <= UMIN + D.CC_RAMP / U: n_on[u] = 0
            tgt = np.where(n_on, cc[0] / max(1, n_on.sum()), 0)
        else:
            Lf, Rf, pf = D.forecasts(d, t); sv = D.C_SOC * .999
            if who == 'learned': sv = float(np.clip(value.predict(D.obs(d, t, np.array([soc]), np.array([pw.sum()]))), 0, 600)[0])
            pl = plan(Lf[0], Rf[0], pf[0], soc, pw, on, age, sv)
            if pl is None: fail += 1; n_on, tgt, batt, ic = on, pw, 0.0, 0.0
            else: n_on, tgt, batt, ic = pl['on'][:, 0], pl['p'][:, 0], pl['batt'][0], pl['ic'][0]
        tm.append(time.perf_counter() - t0)
        st = (n_on == 1) & (on == 0); r = D.CC_RAMP / U
        low, high = np.where(st, UMIN, np.maximum(UMIN, pw - r)), np.where(st, UMIN + r, np.minimum(UMAX, pw + r))
        new = np.where(n_on == 1, np.clip(tgt, low, high), 0.0)
        # the shared balancing step takes the combined-cycle output as given (its own block ramp limit is not used here)
        L, R, pr = d['L'][0, t], d['R'][0, t], d['price'][0, t]
        dis = np.clip(batt, 0, min(D.BP, soc * D.ETA / DT)); ch = np.clip(-batt, 0, min(D.BP, (D.BE - soc) / D.ETA / DT)); im = np.clip(ic, -D.EXP, D.IMP)
        res = L - R - new.sum() - dis + ch - im
        oc = np.clip(res, 0, D.OC); oil = np.clip(res - D.OC, 0, D.OIL); un = max(0, res - D.OC - D.OIL); over = max(0, -res)
        short = max(0, D.SYNC - new.sum() - oc - oil); oc += short; over += short; bk = over - min(over, R)
        cost += DT * (D.C_CC * new.sum() + D.C_OC * oc + D.C_OIL * oil + pr * im + D.C_DEG * dis + D.C_BK * bk + D.C_VOLL * un) + START * st.sum()
        soc += (ch * D.ETA - dis / D.ETA) * DT; starts += st.sum(); oc_e += oc * DT; uns += un * DT
        age = np.where(n_on == on, age + 1, 1); on, pw = np.array(n_on), new
    return cost + D.C_SOC * max(0, D.SOC0 - soc), starts, oc_e, uns, fail, float(np.mean(tm) * 1000)


def boot(x, seed=0):
    g = np.random.default_rng(seed); b = [x[g.integers(0, len(x), len(x))].mean() for _ in range(4000)]
    return [round(float(v) / 1e3, 2) for v in (x.mean(), np.quantile(b, .025), np.quantile(b, .975))]


def sweep(e, who, chunk):
    import torch
    torch.set_num_threads(1)
    d = D.make_days(chunk); d['eL'] *= e; d['eR'] *= e
    if who == 'mpc': pol = D.mpc
    elif who == 'mpc_value': pol = D.mpc_learned(pickle.load(open(D.HERE / 'data' / 'dispatch_value.pkl', 'rb')))
    elif who == 'perfect': pol = D.perfect_policy(d)
    elif who == 'rule': pol = D.rule
    else:
        n = D.Policy(); n.load_state_dict(torch.load(D.HERE / 'data' / 'dispatch_ppo_bc.pt')); pol = D.ppo_policy(n)
    return D.run(d, pol)['total']


def main():
    t0 = time.time(); J = {'A': {}, 'B': {}}; ch = np.array_split(SEEDS, 6)
    keys = [(e, w) for e in (0.5, 1.0, 1.5) for w in ('mpc', 'mpc_value', 'ppo_bc', 'rule')] + [(1.0, 'perfect')]
    r = Parallel(6)(delayed(sweep)(e, w, c) for e, w in keys for c in ch)
    tot = {k: np.concatenate(r[i * 6:i * 6 + 6]) for i, k in enumerate(keys)}; fl = tot[(1.0, 'perfect')]
    for (e, w), v in tot.items():
        J['A'][f'{w}@{e}'] = {'cost_M': round(float(v.mean() / 1e6), 4), 'over_floor_pct': round(float((v.sum() / fl.sum() - 1) * 100), 2)} | ({'saving_vs_mpc_k': boot(tot[(e, 'mpc')] - v), 'better_days': int((v < tot[(e, 'mpc')] - 1).sum())} if w not in ('mpc',) else {})
    J['A']['days'] = len(SEEDS); print(json.dumps(J['A'], indent=1), f'{time.time() - t0:.0f} s', flush=True)
    (OUT / 'dispatch_review.json').write_text(json.dumps(J, indent=1))
    value = pickle.load(open(D.HERE / 'data' / 'dispatch_value.pkl', 'rb')); value.set_params(n_jobs=1); sd = SEEDS[100:200]; R = {}
    for w in ('rule', 'milp', 'learned', 'perfect'):
        R[w] = np.array([x if x else [np.nan] * 6 for x in Parallel(6)(delayed(day)(int(s), w, value) for s in sd)], float); print(w, np.nanmean(R[w], 0).round(2), f'{time.time() - t0:.0f} s', flush=True)
    f = R['perfect'][:, 0]
    for w, x in R.items():
        J['B'][w] = {'cost_M': round(float(np.nanmean(x[:, 0]) / 1e6), 4), 'over_floor_pct': round(float((np.nansum(x[:, 0]) / np.nansum(f) - 1) * 100), 2), 'starts': round(float(np.nanmean(x[:, 1])), 2), 'ocgt_MWh': round(float(np.nanmean(x[:, 2]))), 'unserved_MWh': round(float(np.nanmean(x[:, 3])), 3), 'failed_solves': int(np.nansum(x[:, 4])), 'ms': round(float(np.nanmean(x[:, 5])), 1), 'saving_vs_milp_k': boot(R['milp'][:, 0] - x[:, 0]), 'better_days': int((x[:, 0] < R['milp'][:, 0] - 1).sum())}
    J['B']['days'] = len(sd); J['B']['units'] = dict(n=U, max=UMAX, min=UMIN, start=START, up_h=UP / 2, down_h=DOWN / 2)
    (OUT / 'dispatch_review.json').write_text(json.dumps(J, indent=1)); print(json.dumps(J['B'], indent=1))


if __name__ == '__main__':
    if len(sys.argv) > 1:
        v = pickle.load(open(D.HERE / 'data' / 'dispatch_value.pkl', 'rb'))
        for w in ('rule', 'milp', 'learned', 'perfect'):
            t = time.time(); print(w, day(7_000_000, w, v), round(time.time() - t, 1), 's')
    else: main()
