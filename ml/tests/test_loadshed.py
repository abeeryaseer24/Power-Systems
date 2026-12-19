"""Helpers of the Bangladesh load-shedding study (ml/loadshed.py)."""
import numpy as np
import pandas as pd
import pytest

import loadshed as L


def test_in_windows_marks_only_days_inside_a_window():
    dates = pd.to_datetime(['2025-03-01', '2025-03-02', '2025-03-30', '2025-03-31']).strftime('%Y-%m-%d')
    out = L.in_windows(dates, [('2025-03-02', '2025-03-30')])
    assert out.tolist() == [0, 1, 1, 0]


def test_in_windows_combines_several_windows():
    dates = pd.to_datetime(['2025-01-01', '2025-06-10', '2025-09-01']).strftime('%Y-%m-%d')
    out = L.in_windows(dates, [('2025-01-01', '2025-01-02'), ('2025-06-05', '2025-06-14')])
    assert out.tolist() == [1, 1, 0]


def test_block_bootstrap_is_repeatable_and_contains_the_mean():
    rng = np.random.default_rng(3)
    a, b = rng.normal(10, 2, 120), rng.normal(11, 2, 120)
    first = L.block_boot(a, b, n=400)
    assert first == L.block_boot(a, b, n=400)
    mean, low, high = first
    assert mean == pytest.approx(np.mean(a - b))
    assert low < mean < high


def test_block_bootstrap_excludes_zero_for_a_clear_gap():
    a = np.full(100, 5.0) + np.random.default_rng(0).normal(0, 0.1, 100)
    b = np.zeros(100)
    _, low, high = L.block_boot(a, b, n=300)
    assert low > 0 and high > 0


def test_block_bootstrap_interval_straddles_zero_for_no_gap():
    x = np.random.default_rng(1).normal(0, 1, 140)
    y = np.random.default_rng(2).normal(0, 1, 140)
    _, low, high = L.block_boot(x, y, n=400)
    assert low < 0 < high
