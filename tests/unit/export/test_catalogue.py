"""The served catalogue (ADR-0022): built offline, rows in shards, exactly the blend both engines
compute, newer games reached through the graph only."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from tests.conftest import NEW_GAMES, PARAMS_YAML
from whyfinder.cli import app
from whyfinder.core.blend import blend, scale_constant, top_k_rows
from whyfinder.core.ease import ease
from whyfinder.export.catalogue import (
    CatalogueParams,
    _text,
    build_catalogue,
    decode_coplay,
    decode_shard,
    encode_shard,
    place,
    select_games,
)
from whyfinder.export.demo import cosine, gram
from whyfinder.graph.build import GameInfo, Weights
from whyfinder.graph.ppr import pi_rows

EXTRA = """recency: {half_life_days: 180}
ease: {lambda: 20.0}
graph:
  restart_alpha: 0.15
  push_eps: 1.0e-6
  top_m: 200
  tags_per_game: 20
  coplay_per_game: 4
  weights: {tag: 1.0, developer: 1.0, publisher: 0.5, coplay: 1.0}
blend: {beta: 0.4, top_k_per_row: 500}
dpp: {candidates: 100, theta: 1.0}
eval: {k: 10, max_users: 50, bootstrap_resamples: 100}
demo: {games: 8, layout_neighbors: 3, layout_iterations: 20}
rag:
  lsa: {dim: 8, min_df: 1}
  bm25: {k1: 1.2, b: 0.75}
catalogue:
  lsa_dim: 8
  played: 14
  new_min_reviews: 1000
  new_max: 5
  row_k: 6
  shard_games: 4
  layout_neighbors: 3
"""


@pytest.fixture
def built(kaggle_raw_dir: Path) -> Path:
    root = kaggle_raw_dir.parents[1]
    params = PARAMS_YAML.replace("source: ucsd", "source: kaggle").replace(
        "parse_tolerance: 0.01", "parse_tolerance: 0.05"
    )
    (root / "params.yaml").write_text(params + EXTRA)
    old = Path.cwd()
    os.chdir(root)
    try:
        for args in (
            ["data", "parse"],
            ["data", "clean"],
            ["data", "kcore"],
            ["data", "split"],
            ["export", "demo"],
            ["export", "catalogue"],
        ):
            result = CliRunner().invoke(app, args)
            assert result.exit_code == 0, result.output
        yield root  # type: ignore[misc]
    finally:
        os.chdir(old)


def params(**overrides: object) -> CatalogueParams:
    base: dict[str, object] = {
        "played": 14,
        "new_min_reviews": 1000,
        "new_max": 5,
        "row_k": 6,
        "shard_games": 4,
        "layout_neighbors": 3,
        "lam": 20.0,
        "beta": 0.4,
        "alpha": 0.15,
        "eps": 1e-6,
        "top_m": 200,
        "tags_per_game": 20,
        "coplay_per_game": 4,
        "weights": Weights(),
        "half_life": 180.0,
    }
    base.update(overrides)
    return CatalogueParams(**base)  # type: ignore[arg-type]


def test_the_export_writes_a_catalogue_the_browser_can_read(built: Path) -> None:
    out = built / "data" / "export" / "catalogue"
    manifest = json.loads((out / "catalogue.json").read_text())
    n = manifest["n"]
    assert n == len(manifest["games"]["id"]) == 14 + len(NEW_GAMES)
    assert manifest["games"]["id"] == sorted(manifest["games"]["id"])
    assert sum(manifest["games"]["new"]) == len(NEW_GAMES)
    assert manifest["shards"]["count"] == len(list((out / "rows").glob("*.bin"))) == -(-n // 4)
    docs = json.loads((out / "docs.json").read_text())
    assert docs["ids"] == manifest["games"]["id"]
    # The slice's games keep the slice's positions, so both maps agree.
    slice_ = json.loads((built / "data" / "export" / "demo-slice.json").read_text())
    where = dict(
        zip(
            manifest["games"]["id"],
            zip(manifest["games"]["x"], manifest["games"]["y"], strict=True),
            strict=True,
        )
    )
    for g in slice_["games"]:
        assert where[g["id"]] == pytest.approx((g["x"], g["y"]), abs=1e-5)
    assert all(0.02 <= v <= 0.98 for v in manifest["games"]["x"] + manifest["games"]["y"])


def _reference(
    train: pd.DataFrame, games: pd.DataFrame, ids: np.ndarray, p: CatalogueParams
) -> np.ndarray:
    """The dense model the slice engine builds, on float32-rounded B, Π and co-play weights, cut to
    row_k."""
    from whyfinder.graph.build import build_graph_from_coplay, coplay_neighbours

    G, _ = gram(train, ids, p.half_life)
    G = np.asarray(G, dtype=np.float64)
    B = ease(G, p.lam).astype(np.float32).astype(np.float64)
    S = cosine(G)
    coplay = [
        [(j, float(np.float32(S[i, j]))) for j in row]
        for i, row in enumerate(coplay_neighbours(S, p.coplay_per_game))
    ]
    meta = games.set_index("game").loc[ids]
    infos = [
        GameInfo(tags=list(t)[: p.tags_per_game], developer=_text(d), publisher=_text(q))
        for t, d, q in zip(meta["tags"], meta["developer"], meta["publisher"], strict=True)
    ]
    graph = build_graph_from_coplay(infos, coplay, weights=p.weights, tags_per_game=p.tags_per_game)
    Pi = pi_rows(graph, alpha=p.alpha, eps=p.eps, top_m=p.top_m)[0]
    Pi = Pi.astype(np.float32).astype(np.float64)
    return top_k_rows(blend(B, Pi, p.beta, scale_constant(B), scale_constant(Pi)), p.row_k)


def test_rows_equal_the_dense_blend_when_every_game_is_played(built: Path) -> None:
    processed = built / "data" / "processed"
    train = pd.read_parquet(processed / "train.parquet")
    games = pd.read_parquet(processed / "games.parquet")
    p = params(new_max=0)
    cat = build_catalogue(train, games, params=p, cutoff="2099-01-01", anchors={})
    assert cat.played.all()
    want = _reference(train, games, cat.ids, p)
    for j in range(cat.n):
        cols, values = cat.m_row(j, p.beta)
        row = np.zeros(cat.n)
        row[cols] = values
        np.testing.assert_array_equal(row, want[j])


def test_newer_games_have_graph_rows_only(built: Path) -> None:
    processed = built / "data" / "processed"
    train = pd.read_parquet(processed / "train.parquet")
    games = pd.read_parquet(processed / "games.parquet")
    split = json.loads((built / "data" / "split.json").read_text())
    p = params()
    cat = build_catalogue(train, games, params=p, cutoff=str(split["t1"]), anchors={})
    new = [i for i, g in enumerate(cat.ids) if g in NEW_GAMES]
    assert len(new) == len(NEW_GAMES)
    assert not cat.played[new].any()
    for j in new:
        assert (cat.b[j] == 0.0).all()
        assert len(cat.cols[j]) > 0  # reached through its tags and studios
    for j in np.flatnonzero(cat.played):
        assert (cat.b[j][np.isin(cat.cols[j], new)] == 0.0).all()
    for j in range(cat.n):
        assert len(cat.cols[j]) <= p.row_k
        assert j not in set(cat.cols[j].tolist())
        assert (np.diff(cat.cols[j]) > 0).all()


def test_scores_are_exact_sums_of_contributions(built: Path) -> None:
    processed = built / "data" / "processed"
    cat = build_catalogue(
        pd.read_parquet(processed / "train.parquet"),
        pd.read_parquet(processed / "games.parquet"),
        params=params(),
        cutoff="2020-01-01",
        anchors={},
    )
    history = [(0, 2.5), (3, 1.0), (cat.n - 1, 3.2)]
    score = np.zeros(cat.n)
    for j, x in history:
        cols, values = cat.m_row(j, 0.4)
        score[cols] += x * values
    for pick in range(cat.n):
        parts = []
        for j, x in history:
            cols, _ = cat.m_row(j, 0.4)
            hit = np.flatnonzero(cols == pick)
            if hit.size:
                e = x * (0.4 * (cat.b[j][hit[0]] / cat.c_B))
                g = x * (0.6 * (cat.pi[j][hit[0]] / cat.c_Pi))
                parts.append(e + g)
        assert abs(sum(parts) - score[pick]) <= 1e-9


def test_shards_round_trip() -> None:
    cols = [np.array([1, 5, 9]), np.array([], dtype=np.int64), np.array([0])]
    b = [np.array([0.5, -1.25, 0.0]), np.array([]), np.array([3.0])]
    pi = [np.array([0.0, 0.1, 0.2]), np.array([]), np.array([0.0])]
    back = decode_shard(encode_shard(cols, b, pi))
    for got, want in zip(back, (cols, b, pi), strict=True):
        for g, w in zip(got, want, strict=True):
            np.testing.assert_array_equal(g, np.asarray(w, dtype=np.float32).astype(g.dtype))
    with pytest.raises(ValueError, match="bytes"):
        decode_shard(encode_shard(cols, b, pi) + b"x")


def test_placement_is_deterministic_and_inside_the_map() -> None:
    ids = np.array([1, 2, 3, 4])
    neighbours = [[(1, 1.0)], [(0, 1.0)], [(0, 0.5), (1, 0.5)], []]
    a = place({1: (0.3, 0.3)}, ids, [0, 1, 2, 3], neighbours)
    b = place({1: (0.3, 0.3)}, ids, [0, 1, 2, 3], neighbours)
    np.testing.assert_array_equal(a, b)
    assert tuple(a[0]) == (0.3, 0.3)
    assert np.linalg.norm(a[1] - a[0]) < 0.03  # beside its only neighbour
    assert ((a >= 0.02) & (a <= 0.98)).all()


def test_selection_counts_only_newer_well_reviewed_unplayed_games() -> None:
    train = pd.DataFrame({"user": ["a", "a", "b"], "game": [1, 2, 1]})
    games = pd.DataFrame(
        {
            "game": [1, 2, 3, 4, 5],
            "release_date": [
                "2015-01-01",
                "2016-01-01",
                "Jun 1, 2024",
                "Jun 1, 2024",
                "2010-01-01",
            ],
            "release_year": [2015, 2016, 2024, 2024, 2010],
            "positive": [10, 10, 5000, 10, 9000],
            "negative": [0, 0, 100, 0, 0],
        }
    )
    ids, played, plays = select_games(
        train, games, played=2, new_min_reviews=1000, new_max=5, cutoff="2023-01-01"
    )
    assert ids.tolist() == [1, 2, 3]
    assert played.tolist() == [True, True, False]
    assert plays.tolist() == [2, 1, 0]


def test_the_graph_rebuilds_exactly_from_the_export(built: Path) -> None:
    from whyfinder.graph.build import build_graph_from_coplay

    processed = built / "data" / "processed"
    games = pd.read_parquet(processed / "games.parquet")
    p = params()
    cat = build_catalogue(
        pd.read_parquet(processed / "train.parquet"),
        games,
        params=p,
        cutoff="2020-01-01",
        anchors={},
    )
    out = built / "data" / "export" / "catalogue"
    coplay = decode_coplay((out / "graph.bin").read_bytes())
    meta = games.set_index("game").loc[cat.ids]
    infos = [
        GameInfo(tags=list(t)[: p.tags_per_game], developer=_text(d), publisher=_text(q))
        for t, d, q in zip(meta["tags"], meta["developer"], meta["publisher"], strict=True)
    ]
    rebuilt = build_graph_from_coplay(
        infos, coplay, weights=p.weights, tags_per_game=p.tags_per_game
    )
    for name in ("indptr", "indices", "weights", "degree"):
        np.testing.assert_array_equal(getattr(rebuilt, name), getattr(cat.graph, name))


FIXTURE = Path(__file__).resolve().parents[3] / "web/src/engine/__fixtures__/catalogue"
GOLDEN_FIXTURE_HISTORIES = (
    (("Game 100", 30.0), ("Game 103", 5.0)),
    (("Game 101", 50.0), ("Game 108", 2.0), ("Game 113", 12.0)),
    (("Game 5000", 10.0),),  # newer than the play data: graph rows only
)


def _fixture_files(built: Path) -> dict[str, bytes]:
    """The exported catalogue plus the Python goldens the browser engine must reproduce."""
    from whyfinder.export.catalogue import decode_coplay, decode_shard
    from whyfinder.export.model import Model, dpp_features, goldens
    from whyfinder.graph.build import build_graph_from_coplay
    from whyfinder.rerank.dpp import tfidf_vectors

    out = built / "data" / "export" / "catalogue"
    manifest = json.loads((out / "catalogue.json").read_text())
    n, g, names = manifest["n"], manifest["games"], manifest["names"]
    studio = lambda k: names["studios"][k] if k >= 0 else None  # noqa: E731
    games = [
        {
            "title": g["title"][i],
            "tags": [names["tags"][k] for k in g["tags"][i]],
            "genres": [names["genres"][k] for k in g["genres"][i]],
            "developer": studio(g["developer"][i]),
            "publisher": studio(g["publisher"][i]),
            "id": g["id"][i],
        }
        for i in range(n)
    ]
    B, Pi = np.zeros((n, n)), np.zeros((n, n))
    shards = sorted((out / "rows").glob("*.bin"))
    j = 0
    for shard in shards:
        for cols, b, pi in zip(*decode_shard(shard.read_bytes()), strict=True):
            B[j, cols], Pi[j, cols] = b, pi
            j += 1
    params = manifest["params"]
    beta, c_B, c_Pi = params["beta"], manifest["cB"], manifest["cPi"]
    M = beta * (B / c_B) + (1.0 - beta) * (Pi / c_Pi)
    np.fill_diagonal(M, 0.0)
    infos = [GameInfo(x["tags"], x["developer"], x["publisher"]) for x in games]
    graph = build_graph_from_coplay(
        infos,
        decode_coplay((out / "graph.bin").read_bytes()),
        weights=Weights(**params["weights"]),
        tags_per_game=params["tagsPerGame"],
    )
    model = Model(
        params=params,
        games=games,
        G=np.zeros((n, n)),
        B=B,
        graph=graph,
        Pi=Pi,
        c_B=c_B,
        c_Pi=c_Pi,
        M=M,
        vectors=tfidf_vectors(dpp_features(games)),
        timings={},
        truncation_loss=np.zeros(n),
    )
    build = {k: manifest["build"][k] for k in ("games", "played", "new")}  # no timings
    files = {"catalogue.json": json.dumps({**manifest, "build": build}, sort_keys=True).encode()}
    files["graph.bin"] = (out / "graph.bin").read_bytes()
    files["docs.json"] = (out / "docs.json").read_bytes()
    files["ask.json"] = (out / "ask.json").read_bytes()
    files["ask.bin"] = (out / "ask.bin").read_bytes()
    for shard in shards:
        files[f"rows/{shard.name}"] = shard.read_bytes()
    cases = goldens(model, GOLDEN_FIXTURE_HISTORIES)
    files["goldens.json"] = json.dumps(cases, sort_keys=True).encode()
    files["ask-goldens.json"] = json.dumps(_ask_goldens(games, out), sort_keys=True).encode()
    return files


def _ask_goldens(games: list[dict[str, object]], out: Path) -> dict[str, object]:
    """What the browser's ask box twin must reproduce: tokens, BM25 rankings and sentences."""
    from whyfinder.rag.answer import PickFacts, shares, template
    from whyfinder.rag.bm25 import build as build_bm25
    from whyfinder.rag.games import Match, build_with_dense, decode_dense, document, field_tokens
    from whyfinder.rag.games import words as tokenize

    descriptions = json.loads((out / "docs.json").read_text())["docs"]
    docs = [document(field_tokens(g, d)) for g, d in zip(games, descriptions, strict=True)]
    index = build_bm25(docs)
    dense = decode_dense(json.loads((out / "ask.json").read_text()), (out / "ask.bin").read_bytes())
    hybrid = build_with_dense(games, descriptions, dense)
    texts = [
        "Caf\u00e9 co-op RPG\u2019s \u201ccozy\u201d farming, 2D! a I x",
        "Roguelike & horror games",
        "Studio 3 strategy",
    ]
    facts = [
        PickFacts(
            1,
            "Game 101",
            (Match("coop", ("tags",)), Match("indie", ("tags", "genres"))),
            (("Game 100", 62), ("Game 103", 20)),
            False,
        ),
        PickFacts(14, "Game 5000", (Match("roguelike", ("tags",)),), (), True),
        PickFacts(3, "Game 103", (), (), False),
    ]
    return {
        "tokens": {t: tokenize(t) for t in texts},
        "bm25": {q: [[d, round(sc, 12)] for d, sc in index.top(tokenize(q), 10)] for q in texts},
        "embed": {q: [round(float(x), 12) for x in dense.embed([tokenize(q)])[0]] for q in texts},
        "hybrid": {
            q: [
                [h.game, round(h.score, 12), h.sparse_rank, h.dense_rank]
                for h in hybrid.search(q, 10)
            ]
            for q in texts
        },
        "sentences": [
            {
                "title": f.title,
                "matches": [[m.term, list(m.fields)] for m in f.matches],
                "reasons": [list(r) for r in f.reasons],
                "new": f.new,
                "sentence": template(f),
            }
            for f in facts
        ],
        "shares": [
            [
                [["A", 3.0], ["B", 1.0], ["C", -0.5]],
                4.0,
                [list(x) for x in shares([("A", 3.0), ("B", 1.0), ("C", -0.5)], 4.0)],
            ],
            [
                [["A", 1.0], ["B", 1.0]],
                8.0,
                [list(x) for x in shares([("A", 1.0), ("B", 1.0)], 8.0)],
            ],
        ],
    }


def test_the_browser_fixture_matches_the_python_build(built: Path) -> None:
    """web/src/engine/__fixtures__/catalogue is what the TypeScript catalogue engine is tested on.
    Regenerate it with WHYFINDER_WRITE_FIXTURES=1 when the build changes on purpose."""
    files = _fixture_files(built)
    if os.environ.get("WHYFINDER_WRITE_FIXTURES") == "1":
        for name, data in files.items():
            (FIXTURE / name).parent.mkdir(parents=True, exist_ok=True)
            (FIXTURE / name).write_bytes(data)
    goldens = json.loads(files["goldens.json"])
    assert len(goldens["cases"]) == len(GOLDEN_FIXTURE_HISTORIES)
    for name, data in files.items():
        committed = (FIXTURE / name).read_bytes()
        if name in ("goldens.json", "ask-goldens.json"):
            # Computed floats may differ in the last bits between BLAS builds and Python versions.
            _close(json.loads(committed), json.loads(data), name)
        elif name == "ask.bin":
            # int8 from an SVD: a last-bit difference may round a value one step the other way.
            a = np.frombuffer(committed, dtype=np.int8).astype(int)
            b = np.frombuffer(data, dtype=np.int8).astype(int)
            assert a.shape == b.shape, "ask.bin is stale: regenerate the fixture"
            assert np.abs(a - b).max(initial=0) <= 1, "ask.bin is stale: regenerate the fixture"
        elif name == "ask.json":
            _close(json.loads(committed), json.loads(data), name, rel=1e-6)
        else:
            assert committed == data, f"{name} is stale: regenerate the fixture"


def _close(a: object, b: object, where: str, rel: float = 1e-9) -> None:
    """Equal JSON, numbers within `rel` relative (picks, IDs and text exactly)."""
    if isinstance(a, dict) and isinstance(b, dict):
        assert a.keys() == b.keys(), f"{where}: keys differ"
        for k in a:
            _close(a[k], b[k], f"{where}.{k}", rel)
    elif isinstance(a, list) and isinstance(b, list):
        assert len(a) == len(b), f"{where}: lengths differ: regenerate the fixture"
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _close(x, y, f"{where}[{i}]", rel)
    elif isinstance(a, float) or isinstance(b, float):
        assert isinstance(a, int | float), where
        assert isinstance(b, int | float), where
        assert abs(a - b) <= rel * max(1.0, abs(b)), f"{where}: {a} != {b}: regenerate the fixture"
    else:
        assert a == b, f"{where}: {a!r} != {b!r}: regenerate the fixture"


def test_a_header_image_is_kept_only_where_the_usual_address_misses() -> None:
    from whyfinder.export.catalogue import steam_art

    usual = "https://cdn.akamai.steamstatic.com/steam/apps/620/header.jpg?t=1610490805"
    assert steam_art(620, usual) is None
    assert (
        steam_art(
            620, "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/620/header.jpg"
        )
        is None
    )
    hashed = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2358720/0b5f/header.jpg?t=1"
    assert (
        steam_art(2358720, hashed)
        == "shared.akamai.steamstatic.com/store_item_assets/steam/apps/2358720/0b5f/header.jpg"
    )
    # Another game's usual address is not this game's.
    assert steam_art(10, usual) == "cdn.akamai.steamstatic.com/steam/apps/620/header.jpg"
    # Off Steam's CDN, or missing: the browser uses the usual address.
    assert steam_art(620, "https://cdn.example/620/header.jpg") is None
    assert steam_art(620, "http://cdn.akamai.steamstatic.com/steam/apps/620/x.jpg") is None
    assert steam_art(620, None) is None
    assert steam_art(620, "") is None
