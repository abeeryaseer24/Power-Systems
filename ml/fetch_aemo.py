"""Recorded South Australian operation from AEMO's public archive (nemweb.com.au, MMSDM), for ml/dispatch_real.py.

Per month, five tables are downloaded, cut to the needed region and columns, and the archive is discarded:
  DISPATCHREGIONSUM          SA1 demand, available wind and solar (5 min)
  TRADINGPRICE               VIC1 spot price (5 min)
  ROOFTOP_PV_ACTUAL          SA1 rooftop solar (30 min; description only)
  PREDISPATCHREGIONSUM ALL   every half-hourly forecast run for SA1: demand, available wind and solar
  PREDISPATCHPRICE ALL       every half-hourly forecast run of the VIC1 price

Usage:  ml/.venv/Scripts/python ml/fetch_aemo.py 2024-11 2026-10      -> ml/data/aemo/<table>-<yyyymm>.csv
"""
import csv
import io
import pathlib
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

OUT = pathlib.Path(__file__).parent / 'data' / 'aemo'
BASE = 'https://nemweb.com.au/Data_Archive/Wholesale_Electricity/MMSDM/{y}/MMSDM_{y}_{m:02d}/MMSDM_Historical_Data_SQLLoader/{d}/PUBLIC_ARCHIVE%23{t}%23FILE01%23{y}{m:02d}010000.zip'
RUN = ['PREDISPATCHSEQNO', 'DATETIME', 'LASTCHANGED', 'INTERVENTION']
TABLES = {
    'dispatch': ('DATA', 'DISPATCHREGIONSUM', 'SA1', ['SETTLEMENTDATE', 'INTERVENTION', 'TOTALDEMAND', 'SS_SOLAR_UIGF', 'SS_WIND_UIGF', 'NETINTERCHANGE']),
    'price': ('DATA', 'TRADINGPRICE', 'VIC1', ['SETTLEMENTDATE', 'RRP']),
    'rooftop': ('DATA', 'ROOFTOP_PV_ACTUAL', 'SA1', ['INTERVAL_DATETIME', 'POWER', 'TYPE']),
    'fc_region': ('PREDISP_ALL_DATA', 'PREDISPATCHREGIONSUM%23ALL', 'SA1', RUN + ['TOTALDEMAND', 'SS_SOLAR_UIGF', 'SS_WIND_UIGF']),
    'fc_price': ('PREDISP_ALL_DATA', 'PREDISPATCHPRICE%23ALL', 'VIC1', RUN + ['RRP']),
}


def get(job):
    y, m, name = job; d, t, reg, cols = TABLES[name]; f = OUT / f'{name}-{y}{m:02d}.csv'
    if f.exists(): return
    tmp = f.with_suffix('.zip')
    with urllib.request.urlopen(BASE.format(y=y, m=m, d=d, t=t), timeout=120) as r, open(tmp, 'wb') as o:
        while b := r.read(1 << 20): o.write(b)
    part = f.with_suffix('.part'); n = 0
    with zipfile.ZipFile(tmp) as z, z.open(z.namelist()[0]) as h, open(part, 'w', newline='') as o:
        w = csv.writer(o); w.writerow(cols); ix = None
        for line in io.TextIOWrapper(h, 'utf8'):
            if line[0] == 'I': ix = [(c := next(csv.reader([line]))).index(k) for k in cols]
            elif line[0] == 'D' and f',{reg},' in line:
                v = next(csv.reader([line])); w.writerow([v[i] for i in ix]); n += 1
    size = tmp.stat().st_size; tmp.unlink(); part.replace(f); print(f.name, n, 'rows', f'{size / 1e6:.0f} MB', flush=True)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    (y0, m0), (y1, m1) = ([int(v) for v in a.split('-')] for a in sys.argv[1:3])
    months = [(k // 12, k % 12 + 1) for k in range(y0 * 12 + m0 - 1, y1 * 12 + m1)]
    def safe(j):
        for _ in range(3):
            try: return get(j)
            except Exception as e: err = e
        print('FAILED', j, repr(err), flush=True)
    with ThreadPoolExecutor(4) as p: list(p.map(safe, [(y, m, t) for t in ('fc_region', 'dispatch', 'price', 'rooftop', 'fc_price') for y, m in months]))
    print('done', len(list(OUT.glob('*.csv'))), 'files')
