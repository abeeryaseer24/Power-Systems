"""Archived weather forecasts for the Bangladesh load-shedding backtest.

weather_bd.csv (loadshed_long.py) is ERA5: what the weather turned out to be. A forecaster at 11:00 does not have
that for the target day. This script stores what was forecast one and two days ahead (Open-Meteo previous-runs
API), as daily maxima averaged over the same four cities:

  ml/data/pgcb_hourly/weather_bd_fc.csv    date, tmax_d1, rh_d1, tmax_d2, rh_d2

The archive starts in early 2024 for the default model blend; earlier days are absent, not filled.
Usage:  ml/.venv/Scripts/python ml/fetch_weather_bd.py
"""
import json
import time
import urllib.parse
import urllib.request

import pandas as pd

from loadshed_long import CITIES, DATA

OUT = DATA / 'pgcb_hourly' / 'weather_bd_fc.csv'
BASE = 'https://previous-runs-api.open-meteo.com/v1/forecast'


def get(url):
    for k in range(4):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'blackstart-research/0.1'}), timeout=120))
        except Exception as e:
            print('retry', k, e); time.sleep(10 * (k + 1))
    raise RuntimeError(url)


def main():
    v = [f'{a}_previous_day{k}' for a in ('temperature_2m', 'relative_humidity_2m') for k in (1, 2)]
    parts = []
    for name, la, lo in CITIES:
        q = {'latitude': la, 'longitude': lo, 'start_date': '2024-01-01', 'end_date': '2026-11-21', 'timezone': 'Asia/Dhaka', 'hourly': ','.join(v)}
        h = pd.DataFrame(get(BASE + '?' + urllib.parse.urlencode(q))['hourly'])
        g = h.groupby(pd.to_datetime(h.time).dt.normalize())
        full = g[v].count() >= 20  # a day counts only if (almost) all its hours are archived
        parts.append(pd.DataFrame({'tmax_d1': g[v[0]].max().where(full[v[0]]), 'tmax_d2': g[v[1]].max().where(full[v[1]]),
                                   'rh_d1': g[v[2]].mean().where(full[v[2]]), 'rh_d2': g[v[3]].mean().where(full[v[3]])}))
        print(name, parts[-1].notna().sum().to_dict())
    m = sum(parts) / len(parts)
    m.to_csv(OUT, index_label='date')
    e = pd.read_csv(DATA / 'pgcb_hourly' / 'weather_bd.csv', parse_dates=['date']).set_index('date')
    j = m.join(e, how='inner').dropna()
    for k in (1, 2):
        d = j[f'tmax_d{k}'] - j.tmax
        print(f'day-{k} forecast of tmax against ERA5: {len(j)} days, bias {d.mean():+.2f}, MAE {d.abs().mean():.2f} C')
    print(m.dropna().index.min(), m.dropna().index.max())


if __name__ == '__main__':
    main()
