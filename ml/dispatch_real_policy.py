"""Does the learned policy recover when it is trained on recorded days? (see ml/dispatch_real.py)

The published policy is refined by PPO on the training year (every fifth day kept aside to choose the version), then
tested once on the test year. Also: the published policy with negative Victorian prices removed.

Usage:  python ml/dispatch_real_policy.py [iterations]     -> adds 'policy' to docs/results/dispatch_real.json
"""
import json
import sys
import time

import numpy as np
import torch

import dispatch as D
import dispatch_real as R

if __name__ == '__main__':
    torch.set_num_threads(3); t0 = time.time(); it = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    d = R.build()[0]; yr = np.array([x < '2025-11' for x in d['date']]); tr, te = R.pick(d, yr), R.pick(d, ~yr); n = len(tr['L']); keep = np.arange(n) % 5 == 0
    fit = np.where(~keep)[0]; val = R.pick(tr, keep); ck = torch.load(D.HERE / 'data' / 'dispatch_ppo_bc.pt'); runs = []; old = D.Policy(); old.load_state_dict(ck)
    ix = np.minimum(np.arange(D.T)[:, None] + np.arange(D.K), D.T - 1)
    pos = {**te, 'price': np.clip(te['price'], 0, None)}; pos['eP'] = np.clip(te['price'][:, ix] + te['eP'], 0, None) - pos['price'][:, ix]
    np.save(D.HERE / 'data' / 'dispatch_pos_ppo.npy', D.run(pos, D.ppo_policy(old))['total'])
    sy = D.make_days(np.arange(1, 101)); low = float(((sy['L'] - sy['R']).max(1) < 700).mean() * 100)
    D.make_days = lambda s: R.pick(tr, np.random.default_rng(int(s[0])).choice(fit, len(s)))
    net = D.Policy(); net.load_state_dict(ck); net, _ = D.train_ppo(it, net=net, lr=1e-4, logstd=-1.6, critic_warm=15, val=val, seed0=8_000_000)
    torch.save(net.state_dict(), D.HERE / 'data' / 'dispatch_ppo_real.pt')
    print('validation', D.evaluate(old, val), D.evaluate(net, val), f'{time.time() - t0:.0f} s', flush=True)
    np.save(D.HERE / 'data' / 'dispatch_real_ppo.npy', D.run(te, D.ppo_policy(net))['total']); np.save(D.HERE / 'data' / 'dispatch_real_old.npy', D.run(te, D.ppo_policy(old))['total'])
    m, p = np.concatenate(R.Parallel(2)(R.delayed(R.total)(R.pick(x, c), 'mpc') for x in (te, pos) for c in np.array_split(np.arange(len(te['L'])), 2)), 1)[0].reshape(2, -1)
    g = np.load(D.HERE / 'data' / 'dispatch_pos_ppo.npy'); a = np.load(D.HERE / 'data' / 'dispatch_real_ppo.npy')
    J = json.loads(R.OUT.read_text()); fl = J['real']['perfect']['cost_M']
    J['policy'] = {'refined_on_real': {'iterations': it, 'cost_M': round(float(a.mean() / 1e6), 4), 'over_floor_pct': round(float(a.mean() / 1e6 / fl - 1) * 100, 2), 'saving_vs_mpc_k': R.boot(m - a), 'better_days': int((a < m - 1).sum())},
                   'no_negative_prices': {'mpc_cost_M': round(float(p.mean() / 1e6), 4), 'policy_cost_M': round(float(g.mean() / 1e6), 4), 'saving_vs_mpc_k': R.boot(p - g)},
                   'days_peak_below_700_pct': {'real': round(float(((te['L'] - te['R']).max(1) < 700).mean() * 100), 1), 'synthetic': round(low, 1)}}
    R.OUT.write_text(json.dumps(J, indent=1)); print(json.dumps(J['policy'], indent=1), f'{time.time() - t0:.0f} s')
