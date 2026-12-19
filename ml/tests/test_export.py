"""The compact tree format sent to the browser (ml/export.py) must give the same answers as LightGBM."""
import lightgbm as lgb
import numpy as np
import pytest

import export as E


def evaluate(trees, x):
    """The same walk the TypeScript code does: arrays feat, thr, left, right, val per tree."""
    total = 0.0
    for feat, thr, left, right, val in trees:
        i = 0
        while True:
            f = feat[i]
            if f == -1:
                total += val[i]
                break
            if f <= -2:
                f = -2 - f
            i = left[i] if x[f] <= thr[i] else right[i]
    return total


@pytest.fixture(scope='module')
def booster_and_data():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 4)) * [1, 10, 100, 1000]
    y = 3000 + 40 * X[:, 0] + 2 * X[:, 1] + 0.5 * X[:, 2] + rng.normal(0, 30, 400)
    m = lgb.LGBMRegressor(n_estimators=12, num_leaves=8, min_child_samples=10, learning_rate=0.2, verbose=-1)
    m.fit(X, y)
    return m, X


def test_compact_trees_match_lightgbm_predictions(booster_and_data):
    m, X = booster_and_data
    trees = E.compact(m.booster_)
    assert len(trees) == 12
    expected = m.predict(X[:60])
    got = np.array([evaluate(trees, x) for x in X[:60]])
    # leaves are rounded to 0.1, so allow 0.05 per tree
    assert np.abs(got - expected).max() < 0.06 * len(trees)


def test_every_tree_has_equal_length_arrays(booster_and_data):
    m, _ = booster_and_data
    for tree in E.compact(m.booster_):
        assert len({len(a) for a in tree}) == 1


def test_leaves_are_marked_with_minus_one(booster_and_data):
    m, _ = booster_and_data
    for feat, thr, left, right, val in E.compact(m.booster_):
        leaves = [i for i, f in enumerate(feat) if f == -1]
        assert leaves and all(left[i] == -1 and right[i] == -1 for i in leaves)
