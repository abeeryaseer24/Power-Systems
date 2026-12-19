"""The backtest files the site ships must be self consistent. These read the committed JSON, so they need no raw data."""
import json
import pathlib

import pytest

DATA = pathlib.Path(__file__).resolve().parents[2] / 'public' / 'data'


@pytest.fixture(scope='module')
def gb():
    return json.loads((DATA / 'forecast' / 'gb_backtest.json').read_text(encoding='utf8'))


@pytest.fixture(scope='module')
def bd():
    return json.loads((DATA / 'loadshed' / 'bd_backtest.json').read_text(encoding='utf8'))


def test_gb_forecast_errors_are_positive_and_ordered(gb):
    r = gb['results']
    assert all(v > 0 for v in r['MAE_MW'].values())
    # a model that sees the weather must beat copying demand from two days ago
    assert r['MAE_MW']['point'] < r['MAE_MW']['lag_d2']
    assert r['MAE_MW']['point'] < r['MAE_MW']['lag_d7']


def test_gb_quantiles_are_ordered_by_pinball_not_negative(gb):
    assert all(v > 0 for v in gb['results']['pinball_MW'].values())
    assert 0 < gb['results']['coverage_10_90'] < 1
    assert gb['results']['calibration']['coverage_calibrated'] > gb['results']['calibration']['coverage_raw']


def test_gb_test_window_is_after_training_cut(gb):
    assert gb['results']['from'] >= '2024-01-01'


def test_bd_load_shed_counts_are_consistent(bd):
    r = bd['results']
    assert 0 < r['days_severe'] <= r['days_with_shed'] <= r['test_days']
    assert r['from'] >= '2025-07-01'
    assert r['from'] <= r['to']


def test_bd_errors_are_positive_and_rmse_exceeds_mae(bd):
    r = bd['results']
    for name, mae in r['MAE_MW'].items():
        assert mae > 0
        assert r['RMSE_MW'][name] >= mae
