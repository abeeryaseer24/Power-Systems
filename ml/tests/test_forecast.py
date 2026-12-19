"""Features of the GB day-ahead demand model (ml/forecast.py) and its error measure."""
import numpy as np
import pandas as pd
import pytest

import forecast as F


def make_demand(days=12):
    """Complete half-hourly history, one row per settlement period, demand that encodes its own day number."""
    rows = []
    start = pd.Timestamp('2024-03-01')
    for i in range(days):
        date = start + pd.Timedelta(days=i)
        for sp in range(1, 49):
            rows.append({'date': date, 'sp': sp, 'ND': 20000 + 1000 * i + sp,
                         'EMBEDDED_SOLAR_CAPACITY': 15000.0, 'EMBEDDED_WIND_CAPACITY': 6000.0})
    d = pd.DataFrame(rows)
    local = d['date'].dt.tz_localize('Europe/London')
    d['t'] = local.dt.tz_convert('UTC') + pd.to_timedelta((d['sp'] - 1) * 30, unit='min')
    return d


def make_weather(d):
    idx = pd.DatetimeIndex(sorted(d['t'].unique()))
    return pd.DataFrame({'temperature_2m': 8.0, 'relative_humidity_2m': 70.0, 'wind_speed_10m': 5.0,
                         'cloud_cover': 50.0, 'shortwave_radiation': 100.0}, index=idx)


@pytest.fixture(scope='module')
def built():
    d = make_demand()
    w = make_weather(d)
    return F.build(d, w, w, hol={pd.Timestamp('2024-03-05')})


def test_pinball_loss_known_values():
    y = np.array([10.0, 10.0])
    assert F.pinball(y, np.array([10.0, 10.0]), 0.5) == 0
    # predicting 8 for a true 10 at the 0.9 quantile costs 0.9 * 2
    assert F.pinball(np.array([10.0]), np.array([8.0]), 0.9) == pytest.approx(1.8)
    # predicting 12 for a true 10 at the 0.9 quantile costs 0.1 * 2
    assert F.pinball(np.array([10.0]), np.array([12.0]), 0.9) == pytest.approx(0.2)


def test_demand_lags_look_back_two_days_and_a_week(built):
    row = built[(built['date'] == '2024-03-10') & (built['sp'] == 20)].iloc[0]
    two_days = built[(built['date'] == '2024-03-08') & (built['sp'] == 20)].iloc[0]['ND']
    week = built[(built['date'] == '2024-03-03') & (built['sp'] == 20)].iloc[0]['ND']
    assert row['lag_d2'] == two_days
    assert row['lag_d7'] == week


def test_day_averages_never_include_the_target_day_or_the_day_before(built):
    row = built[(built['date'] == '2024-03-10') & (built['sp'] == 1)].iloc[0]
    day8 = built[built['date'] == '2024-03-08']['ND'].mean()
    assert row['mean_d2'] == pytest.approx(day8)


def test_morning_feature_uses_only_the_previous_days_first_sixteen_periods(built):
    row = built[(built['date'] == '2024-03-10') & (built['sp'] == 30)].iloc[0]
    prev = built[(built['date'] == '2024-03-09') & (built['sp'] <= 16)]['ND'].mean()
    assert row['morning_d1'] == pytest.approx(prev)


def test_calendar_flags(built):
    assert built[built['date'] == '2024-03-05']['holiday'].eq(1).all()
    assert built[built['date'] == '2024-03-06']['holiday'].eq(0).all()
    assert built['dow'].between(0, 6).all()


def test_changing_target_day_demand_leaves_its_own_features_unchanged():
    d = make_demand()
    w = make_weather(d)
    hol = set()
    before = F.build(d, w, w, hol)
    d2 = d.copy()
    d2.loc[(d2['date'] == '2024-03-10'), 'ND'] += 5000
    after = F.build(d2, w, w, hol)
    mask = lambda f: (f['date'] == '2024-03-10')
    for col in ('lag_d2', 'lag_d7', 'mean_d2', 'morning_d1'):
        assert before[mask(before)][col].equals(after[mask(after)][col]), col


def test_heating_and_cooling_degree_days():
    d = make_demand()
    w = make_weather(d)
    w['temperature_2m'] = 25.0
    hot = F.build(d, w, w, set())
    assert (hot['cdd'] == 5.0).all() and (hot['hdd'] == 0).all()
    w['temperature_2m'] = 10.0
    cold = F.build(d, w, w, set())
    assert (cold['hdd'] == 5.5).all() and (cold['cdd'] == 0).all()


def test_every_model_feature_is_produced(built):
    assert set(F.FEATURES) <= set(built.columns)
