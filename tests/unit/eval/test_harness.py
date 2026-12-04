from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tests.unit.eval.data import synthetic
from whyfinder.core.baselines import gram
from whyfinder.eval.harness import MODELS, eval_set, evaluate, half_life, model_gram, top_n
from whyfinder.params import load_params


def params() -> dict:
    p = load_params()
    p["ials"].update({"factors": 4, "sweeps": 3})
    p["graph"]["top_m"] = 20
    p["blend"]["top_k_per_row"] = 20
    p["dpp"]["candidates"] = 15
    return p


def test_eval_set_keeps_users_with_history_and_held_out_games_inside_the_cap() -> None:
    train, valid, _ = synthetic()
    valid = pd.concat(
        [
            valid,
            pd.DataFrame([("ffffffff", 100, 1.0), ("00000000", 999, 1.0)], columns=valid.columns),
        ]
    )
    es = eval_set(train, valid, item_cap=32, alpha=1.0, eps=1.0)
    assert "ffffffff" not in es.users  # no train history
    assert es.users == sorted(es.users)
    assert len(es.users) == len(es.relevant) == len(es.rows)
    first = es.users[0]
    cols = {
        int(np.flatnonzero(es.game_ids == g)[0])
        for g in valid.loc[valid["user"] == first, "game"]
        if g in set(es.game_ids)
    }
    assert es.relevant[0] == cols
    assert len(eval_set(train, valid, item_cap=32, alpha=1.0, eps=1.0, max_users=7).users) == 7


def test_top_n_drops_owned_games_and_breaks_ties_by_game_id() -> None:
    scores = np.array([0.5, 0.9, 0.5, 0.9, 0.1])
    ids = np.array([50, 40, 30, 41, 10])
    assert top_n(scores, set(), ids, 3) == [1, 3, 2]
    assert top_n(scores, {1}, ids, 3) == [3, 2, 0]
    assert top_n(scores, {0, 1, 2, 3, 4}, ids, 3) == []


def test_every_model_is_scored_on_the_same_users() -> None:
    train, valid, games = synthetic()
    es = eval_set(train, valid, item_cap=32, alpha=1.0, eps=1.0)
    report = evaluate(es, games, params(), seed=1)
    assert list(report["models"]) == list(MODELS)
    for name, block in report["models"].items():
        for metric, values in block["per_user"].items():
            assert len(values) == len(es.users), (name, metric)
        assert 0.0 <= block["means"]["ndcg_at_10"] <= 1.0
        assert 0.0 < block["coverage_at_10"] <= 1.0
    means = {n: b["means"]["ndcg_at_10"] for n, b in report["models"].items()}
    # The clusters are easy: co-play models must beat popularity here.
    assert means["ease"] > means["popularity"]
    assert means["itemknn"] > means["popularity"]
    assert report["models"]["ials"]["info"]["losses"] == sorted(
        report["models"]["ials"]["info"]["losses"], reverse=True
    )


def test_evaluate_runs_a_subset_and_rejects_unknown_models() -> None:
    train, valid, games = synthetic()
    es = eval_set(train, valid, item_cap=32, alpha=1.0, eps=1.0, max_users=20)
    report = evaluate(es, games, params(), seed=1, only=("popularity", "ease"))
    assert list(report["models"]) == ["popularity", "ease"]
    with pytest.raises(ValueError, match="unknown model"):
        evaluate(es, games, params(), seed=1, only=("magic",))


def test_peak_memory_counts_the_build_and_leaves_tracing_as_it_was() -> None:
    import tracemalloc

    from whyfinder.eval.harness import peak_memory

    out, peak = peak_memory(lambda: np.ones((512, 512)))
    assert out.shape == (512, 512)
    assert peak >= 512 * 512 * 8
    assert not tracemalloc.is_tracing()
    tracemalloc.start()
    try:
        _, inner = peak_memory(lambda: np.zeros(1000))
        assert inner >= 8000
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


def test_peak_memory_stops_tracing_when_the_build_fails() -> None:
    import tracemalloc

    from whyfinder.eval.harness import peak_memory

    def boom() -> np.ndarray:
        raise ValueError("no")

    with pytest.raises(ValueError, match="no"):
        peak_memory(boom)
    assert not tracemalloc.is_tracing()


def dated(train: pd.DataFrame) -> pd.DataFrame:
    """Give the synthetic interactions dates spread over two years, oldest first per user."""
    days = (np.arange(len(train)) * 37) % 730
    return train.assign(date=pd.Timestamp("2017-05-31") - pd.to_timedelta(days, unit="D"))


def test_recency_weighting_changes_only_the_models_built_on_co_occurrence() -> None:
    train, valid, games = synthetic()
    es = eval_set(dated(train), valid, item_cap=32, alpha=1.0, eps=1.0)
    p_on, p_off = params(), params()
    p_off["recency"]["half_life_days"] = None
    on = evaluate(es, games, p_on, seed=1, only=("popularity", "itemknn", "ease", "blend"))
    off = evaluate(es, games, p_off, seed=1, only=("popularity", "itemknn", "ease", "blend"))
    for name in ("popularity", "itemknn"):
        assert on["models"][name]["per_user"] == off["models"][name]["per_user"]
    assert on["models"]["ease"]["per_user"] != off["models"]["ease"]["per_user"]
    assert on["models"]["blend"]["info"]["recency_half_life_days"] == 180.0
    assert off["models"]["blend"]["info"]["recency_half_life_days"] is None


def test_model_gram_is_the_plain_gram_when_off_or_when_every_play_is_equally_old() -> None:
    train, valid, _ = synthetic()
    es = eval_set(train, valid, item_cap=32, alpha=1.0, eps=1.0)
    plain = gram(es.X)
    np.testing.assert_array_equal(model_gram(es, None), plain)
    assert model_gram(es, None, plain=plain) is plain
    np.testing.assert_array_equal(model_gram(es, 30.0), plain)  # no dates: neutral weights
    same_day = eval_set(
        train.assign(date=pd.Timestamp("2017-05-31")), valid, item_cap=32, alpha=1.0, eps=1.0
    )
    np.testing.assert_allclose(model_gram(same_day, 30.0), plain, rtol=0, atol=1e-12)
    assert half_life({"recency": {"half_life_days": 90}}) == 90.0
    assert half_life({}) is None
