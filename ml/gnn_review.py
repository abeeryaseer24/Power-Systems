"""Second round of the cascade study: ablations on every fold with three seeds, and a zero-shot test on IEEE cases.

The first round ran its ablations on one fold with one seed, which says little given how much the folds differ.
Here each variant is trained on all six leave-grids-out folds with three seeds. The kept model, trained on all 17
map-derived grids, is then tested on cascades of the IEEE 118-bus case (ml/matpower.py), next to the same tree
baselines and to a GNN trained and tested within that case.

Samples whose grid was blacked out before the contingency, or fails without one, are left out (gnn.usable).

Usage:  python ml/gnn_review.py                  the study and the IEEE test -> docs/results/cascade_review.json
        python ml/gnn_review.py variant NAME     one ablation (can run in parallel) -> ml/data/cascade_variant_NAME.json
        python ml/gnn_review.py merge            adds the finished ablations to the result file
        python ml/gnn_review.py site             writes the study in the web page's format; then FINAL=1 python ml/gnn.py
"""
import json
import pathlib
import pickle
import sys
import time

import numpy as np

import gnn as G

OUT = G.HERE.parent / 'docs' / 'results'; OUT.mkdir(parents=True, exist_ok=True)
VARIANTS = {'no_hops': {'HOPS': False}, 'no_pooled_summary': {'NODE_GLOBAL': False}, 'layers_3': {'LAYERS': 3}, 'relative_features': {'FEAT': 'v2'}}
BASE = {'HOPS': True, 'NODE_GLOBAL': True, 'DROPOUT': 0.0, 'LAYERS': 6, 'FEAT': 'v1'}
SEEDS = 3


def use(v):
    for k, x in {**BASE, **v}.items(): setattr(G, k, x)


def study(rows, gs, res, save, t0):
    """The full first-round comparison again, on usable samples: random split and every grid held out once."""
    y = np.array([r['lost'] for r in rows]); reg = np.array([r['region'] for r in rows]); out = res['study'] = {
        'n': len(rows), 'major_share': float((y > G.MAJOR).mean()), 'per_grid': {g: int((reg == g).sum()) for g in sorted(set(reg))}, 'folds': []}
    P = []                                                        # pooled: graph-level and bus-level predictions
    idx = np.random.default_rng(1).permutation(len(rows)); cut = int(.8 * len(rows))
    for name, te in [('random', idx[cut:])] + [('+'.join(f), np.where(np.isin(reg, f))[0]) for f in G.UNSEEN]:
        keep = G.HERE / 'data' / f'cascade_fold_{name}.pkl'           # a finished group is kept, so a stopped run can go on
        if keep.exists():
            f, p = pickle.loads(keep.read_bytes())
            if name == 'random': out['random'] = f
            else: out['folds'].append(f); P.append(p)
            continue
        tr = np.setdiff1d(np.arange(len(rows)), te); R, T = [rows[i] for i in tr], [rows[i] for i in te]
        gb = np.array(G.train_gbm(R, T)); nb, bus, ny = G.node_baselines(R, T); mean = np.full(len(T), y[tr].mean())
        runs = [G.train_gnn([gs[i] for i in tr], [gs[i] for i in te], seed=s)[:2] for s in range(SEEDS)]
        g, b = [np.array(r[0]) for r in runs], [np.array(r[1]) for r in runs]
        f = {'held_out': name, 'samples': len(T), 'major_share': float((y[te] > G.MAJOR).mean()), 'mean': G.scores(mean, y[te]), 'gbm': G.scores(gb, y[te]),
             'gnn': G.avg([G.scores(a, y[te], q, ny) for a, q in zip(g, b)]), 'bus_hops': nb['hops'], 'bus_gbm': nb['gbm'], 'bus_hybrid': G.auc((np.mean(b, 0) + bus) / 2, ny)}
        p = (y[te], mean, gb, g, ny, bus, b, np.concatenate([-G.hops(r) for r in T])); keep.write_bytes(pickle.dumps((f, p)))
        if name == 'random': out['random'] = f
        else: out['folds'].append(f); P.append(p)
        print(name, json.dumps(f), f'{time.time() - t0:.0f} s', flush=True); save()
    c = lambda k: np.concatenate([p[k] for p in P]); s_ = lambda k, s: np.concatenate([p[k][s] for p in P]); Y, N = c(0), c(4)
    out['unseen'] = {'mean': G.scores(c(1), Y), 'gbm': G.scores(c(2), Y), 'gnn': G.avg([G.scores(s_(3, s), Y, s_(6, s), N) for s in range(SEEDS)]),
                     'bus_hops': G.auc(c(7), N), 'bus_gbm': G.auc(c(5), N), 'bus_hybrid': G.auc((np.mean([s_(6, s) for s in range(SEEDS)], 0) + c(5)) / 2, N)}
    # is the graph-level advantage real? errors differ by grid, so the grid (17 of them) is the unit that is resampled
    grid = np.concatenate([reg[np.isin(reg, f)] for f in G.UNSEEN]); names = sorted(set(grid)); rng = np.random.default_rng(0)
    e = {k: np.abs(v - Y) for k, v in (('gnn', np.mean([s_(3, s) for s in range(SEEDS)], 0)), ('gbm', c(2)), ('mean', c(1)))}
    out['per_grid_MAE'] = {g: {k: float(v[grid == g].mean() * 100) for k, v in e.items()} for g in names}
    M = np.array([[out['per_grid_MAE'][g][k] for k in ('gnn', 'gbm', 'mean')] for g in names])
    bs = lambda d: [float(d.mean())] + [float(q) for q in np.quantile([d[rng.integers(0, len(d), len(d))].mean() for _ in range(5000)], (.025, .975))]
    out['grid_mean'] = {'gnn': float(M[:, 0].mean()), 'gbm': float(M[:, 1].mean()), 'mean': float(M[:, 2].mean()), 'gnn_vs_gbm': bs(M[:, 0] - M[:, 1]), 'gnn_vs_mean': bs(M[:, 0] - M[:, 2]), 'gnn_better_on': int((M[:, 0] < M[:, 1]).sum())}
    print('unseen', json.dumps(out['unseen']), json.dumps(out['grid_mean']), flush=True); save()


def main():
    t0 = time.time(); rows = G.load(keep_all=True); ctl = G.no_fault(); res = {'all_samples': len(rows), 'dropped': {}, 'variants': {}, 'ieee': {}}
    ok = [G.usable(r, ctl) for r in rows]
    for r, k in zip(rows, ok):
        if not k: res['dropped'][r['region']] = res['dropped'].get(r['region'], 0) + 1
    rows = [r for r, k in zip(rows, ok) if k]
    save = lambda: (OUT / 'cascade_review.json').write_text(json.dumps(res, indent=1))
    use({}); gs = [G.to_graph(r) for r in rows]; study(rows, gs, res, save, t0)
    T = [json.loads(l) for f in sorted((G.HERE / 'data' / 'cascade_ieee').glob('*.jsonl')) for l in open(f)]; tg = [G.to_graph(r) for r in T]; y = [r['lost'] for r in T]
    preds = [G.train_gnn(gs, tg, seed=s)[:3] for s in range(SEEDS)]; nb, _, _ = G.node_baselines(rows, T); own = []
    for s in range(SEEDS):                                         # 5-fold within the case itself
        o = np.random.default_rng(s).permutation(len(T)); p = np.zeros(len(T)); B = [None] * len(T)
        for te in np.array_split(o, 5):
            q = G.train_gnn([tg[i] for i in o if i not in set(te)], [tg[i] for i in te], epochs=40, seed=s); p[te] = q[0]; c = 0
            for i in te: m = len(tg[i]['x']); B[i] = q[1][c:c + m]; c += m
        own.append(G.scores(p, y, np.concatenate(B), preds[0][2]))
    res['ieee'] = {'samples': len(T), 'major_share': float((np.array(y) > G.MAJOR).mean()), 'gnn': G.avg([G.scores(p[0], y, p[1], p[2]) for p in preds]), 'gbm': G.scores(G.train_gbm(rows, T), y),
                   'mean': G.scores([float(np.mean([r['lost'] for r in rows]))] * len(T), y), 'bus_gbm': nb['gbm'], 'bus_hops': nb['hops'], 'gnn_trained_on_it': G.avg(own)}
    print('ieee118', json.dumps(res['ieee']), f'{time.time() - t0:.0f} s', flush=True)
    save()


def variant(name):
    t0 = time.time(); use(VARIANTS[name]); gv = [G.to_graph(r) for r in G.load()]
    pool = {s: ([], [], [], []) for s in range(SEEDS)}; folds = []
    for fold in G.UNSEEN:
        tr = [g for g in gv if g['region'] not in fold]; te = [g for g in gv if g['region'] in fold]; y = [g['y'] for g in te]; f = []
        for s in range(SEEDS):
            p, q, ny = G.train_gnn(tr, te, seed=s)[:3]; f.append(G.scores(p, y, q, ny))
            for i, z in enumerate((p, y, q, ny)): pool[s][i].extend(z)
        folds.append({'held_out': '+'.join(fold), **G.avg(f)}); print(name, folds[-1], f'{time.time() - t0:.0f} s', flush=True)
    r = {'pooled': G.avg([G.scores(*pool[s]) for s in pool]), 'folds': folds}
    (G.HERE / 'data' / f'cascade_variant_{name}.json').write_text(json.dumps(r)); print(name, r['pooled'], flush=True)


def merge():
    f = OUT / 'cascade_review.json'; res = json.loads(f.read_text())
    res['variants'] = {n: json.loads(p.read_text()) for n in VARIANTS if (p := G.HERE / 'data' / f'cascade_variant_{n}.json').exists()}
    f.write_text(json.dumps(res, indent=1)); print({k: v['pooled'] for k, v in res['variants'].items()})


def site():
    r = json.loads((OUT / 'cascade_review.json').read_text())['study']
    nb = lambda f: {k: round(f[f'bus_{k}'], 3) for k in ('hops', 'gbm', 'hybrid')}
    part = lambda f: {**{k: f[k] for k in ('mean', 'gbm', 'gnn')}, 'node_baselines': nb(f)}
    out = {'n': r['n'], 'grids': list(r['per_grid']), 'per_grid': r['per_grid'], 'major_share': round(r['major_share'], 3), 'seeds': SEEDS, 'splits': {
        'random': part(r['random']), 'unseen': {**part(r['unseen']), 'folds': [{'held_out': f['held_out'].split('+'), 'samples': f['samples'], **part(f)} for f in r['folds']]}}}
    f = G.HERE / 'runs' / 'gnn' / 'results.json'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    if len(sys.argv) > 2: variant(sys.argv[2])
    elif len(sys.argv) > 1: {'merge': merge, 'site': site}[sys.argv[1]]()
    else: main()
