from __future__ import annotations

import numpy as np
import pytest
import scipy.sparse as sp

from whyfinder.core.baselines import gram
from whyfinder.core.ease import ease
from whyfinder.core.recency import recency_weights, weighted_gram


def random_matrix(m: int, n: int, density: float, seed: int) -> sp.csr_matrix:
    rng = np.random.default_rng(seed)
    X = sp.random(m, n, density=density, random_state=rng, format="csr")
    X.data = 1.0 + rng.random(X.nnz) * 4.0
    return X


def test_a_weight_halves_every_half_life_and_the_mean_is_one() -> None:
    ages = np.array([0.0, 180.0, 360.0, 90.0])
    w = recency_weights(ages, 180.0)
    assert w.mean() == pytest.approx(1.0)
    assert w[0] / w[1] == pytest.approx(2.0)
    assert w[1] / w[2] == pytest.approx(2.0)
    assert w[0] / w[3] == pytest.approx(np.sqrt(2.0))
    assert ages.tolist() == [0.0, 180.0, 360.0, 90.0]  # input untouched


def test_equal_ages_give_equal_weights_and_missing_ages_are_neutral() -> None:
    assert recency_weights(np.full(5, 42.0), 30.0).tolist() == [1.0] * 5
    w = recency_weights(np.array([0.0, np.nan, 30.0]), 30.0)
    assert w[1] == 1.0
    assert w[[0, 2]].mean() == pytest.approx(1.0)
    assert recency_weights(np.array([np.nan, np.nan]), 30.0).tolist() == [1.0, 1.0]
    assert recency_weights(np.zeros(0), 30.0).size == 0


def test_recency_weights_reject_a_bad_half_life_or_a_negative_age() -> None:
    with pytest.raises(ValueError, match="half_life"):
        recency_weights(np.array([1.0]), 0.0)
    with pytest.raises(ValueError, match="half_life"):
        recency_weights(np.array([1.0]), float("nan"))
    with pytest.raises(ValueError, match="non-negative"):
        recency_weights(np.array([1.0, -2.0]), 30.0)


def test_weighted_gram_matches_the_definition_on_a_brute_force_oracle() -> None:
    X = random_matrix(60, 25, 0.2, seed=7)
    w = np.random.default_rng(8).random(X.nnz) * 3.0
    G = weighted_gram(X, w)
    dense = np.zeros(X.shape)
    for u in range(X.shape[0]):
        for k in range(X.indptr[u], X.indptr[u + 1]):
            dense[u, X.indices[k]] = w[k]
    oracle = np.zeros((X.shape[1], X.shape[1]))
    for u in range(X.shape[0]):
        for i in range(X.shape[1]):
            for j in range(X.shape[1]):
                if dense[u, i] > 0 and dense[u, j] > 0:
                    oracle[i, j] += np.sqrt(dense[u, i] * dense[u, j])
    np.testing.assert_allclose(G, oracle, rtol=0, atol=1e-12)
    np.testing.assert_allclose(G, G.T, rtol=0, atol=0)
    np.testing.assert_allclose(np.diag(G), np.asarray(dense.sum(axis=0)).ravel(), atol=1e-12)


def test_unit_weights_give_the_plain_co_occurrence_counts() -> None:
    X = random_matrix(200, 40, 0.1, seed=3)
    before = X.data.copy()
    np.testing.assert_array_equal(weighted_gram(X, np.ones(X.nnz)), gram(X))
    np.testing.assert_array_equal(X.data, before)  # input untouched


def test_mean_one_weights_keep_the_trace_so_lambda_keeps_its_meaning() -> None:
    X = random_matrix(300, 30, 0.1, seed=11)
    ages = np.random.default_rng(12).random(X.nnz) * 1000.0
    G = weighted_gram(X, recency_weights(ages, 180.0))
    assert np.trace(G) == pytest.approx(float(X.nnz))
    B = ease(G, 50.0)  # still symmetric PSD + λI: EASE^R accepts it
    assert np.all(np.diag(B) == 0.0)


def test_recent_co_play_outweighs_old_co_play() -> None:
    # Users 0-1 played games 0 and 1 long ago; users 2-3 played games 0 and 2 just now.
    X = sp.csr_matrix(np.array([[1, 1, 0], [1, 1, 0], [1, 0, 1], [1, 0, 1]], dtype=np.float64))
    ages = np.array([700.0, 700.0, 700.0, 700.0, 0.0, 0.0, 0.0, 0.0])  # CSR order: row by row
    G = weighted_gram(X, recency_weights(ages, 180.0))
    assert gram(X)[0, 1] == gram(X)[0, 2]
    assert G[0, 2] > 10 * G[0, 1]


def test_weighted_gram_rejects_misaligned_or_bad_weights() -> None:
    X = sp.csr_matrix(np.array([[1.0, 0.0], [1.0, 1.0]]))
    with pytest.raises(ValueError, match="one weight per stored entry"):
        weighted_gram(X, np.ones(2))
    with pytest.raises(ValueError, match="non-negative"):
        weighted_gram(X, np.array([1.0, -1.0, 1.0]))
    with pytest.raises(ValueError, match="non-negative"):
        weighted_gram(X, np.array([1.0, np.inf, 1.0]))
