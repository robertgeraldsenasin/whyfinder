"""Recency-weighted co-occurrence (ADR-0020).

The split is by time, so the games people play next look more like what was played lately than
what was played in 2012. Each training interaction gets a weight that halves every `h` days of age,

    w_ui = 0.5^(age_ui / h),   rescaled so the mean weight is 1,

and the Gram matrix that EASE^R and the co-play edges are built from becomes

    G_ij = Σ_u √(w_ui · w_uj)        (so G_ii = Σ_u w_ui, and tr G = number of interactions).

A pair of plays counts in full when both are recent and fades as either one ages. Rescaling to a
mean of 1 keeps tr G equal to the unweighted Gram's, so λ keeps its meaning. Nothing changes at
scoring time: s_u = x_u M is still a sum over the user's games, so attributions stay exact.
Ages are measured from the newest training interaction, never from the wall clock.
"""

from __future__ import annotations

import numpy as np
import scipy.sparse as sp


def recency_weights(age_days: np.ndarray, half_life: float) -> np.ndarray:
    """w = 0.5^(age/h) rescaled to mean 1. A missing age (NaN) gets the neutral weight 1.

    Pure: `age_days` is not modified. Raises ValueError for h ≤ 0 or a negative age.
    """
    if not half_life > 0:
        raise ValueError("half_life must be positive")
    ages = np.asarray(age_days, dtype=np.float64)
    known = ~np.isnan(ages)
    if np.any(ages[known] < 0):
        raise ValueError("ages must be non-negative (measured back from the newest interaction)")
    raw = np.exp2(-ages[known] / half_life)
    weights = np.ones(ages.shape, dtype=np.float64)
    if raw.size:
        weights[known] = raw / raw.mean()
    return weights


def weighted_gram(X: sp.csr_matrix, weights: np.ndarray) -> np.ndarray:
    """G_ij = Σ_u √(w_ui·w_uj) over the pattern of X, with `weights` aligned to X.data (dense).

    With every weight 1 this is the plain co-occurrence count XᵀX on the binary pattern.
    Pure: X is not modified. Raises ValueError if the weights do not match X's entries or are
    negative.
    """
    if X.ndim != 2:
        raise ValueError("X must be a matrix")
    csr = sp.csr_matrix(X)
    w = np.asarray(weights, dtype=np.float64)
    if w.shape != (csr.nnz,):
        raise ValueError(f"need one weight per stored entry: {w.shape} vs ({csr.nnz},)")
    if np.any(w < 0) or not np.all(np.isfinite(w)):
        raise ValueError("weights must be finite and non-negative")
    root = sp.csr_matrix((np.sqrt(w), csr.indices.copy(), csr.indptr.copy()), shape=csr.shape)
    return np.asarray((root.T @ root).toarray(), dtype=np.float64)
