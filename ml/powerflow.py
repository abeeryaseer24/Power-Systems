"""Second round of the power-flow surrogate study (data: src/ai/powerflow-data.test.ts).

What changed: stressed operating points on every grid (including overloads on London), a fourth grid (IEEE 118-bus),
unsolved cases confirmed by Newton-Raphson, three seeds, a graph network as an extra baseline, and a separate
solvability model that sees only grid-independent stress measures instead of raw injections.

Splits: 'random' holds out 10 % of samples; 'unseen' holds out every case of 20 % of the N-1 lines (a different
20 % for each seed).
Usage:  python ml/powerflow.py [grid ...]     -> docs/results/powerflow_review.json
        python ml/powerflow.py time           adds the time to screen every N-1 outage once, on one CPU core
"""
import json
import pathlib
import sys
import time

import lightgbm as lgb
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score

import surrogate as S

HERE = pathlib.Path(__file__).parent
D, OUT = HERE / 'data' / 'powerflow', HERE.parent / 'docs' / 'results'
dev = 'cuda'
SEEDS = 3


def load(g):
    ms = [json.loads(f.read_text()) for f in sorted(D.glob(f'{g}-*.json'))]
    m = ms[0]
    rows = np.concatenate([np.fromfile(f, np.float32).reshape(-1, m['W']) for f in sorted(D.glob(f'{g}-*.bin'))])
    n, L = m['n'], m['L']
    P, Q, out, V, ld, how = rows[:, :n], rows[:, n:2 * n], rows[:, 2 * n].astype(int), rows[:, 2 * n + 1:3 * n + 1], rows[:, 3 * n + 1:3 * n + 1 + L], rows[:, -1]
    m['stats'] = {k: sum(x[k] for x in ms) for k in ('unsolved', 'rescued', 'over', 'checked')} | {k: max(x[k] for x in ms) for k in ('dV', 'dL')} | {'N': len(rows)}
    return m, P, Q, out, V, ld, how


def stress(m, P, Q, out, dc):
    """Grid-independent measures of how close a case is to its limit; nothing names a bus or a line."""
    ptdf, lodf, mva = S.dc_matrices(m, None)
    x, a, b = np.array(m['x']), np.array(m['from']), np.array(m['to'])
    f = dc * mva / 100                                      # post-outage DC flow, pu
    loss = (f ** 2 * x)
    ang = np.abs(f * x)                                     # angle across each line
    # path-independent angle spread after the outage, from the flows on the intact network plus the outage's shift
    k = out >= 0; o = np.where(k, out, 0)
    f0 = np.abs(P @ ptdf.T); pre = np.where(k, f0[np.arange(len(P)), o], 0)
    lost_x = np.where(k, x[o], 0); nb = np.where(k, np.abs(lodf[:, o]).T.max(1), 0)
    s = np.sort(dc, 1)[:, ::-1]; sa = np.sort(ang, 1)[:, ::-1]
    pos = np.clip(P, 0, None).sum(1); neg = np.clip(-P, 0, None).sum(1)
    return np.column_stack([neg, pos, pos - neg, Q.sum(1), Q.min(1), P.min(1), s[:, :5], sa[:, :5], loss.sum(1), np.sort(loss, 1)[:, -3:], ang.mean(1),
                            (dc > 1).sum(1), (dc > .8).sum(1), pre, pre * lost_x, nb, pre * nb, k])


class Graph(nn.Module):
    """Message passing on the post-outage network: the outaged line is flagged and carries no message."""
    def __init__(s, nx, ne, h=64, layers=8):
        super().__init__()
        s.i, s.e = nn.Linear(nx, h), nn.Linear(ne, h)
        s.m = nn.ModuleList(nn.Sequential(nn.Linear(3 * h, h), nn.SiLU(), nn.Linear(h, h)) for _ in range(layers))
        s.u = nn.ModuleList(nn.Sequential(nn.Linear(2 * h, h), nn.SiLU(), nn.Linear(h, h)) for _ in range(layers))
        s.v = nn.Sequential(nn.Linear(h, h), nn.SiLU(), nn.Linear(h, 1)); s.l = nn.Sequential(nn.Linear(3 * h, h), nn.SiLU(), nn.Linear(h, 1))

    def forward(s, x, e, a, b, on):
        h, z = s.i(x), s.e(e); on = on[..., None]
        for m, u in zip(s.m, s.u):
            ha, hb = h[:, a], h[:, b]; agg = torch.zeros_like(h)
            agg.index_add_(1, b, m(torch.cat([ha, hb, z], -1)) * on); agg.index_add_(1, a, m(torch.cat([hb, ha, z], -1)) * on)
            h = h + u(torch.cat([h, agg], -1))
        ha, hb = h[:, a], h[:, b]
        return s.v(h)[..., 0], s.l(torch.cat([ha + hb, (ha - hb).abs(), z], -1))[..., 0]


def fit_graph(m, P, Q, out, dc, V, ld, ok, tr, seed, epochs=30):
    torch.manual_seed(seed); n, L = m['n'], m['L']
    x, mva = np.array(m['x']), np.array(m['mva'])
    on = np.ones((len(P), L), np.float32); on[np.arange(len(P))[out >= 0], out[out >= 0]] = 0
    st = lambda A: (A - A[tr].mean()) / (A[tr].std() + 1e-6)
    vm = V[tr & ok].mean(0)                       # each bus's average voltage: fair, the MLP has it through its normalisation
    X = np.stack([st(P), st(Q), np.repeat(st_row(vm)[None], len(P), 0)], -1).astype(np.float32)
    E = np.stack([st(dc), np.repeat(st_row(np.log(x))[None], len(P), 0), np.repeat(st_row(np.log(mva))[None], len(P), 0), on], -1).astype(np.float32)
    vs, R = V[tr & ok].std() + 1e-6, ld - dc; rs = R[tr & ok].std() + 1e-6
    T = lambda A: torch.tensor(A, device=dev)
    X, E, On, Yv, Yl = T(X), T(E), T(on), T(((V - vm) / vs).astype(np.float32)), T((R / rs).astype(np.float32))
    a, b = T(np.array(m['from'])), T(np.array(m['to'])); net = Graph(3, 4).to(dev)
    I = np.where(tr & ok)[0]; B = 128; opt = torch.optim.AdamW(net.parameters(), 2e-3)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=epochs * (len(I) // B + 1))
    for _ in range(epochs):
        for j in T(np.random.permutation(I)).split(B):
            v, l = net(X[j], E[j], a, b, On[j]); loss = ((v - Yv[j]) ** 2).mean() + (((l - Yl[j]) ** 2) * On[j]).mean()
            opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step(); sch.step()
    with torch.no_grad():
        r = [net(X[j], E[j], a, b, On[j]) for j in torch.arange(len(P), device=dev).split(512)]
    return np.concatenate([torch.cat([q[0] for q in r]).cpu().numpy() * vs + vm, torch.cat([q[1] for q in r]).cpu().numpy() * rs + dc], 1)


def st_row(v):
    return (v - v.mean()) / (v.std() + 1e-6)


def alarms(y, s):
    """AUC, and the share of safe cases that must be sent to the full solver to miss at most 1 % of the unsolvable ones."""
    if y.sum() < 5: return {'n': int(y.sum())}
    t = np.quantile(s[y], 0.01)
    return {'n': int(y.sum()), 'auc': float(roc_auc_score(y, s)), 'checked_for_99pct': float((s[~y] >= t).mean())}


def study(g):
    m, P, Q, out, V, ld, how = load(g); n, L = m['n'], m['L']; N = len(P)
    dc = S.dc_post(m, None, P, out); ok = how > 0; Y = np.concatenate([V, ld], 1).astype(np.float32); res = {'n': n, 'L': L, 'cand': len(m['cand']), 'stats': m['stats'], 'HI': m['HI'], 'seeds': []}
    oh = np.zeros((N, L), np.float32); oh[np.arange(N)[out >= 0], out[out >= 0]] = 1
    X = np.concatenate([P, Q, oh, dc], 1).astype(np.float32); C = ok.astype(np.float32); Z = stress(m, P, Q, out, dc)
    phys = np.ones(X.shape[1], np.float32); phys[2 * n:2 * n + L] = 0
    blind = np.ones(X.shape[1], np.float32); blind[2 * n + L:] = 0
    R = Y.copy(); R[:, n:] -= dc; dY = Y.copy(); dY[:, n:] = dc
    for s in range(SEEDS):
        t0 = time.time(); np.random.seed(s); torch.manual_seed(s); rng = np.random.default_rng(100 + s)
        held = rng.choice(m['cand'], max(1, len(m['cand']) // 5), replace=False)
        uns = np.isin(out, held); rnd = (rng.random(N) < .1) & ~uns; tr = ~uns & ~rnd
        _, _, a, logit = S.train(X, R, C, out, tr, n, L, 60, phys); a[:, n:] += dc
        _, _, b, _ = S.train(X, Y, C, out, tr, n, L, 60, blind)
        A = np.delete(X, np.s_[2 * n:2 * n + L], 1); c = S.ridge(A, R, C, tr); c[:, n:] += dc   # ridge on the same inputs, same residual target
        gr = fit_graph(m, P, Q, out, dc, V, ld, ok, tr, s)
        clf = lgb.LGBMClassifier(n_estimators=400, learning_rate=.03, num_leaves=15, min_child_samples=30, random_state=s, verbose=-1, n_jobs=6).fit(Z[tr], ~ok[tr])
        ps = clf.predict_proba(Z)[:, 1]; r = {}
        for nm, sel in (('random', rnd), ('unseen', uns)):
            q = sel & ok; keep = ('V_MAE_pu', 'V_p99_pu', 'loading_MAE_pct', 'loading_p99_pct', 'overload_recall', 'overload_precision', 'overloads', 'lowV_recall', 'lowV_precision', 'lowV')
            r[nm] = {k: {i: j for i, j in S.metrics(n, Y[q], np.asarray(p)[q], out[q]).items() if i in keep} for k, p in (('surrogate', a), ('graph', gr), ('ridge', c), ('one_hot', b), ('dc', dY))}
            y = ~ok[sel]
            r[nm]['solvable'] = {'head': alarms(y, -logit[sel]), 'stress_model': alarms(y, ps[sel]), 'load_only': alarms(y, Z[sel, 0]), 'max_dc_loading': alarms(y, Z[sel, 6])}
        res['seeds'].append(r); print(g, s, f'{time.time() - t0:.0f} s', {k: round(r['unseen'][k]['loading_MAE_pct'], 3) for k in ('surrogate', 'graph', 'ridge', 'one_hot', 'dc')}, r['unseen']['solvable'], flush=True)
    return res


def timing(g):
    """All N-1 outages of one operating point as a single batch. Untrained networks: the size sets the time, not the weights."""
    m = json.loads(next(D.glob(f'{g}-0.json')).read_text()); n, L, k = m['n'], m['L'], len(m['cand']); torch.set_num_threads(1)
    mlp = nn.Sequential(nn.Linear(2 * n + 2 * L, 256), nn.SiLU(), nn.Linear(256, 256), nn.SiLU(), nn.Linear(256, 256), nn.SiLU(), nn.Linear(256, n + L + 1)); gr = Graph(3, 4)
    X, x, e, on = torch.randn(k, 2 * n + 2 * L), torch.randn(k, n, 3), torch.randn(k, L, 4), torch.ones(k, L); a, b = torch.tensor(m['from']), torch.tensor(m['to'])
    def ms(f, rep=15):
        t = []
        for _ in range(rep): t0 = time.perf_counter(); f(); t.append(time.perf_counter() - t0)
        return round(float(np.median(t)) * 1e3, 2)
    with torch.no_grad(): r = {'outages': k, 'surrogate_ms': ms(lambda: mlp(X)), 'graph_ms': ms(lambda: gr(x, e, a, b, on))}
    r['fdlf_ms'] = round(float(np.mean([json.loads(f.read_text())['ms'] for f in D.glob(f'{g}-*.json')])) * k, 1); return r


if __name__ == '__main__':
    if sys.argv[1:] == ['time']:
        f = OUT / 'powerflow_review.json'; J = json.loads(f.read_text())
        for g in J: J[g]['time'] = timing(g); print(g, J[g]['time'])
        f.write_text(json.dumps(J, indent=1)); sys.exit()
    f = OUT / 'powerflow_review.json'; J = json.loads(f.read_text()) if f.exists() else {}
    for g in sys.argv[1:] or ['dhaka', 'adelaide', 'ieee118', 'london']:
        J[g] = study(g); f.write_text(json.dumps(J, indent=1))
