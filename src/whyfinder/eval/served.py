"""How the served catalogue ranks on validation (ADR-0022), against popularity and trending.

The served model is the catalogue's truncated M, built offline. This scores it the way the demo does
before re-ranking (by score, owned games removed, ties by game ID) on validation users whose train
history and held-out games fall inside the catalogue, next to two baselines on the same users:
popularity (train players) and trending popularity (train players in the last `trending_days`
before the cut-off). Differences come with paired bootstrap intervals (ADR-0005).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import Any

import numpy as np

from whyfinder.eval import metrics
from whyfinder.eval.stats import bootstrap_indices, paired

Row = Callable[[int], tuple[np.ndarray, np.ndarray]]


def rank_scores(scores: np.ndarray, owned: set[int], game_ids: np.ndarray, n: int) -> list[int]:
    """The n best games by score (only positive scores count), owned removed, ties by game ID."""
    keep = scores > 0.0
    if owned:
        keep[list(owned)] = False
    candidates = np.flatnonzero(keep)
    order = np.lexsort((game_ids[candidates], -scores[candidates]))
    return [int(i) for i in candidates[order][:n]]


def rank_prior(prior: np.ndarray, owned: set[int], game_ids: np.ndarray, n: int) -> list[int]:
    """The n games with the largest prior (popularity), owned removed, ties by game ID."""
    order = np.lexsort((game_ids, -prior))
    out: list[int] = []
    for i in order:
        if int(i) not in owned:
            out.append(int(i))
            if len(out) == n:
                break
    return out


def evaluate_served(
    row: Row,
    game_ids: np.ndarray,
    histories: Sequence[Sequence[tuple[int, float]]],
    relevant: Sequence[set[int]],
    baselines: dict[str, np.ndarray],
    *,
    seed: int,
    resamples: int = 2000,
    margin: float = 0.0,
) -> dict[str, Any]:
    """Means, coverage and paired comparisons of the served model against each baseline."""
    n = len(game_ids)
    if len(histories) != len(relevant):
        raise ValueError("one set of held-out games per history")
    if not histories:
        raise ValueError("no users to evaluate")
    ranked: dict[str, list[list[int]]] = {"served": []}
    for name in baselines:
        ranked[name] = []
    cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for history in histories:
        scores = np.zeros(n)
        for j, x in history:
            if j not in cache:
                cache[j] = row(j)
            cols, values = cache[j]
            scores[cols] += x * values
        owned = {j for j, _ in history}
        ranked["served"].append(rank_scores(scores, owned, game_ids, 20))
        for name, prior in baselines.items():
            ranked[name].append(rank_prior(prior, owned, game_ids, 20))
    per_user = {
        name: {
            "ndcg_at_10": metrics.ndcg_at(lists, relevant, 10),
            "recall_at_20": metrics.recall_at(lists, relevant, 20),
        }
        for name, lists in ranked.items()
    }
    idx = bootstrap_indices(len(histories), resamples, seed)
    report: dict[str, Any] = {
        "users": len(histories),
        "games": n,
        "models": {
            name: {
                "means": {m: float(v.mean()) for m, v in values.items()},
                "coverage_at_10": metrics.coverage(ranked[name], n, 10),
            }
            for name, values in per_user.items()
        },
        "served_vs": {},
    }
    for name in baselines:
        report["served_vs"][name] = {
            m: asdict(
                paired(
                    per_user[name][m], per_user["served"][m], margin=margin, indices=idx, seed=seed
                )
            )
            for m in ("ndcg_at_10", "recall_at_20")
        }
    return report
