"""IEEE 118- and 300-bus cases (MATPOWER files) in the simulator's region format.

Kept from the source: topology, series impedance, line charging, loads, generator capacity, base voltage.
Not kept: off-nominal transformer taps and phase shifts (the simulator has none), and bus reactive load (the
simulator uses its own power factor). Assumed, because the cases carry no usable values: line ratings, set to
1.5 times the base-case DC flow with a floor per voltage class, and plant type, by size.

Usage:  python ml/matpower.py      reads ml/data/matpower/case*.m, writes ml/data/matpower/ieee*.json
"""
import json
import pathlib
import re

import numpy as np

HERE = pathlib.Path(__file__).parent / 'data' / 'matpower'


def table(txt, name):
    body = re.search(r'mpc\.%s = \[(.*?)\];' % name, txt, re.S)[1]
    rows = [re.sub(r'%.*', '', r).strip().rstrip(';') for r in body.strip().split('\n')]
    return [[float(v) for v in r.split()] for r in rows if r]


def convert(n):
    txt = (HERE / f'case{n}.m').read_text()
    bus, gen, br = (table(txt, k) for k in ('bus', 'gen', 'branch'))
    ix = {int(b[0]): i for i, b in enumerate(bus)}
    N = len(bus)
    kv = np.array([b[9] for b in bus])
    br = [r for r in br if r[10] > 0]
    a, b = np.array([ix[int(r[0])] for r in br]), np.array([ix[int(r[1])] for r in br])
    x = np.array([max(1e-3, abs(r[3])) for r in br])
    load = np.array([max(0.0, r[2]) for r in bus])
    P = -load.copy()
    for g in gen:
        P[ix[int(g[0])]] += g[1]
    P -= P.sum() / N
    A = np.zeros((len(br), N)); A[np.arange(len(br)), a] = 1; A[np.arange(len(br)), b] = -1
    B = A.T @ (A / x[:, None]); th = np.zeros(N); th[1:] = np.linalg.solve(B[1:, 1:], P[1:])
    f = np.abs((A @ th) / x)
    floor = np.where(np.maximum(kv[a], kv[b]) >= 300, 500, np.where(np.maximum(kv[a], kv[b]) >= 100, 175, 60))
    ring = 2 * np.pi * np.arange(N) / N
    data = {
        'id': f'ieee{n}', 'city': f'IEEE {n}-bus', 'country': '', 'scope': 'Standard test case', 'freq': 60, 'center': [0, 0],
        'bbox': [0, 0, 1, 1], 'extent': 100, 'bounds': [-50, -50, 50, 50], 'demandMW': float(load.sum()),
        'ext': {'name': 'none', 'MW': 1, 'H': 0, 'hvdc': True, 'bus': int(np.argmax(kv))},
        'buses': [{'x': 40 * float(np.cos(t)), 'z': 40 * float(np.sin(t)), 'name': f'Bus {int(r[0])}', 'kv': float(r[9]), 'load': float(l)} for r, t, l in zip(bus, ring, load)],
        'branches': [{'a': int(i), 'b': int(j), 'kv': float(max(kv[i], kv[j])), 'circuits': 1, 'km': 10, 'x': float(xx), 'r': float(max(0, r[2])), 'bc': float(r[4]),
                      'mva': float(max(fl, 1.5 * ff)), 'pts': [[0, 0], [1, 1]]} for i, j, xx, r, fl, ff in zip(a, b, x, br, floor, f)],
        'plants': [{'name': f'G{k + 1}', 'kind': 'coal' if g[8] >= 300 else 'gas', 'mw': float(g[8]), 'bus': ix[int(g[0])], 'x': 0, 'z': 0} for k, g in enumerate(gen) if g[8] > 0 and g[1] > 0],
        'places': [], 'roads': [], 'coast': [], 'rivers': [], 'source': 'MATPOWER', 'built': '2026-12-28',
    }
    (HERE / f'ieee{n}.json').write_text(json.dumps(data))
    print(n, N, 'buses', len(br), 'lines', len(data['plants']), 'plants', round(load.sum()), 'MW load', round(sum(p['mw'] for p in data['plants'])), 'MW capacity')


for n in (118, 300):
    convert(n)
