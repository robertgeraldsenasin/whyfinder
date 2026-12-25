"""The demo slice (ADR-0015): the most-played games with everything the browser engine needs.

The slice holds aggregates only: the co-play Gram matrix over the slice's games, game metadata and
a 2-D layout for the star map. No user rows, no review text. With `recency.half_life_days` set, G is
the recency-weighted co-occurrence of ADR-0020, G_ij = Σ_u √(w_ui·w_uj), rounded to 0.1 to keep the
file small; both engines build their model from the rounded values, so they still agree exactly.
Without it, G = XᵀX on the binary train interactions (counts).

G is stored as its packed upper triangle, row by row: entries (0,0), (0,1), …, (0,n−1), (1,1), …
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import scipy.sparse as sp

from whyfinder.core.recency import recency_weights, weighted_gram
from whyfinder.data.features import interaction_ages

#: 2: G may be recency-weighted, with fractional entries (ADR-0020, #98).
SLICE_VERSION = 2


def top_games(train: pd.DataFrame, n_games: int) -> pd.DataFrame:
    """The `n_games` games with the most train interactions; ties by game ID; sorted by ID."""
    if n_games < 2:
        raise ValueError("a slice needs at least 2 games")
    counts = train.groupby("game").size().rename("train_count").reset_index()
    counts = counts.sort_values(["train_count", "game"], ascending=[False, True], kind="mergesort")
    return counts.head(n_games).sort_values("game", kind="mergesort").reset_index(drop=True)


def gram(
    train: pd.DataFrame, games: np.ndarray, half_life: float | None = None
) -> tuple[np.ndarray, int]:
    """G over `games`, and the number of users involved: XᵀX on binary X (int64 counts), or with
    `half_life` the recency-weighted G of ADR-0020 rounded to 0.1 (float64), ages counted back from
    the newest interaction in `train`, which then needs a `date` column."""
    columns = ["user", "game"] + (["date"] if half_life is not None else [])
    rows = train.loc[train["game"].isin(games.tolist()), columns].drop_duplicates(["user", "game"])
    users, user_index = np.unique(rows["user"].to_numpy(), return_inverse=True)
    col = pd.Series(np.arange(len(games)), index=games).loc[rows["game"].to_numpy()].to_numpy()
    if half_life is None:
        X = sp.csr_matrix(
            (np.ones(len(rows), dtype=np.int64), (user_index, col)), shape=(len(users), len(games))
        )
        return (X.T @ X).toarray().astype(np.int64), len(users)
    order = np.lexsort((col, user_index))  # CSR order: by user, then game
    ones: np.ndarray = np.ones(len(rows), dtype=np.float64)
    r: np.ndarray = user_index[order]
    c: np.ndarray = col[order]
    X = sp.csr_matrix((ones, (r, c)), shape=(len(users), len(games)))
    X.sort_indices()
    ages = interaction_ages(train, rows)[order]
    G = weighted_gram(X, recency_weights(ages, half_life))
    return np.round(G, 1), len(users)


def pack_upper(G: np.ndarray) -> list[int | float]:
    """Row-major upper triangle including the diagonal; whole numbers as ints (shorter JSON)."""
    rows, cols = np.triu_indices(G.shape[0])
    values = G[rows, cols]
    if np.issubdtype(values.dtype, np.integer):
        return [int(v) for v in values]
    return [int(v) if float(v).is_integer() else float(v) for v in values]


def unpack_upper(packed: list[int | float], n: int) -> np.ndarray:
    """Inverse of `pack_upper`: the full symmetric matrix (float64)."""
    if len(packed) != n * (n + 1) // 2:
        raise ValueError(f"packed length {len(packed)} does not fit n={n}")
    G = np.zeros((n, n), dtype=np.float64)
    rows, cols = np.triu_indices(n)
    G[rows, cols] = packed
    G[cols, rows] = packed
    return G


def cosine(G: np.ndarray) -> np.ndarray:
    """Co-play cosine S_ij = G_ij / √(G_ii G_jj), zero diagonal."""
    d = np.sqrt(np.maximum(np.diag(G).astype(np.float64), 1.0))
    S = G / np.outer(d, d)
    np.fill_diagonal(S, 0.0)
    return np.asarray(S, dtype=np.float64)


def layout(S: np.ndarray, *, neighbors: int, iterations: int) -> np.ndarray:
    """Deterministic 2-D positions in [0.04, 0.96]² where co-played games sit close together.

    Spectral start (two leading non-trivial eigenvectors of the normalised similarity, signs fixed),
    then force-directed refinement: springs to each game's `neighbors` most similar games, soft
    repulsion between all pairs, a step size that cools linearly. No randomness.
    """
    n = S.shape[0]
    if n < 3:
        few: np.ndarray = np.tile([0.5, 0.5], (n, 1)) + np.arange(n)[:, None] * [0.1, 0.0]
        return few
    degree = np.maximum(S.sum(axis=1), 1e-12)
    norm = S / np.sqrt(np.outer(degree, degree))
    _, vectors = np.linalg.eigh(norm)
    pos = vectors[:, -3:-1][:, ::-1].copy()
    for k in range(2):
        pivot = int(np.argmax(np.abs(pos[:, k])))
        if pos[pivot, k] < 0:
            pos[:, k] = -pos[:, k]
    pos = (pos - pos.mean(axis=0)) / (pos.std(axis=0) + 1e-12)

    k = min(neighbors, n - 1)
    order = np.argsort(-S, axis=1, kind="stable")[:, :k]
    springs = np.zeros_like(S)
    rows = np.repeat(np.arange(n), k)
    springs[rows, order.ravel()] = S[rows, order.ravel()]
    springs = np.maximum(springs, springs.T)
    springs /= springs.max() if springs.max() > 0 else 1.0

    ideal = 1.0 / np.sqrt(n)
    for step in range(iterations):
        delta = pos[:, None, :] - pos[None, :, :]
        dist2 = (delta**2).sum(axis=2) + 1e-4
        repulse = (ideal**2 / dist2)[:, :, None] * delta
        attract = -(springs * np.sqrt(dist2) / ideal)[:, :, None] * delta
        force = (repulse + attract).sum(axis=1)
        length = np.linalg.norm(force, axis=1, keepdims=True) + 1e-12
        temperature = 0.1 * (1.0 - step / iterations) + 0.002
        pos = pos + force / length * np.minimum(length, temperature)

    lo, hi = np.percentile(pos, 1, axis=0), np.percentile(pos, 99, axis=0)
    pos = np.clip((pos - lo) / np.maximum(hi - lo, 1e-12), 0.0, 1.0)
    return np.asarray(0.04 + 0.92 * pos, dtype=np.float64)


def _clean_value(value: object) -> Any:
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
        return None
    return value


def demo_slice(
    train: pd.DataFrame,
    games: pd.DataFrame,
    *,
    n_games: int,
    tags_per_game: int,
    neighbors: int,
    iterations: int,
    split: dict[str, Any],
    half_life: float | None = None,
    source: str = "UCSD McAuley Lab Steam datasets (Version 2 reviews), train split only",
) -> dict[str, Any]:
    """Build the slice as a JSON-ready dict."""
    top = top_games(train, n_games)
    ids = top["game"].to_numpy()
    G, n_users = gram(train, ids, half_life)
    S = cosine(G)
    pos = layout(S, neighbors=neighbors, iterations=iterations)
    meta = games.set_index("game").loc[ids]
    plays = top["train_count"].to_numpy(dtype=np.int64)
    records = []
    for i, game in enumerate(ids):
        row = meta.loc[game]
        year = _clean_value(row.get("release_year"))
        price = _clean_value(row.get("price"))
        records.append(
            {
                "id": int(game),
                "title": str(row["title"]),
                "developer": _clean_value(row.get("developer")),
                "publisher": _clean_value(row.get("publisher")),
                "tags": [str(t) for t in list(row.get("tags", []))[:tags_per_game]],
                "genres": [str(t) for t in list(row.get("genres", []))],
                "year": int(year) if year is not None else None,
                "price": round(float(price), 2) if price is not None else None,
                "plays": int(plays[i]),
                "x": round(float(pos[i, 0]), 5),
                "y": round(float(pos[i, 1]), 5),
            }
        )
    return {
        "version": SLICE_VERSION,
        "source": source,
        "split": {"t1": split.get("t1"), "method": split.get("method")},
        "users": n_users,
        "recency": {"half_life_days": half_life},
        "games": records,
        "gram": {"n": len(ids), "packed_upper": pack_upper(G)},
    }
