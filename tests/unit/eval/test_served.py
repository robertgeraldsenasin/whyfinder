"""The served catalogue's validation report (ADR-0022)."""

from __future__ import annotations

import numpy as np
import pytest

from whyfinder.eval.served import evaluate_served, rank_prior, rank_scores


def test_rankings_skip_owned_games_and_break_ties_by_id() -> None:
    ids = np.array([40, 10, 30, 20])
    assert rank_scores(np.array([1.0, 2.0, 2.0, 0.0]), {1}, ids, 5) == [2, 0]
    assert rank_prior(np.array([5.0, 5.0, 1.0, 9.0]), {3}, ids, 2) == [1, 0]


def rows(j: int) -> tuple[np.ndarray, np.ndarray]:
    # Game 0 points at 1, game 2 points at 3: a model that knows the answers.
    table = {0: (np.array([1]), np.array([1.0])), 2: (np.array([3]), np.array([2.0]))}
    return table.get(j, (np.array([], dtype=np.int64), np.array([])))


def test_a_model_that_knows_the_answers_beats_popularity() -> None:
    ids = np.arange(5)
    report = evaluate_served(
        rows,
        ids,
        [[(0, 1.0)], [(2, 1.0)], [(0, 1.0), (2, 0.5)]],
        [{1}, {3}, {1, 3}],
        {"popularity": np.array([0.0, 0.0, 0.0, 0.0, 9.0])},
        seed=1,
        resamples=50,
    )
    assert report["users"] == 3
    assert report["models"]["served"]["means"]["recall_at_20"] == 1.0
    assert report["models"]["popularity"]["means"]["ndcg_at_10"] < 1.0
    cmp = report["served_vs"]["popularity"]["ndcg_at_10"]
    assert cmp["delta"] > 0
    assert cmp["low"] <= cmp["delta"] <= cmp["high"]


def test_needs_users_and_matching_answers() -> None:
    with pytest.raises(ValueError, match="no users"):
        evaluate_served(rows, np.arange(3), [], [], {}, seed=0)
    with pytest.raises(ValueError, match="one set"):
        evaluate_served(rows, np.arange(3), [[(0, 1.0)]], [], {}, seed=0)
