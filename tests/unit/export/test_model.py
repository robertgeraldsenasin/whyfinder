"""The model the API and the goldens are built from (export/model.py) must be the served model."""

from __future__ import annotations

import numpy as np
import pandas as pd

from whyfinder.core.blend import blend, top_k_rows
from whyfinder.export.demo import demo_slice
from whyfinder.export.model import build_model, model_params
from whyfinder.params import load_params


def plays(users: int = 80, games: int = 30) -> pd.DataFrame:
    rng = np.random.default_rng(5)
    rows = []
    for u in range(users):
        pool = [g for g in range(games) if g % 3 == u % 3] + list(rng.choice(games, 2))
        rows.extend((f"{u:016x}", 100 + int(g)) for g in rng.choice(pool, size=6, replace=False))
    return pd.DataFrame(rows, columns=["user", "game"]).drop_duplicates()


def catalogue(games: int = 30) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "game": np.arange(100, 100 + games, dtype="int64"),
            "title": [f"Game {i}" for i in range(games)],
            "developer": [f"Dev {i % 5}" for i in range(games)],
            "publisher": [f"Pub {i % 2}" for i in range(games)],
            "tags": [[f"tag{i % 7}", f"tag{i % 3}", "Indie"] for i in range(games)],
            "genres": [["Action"] for _ in range(games)],
            "release_year": [2010 + i % 9 for i in range(games)],
            "price": [4.99 * (i % 4) for i in range(games)],
        }
    )


def test_the_served_blend_keeps_top_k_per_row_like_the_harness_and_the_browser() -> None:
    # 30 games and k = 8: the truncation the browser engine applies has to happen here too, or
    # the API and the goldens score with entries the demo dropped (nothing was cut at k = n = 500).
    slice_ = demo_slice(
        plays(), catalogue(), n_games=30, tags_per_game=3, neighbors=4, iterations=30, split={}
    )
    params = model_params(load_params())
    params["topKPerRow"] = 8
    model = build_model(slice_, params)
    expected = top_k_rows(blend(model.B, model.Pi, params["beta"], model.c_B, model.c_Pi), 8)
    np.testing.assert_array_equal(model.M, expected)
    assert np.count_nonzero(model.M, axis=1).max() <= 8
    params["topKPerRow"] = 30
    untouched = build_model(slice_, params)
    np.testing.assert_array_equal(
        untouched.M, blend(untouched.B, untouched.Pi, params["beta"], untouched.c_B, untouched.c_Pi)
    )
