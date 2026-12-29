"""The main numbers quoted in docs/*.md must match the result files. Reads committed files only."""
import json
import pathlib
import re
from decimal import ROUND_HALF_UP, Decimal

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCS, RES = ROOT / 'docs', ROOT / 'docs' / 'results'
text = lambda n: re.sub(r'[*`]', '', (DOCS / f'{n}.md').read_text(encoding='utf8')).replace('−', '-')
res = lambda n: json.loads((RES / f'{n}_review.json').read_text(encoding='utf8'))
GRIDS = json.loads((ROOT / 'public' / 'data' / 'regions' / 'index.json').read_text(encoding='utf8'))

one = lambda x: str(Decimal(str(x)).quantize(Decimal('0.1'), ROUND_HALF_UP))   # one decimal, halves up as in the text


def quoted(doc, *values):
    t = text(doc)
    missing = [v for v in values if v not in t]
    assert not missing, f'{doc}.md does not contain {missing}'


def test_grid_sizes():
    n = [len(json.loads((ROOT / 'public' / 'data' / 'regions' / f"{g['id']}.json").read_text(encoding='utf8'))['buses']) for g in GRIDS]
    assert len(n) == 17
    quoted('portfolio', f'from {min(n)} buses', f'to {max(n)} (Moscow)')


def test_demand_forecast():
    r = res('forecast'); s = r['scores']; c = r['coverage']
    quoted('portfolio', *[f"{s[k]['MAE']:,.0f} MW" for k in s], *[f"{s[k]['MAPE']:.2f} %" for k in s], f"{100 * c['all']:.0f} % of half-hours",
           f"{100 * c['season']['winter']['coverage']:.1f} % in winter", f"{100 * c['time']['12-16']['coverage']:.0f} % between")


def test_load_shedding():
    r = res('loadshed'); h, p = r['h1'], r['plan']
    for k in ('persist', 'twd', 'arx', 'twd+persist', 'twd+hub+persist'):
        quoted('loadshed-paper', f"{h['test']['scores'][k]['MAE']}", f"{r['h2']['test']['scores'][k]['MAE']}")
    quoted('loadshed-paper', f"{p['days']} of 508 days", *[f"{p['scores'][k]['MAE']}" for k in ('nldc', 'persist', 'avg2', 'm', 'mp', 'three')],
           f"{100 * h['interval']['scaled']['all']['coverage']:.1f} %", f"{100 * h['interval']['scaled']['severe']['coverage']:.1f} %", *[f"{r['zones']['MAE'][k]}" for k in r['zones']['MAE'] if k != 'model'])
    quoted('portfolio', f"{h['test']['scores']['twd+persist']['MAE']:.0f} MW", f"{h['test']['scores']['persist']['MAE']:.0f} MW")


def test_dispatch():
    r = res('dispatch'); a, b = r['A'], r['B']
    for e in ('0.5', '1.0', '1.5'):
        quoted('paper-dispatch', *[f"+{one(a[f'{w}@{e}']['over_floor_pct'])} %" for w in ('mpc', 'ppo_bc', 'mpc_value')])
    quoted('paper-dispatch', f"${one(b['learned']['saving_vs_milp_k'][0])} k (CI")
    quoted('portfolio', *[f"+{one(a[f'{w}@1.0']['over_floor_pct'])} %" for w in ('mpc', 'ppo_bc', 'mpc_value')])



def test_dispatch_on_recorded_days():
    r = json.loads((RES / 'dispatch_real.json').read_text(encoding='utf8')); a, p = r['real'], r['policy']['refined_on_real']; day = lambda v: f'${one(abs(v))} k'
    quoted('paper-dispatch', *[f"+{one(a[k]['over_floor_pct'])} %" for k in ('rule', 'mpc', 'mpc_value', 'mpc_value_real', 'ppo_bc', 'bc_real')], f"+{one(p['over_floor_pct'])} %",
           *[day(a[k]['saving_vs_mpc_k'][0]) for k in ('mpc_value', 'mpc_value_real', 'ppo_bc')], day(p['saving_vs_mpc_k'][0]), day(r['policy']['no_negative_prices']['saving_vs_mpc_k'][0]),
           day(r['units']['learned']['saving_vs_milp_k'][0]), *[day(c['ppo_bc']['saving_vs_mpc_k'][0]) for c in r['causes'].values()])



def test_power_flow():
    r = res('powerflow'); avg = lambda g, k: sum(q['unseen'][k]['loading_MAE_pct'] for q in r[g]['seeds']) / len(r[g]['seeds'])
    v = [f'{avg(g, k):.2f} %' for g in r for k in ('surrogate', 'graph', 'one_hot', 'dc')]
    quoted('paper-powerflow', *v, *[f"{100 * r[g]['stats']['unsolved'] / r[g]['stats']['N']:.1f} %" for g in r]); quoted('portfolio', *v)



def test_cascades():
    s = res('cascade')['study']; u, r = s['unseen'], s['random']
    quoted('portfolio', *[f"{one(q[k]['MAE_pct'])} %" for q in (u, r) for k in ('mean', 'gbm', 'gnn')], f"{u['bus_gbm']:.2f}", f"{u['gnn']['AUC_bus']:.2f}", f"better on {s['grid_mean']['gnn_better_on']} of 17")
    i = res('cascade')['ieee']; v = res('cascade')['variants']; assert len(v) == 4
    quoted('paper-cascades', *[f"{one(q[k]['MAE_pct'])} %" for q in (u, r) for k in ('mean', 'gbm')], *[f"{one(q['gnn']['MAE_pct'])} ± {one(q['gnn']['MAE_pct_sd'])} %" for q in (u, r, i)],
           *[f"{one(q['pooled']['MAE_pct'])} ± {one(q['pooled']['MAE_pct_sd'])} %" for q in v.values()], f"{one(i['gbm']['MAE_pct'])} %", f"better on {s['grid_mean']['gnn_better_on']} of 17")


@pytest.mark.parametrize('doc', ['portfolio', 'loadshed-paper', 'paper-powerflow', 'paper-dispatch', 'paper-cascades'])
def test_files_named_in_the_documents_exist(doc):
    t = (DOCS / f'{doc}.md').read_text(encoding='utf8')
    for f in set(re.findall(r'`((?:ml|src|docs|scripts|public|\.github)/[\w./-]+\.\w+)`', t)) | {f'docs/{x}' for x in re.findall(r'\]\((figures/[^)]+)\)', t)}:
        assert (ROOT / f).exists(), f'{doc}.md names {f}'
