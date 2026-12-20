"""Retrieval over the catalogue's games and its fusion with taste (ADR-0023)."""

from __future__ import annotations

import numpy as np
import pytest

from whyfinder.rag.games import (
    build,
    build_with_dense,
    decode_dense,
    document,
    encode_dense,
    field_tokens,
    with_taste,
)
from whyfinder.rag.lsa import Lsa

GAMES = [
    {
        "title": "Stardew Valley",
        "tags": ["Farming Sim", "Cozy", "Co-op"],
        "genres": ["RPG"],
        "developer": "ConcernedApe",
        "publisher": None,
    },
    {
        "title": "Hades",
        "tags": ["Roguelike", "Action"],
        "genres": ["Action"],
        "developer": "Supergiant",
        "publisher": None,
    },
    {
        "title": "Factorio",
        "tags": ["Automation", "Base Building"],
        "genres": ["Strategy"],
        "developer": "Wube",
        "publisher": None,
    },
    {
        "title": "Farm Together",
        "tags": ["Farming Sim", "Co-op", "Relaxing"],
        "genres": ["Casual"],
        "developer": "Milkstone",
        "publisher": None,
    },
    {
        "title": "Dead Cells",
        "tags": ["Roguelike", "Metroidvania"],
        "genres": ["Action"],
        "developer": "Motion Twin",
        "publisher": None,
    },
    {
        "title": "Satisfactory",
        "tags": ["Automation", "Co-op", "Base Building"],
        "genres": ["Strategy"],
        "developer": "Coffee Stain",
        "publisher": None,
    },
]
DESCRIPTIONS = [
    "Inherit your grandfather's old farm plot and grow crops with friends.",
    "Battle out of the underworld in this rogue-like dungeon crawler.",
    "Build and maintain factories, automate production and defend the base.",
    "Build the farm of your dreams together with friends in cozy online co-op.",
    "A rogue-lite metroidvania action platformer.",
    "Build huge factories with friends on an alien planet.",
]


@pytest.fixture(scope="module")
def index():  # type: ignore[no-untyped-def]
    return build(GAMES, DESCRIPTIONS, dim=4, min_df=1, seed=3)


def test_documents_weigh_title_and_tags_double() -> None:
    fields = field_tokens(GAMES[0], DESCRIPTIONS[0])
    doc = document(fields)
    assert doc.count("stardew") == 2
    assert doc.count("cozy") == 2
    assert "concernedape" in fields["studios"]


def test_a_question_finds_the_games_that_match_and_says_where(index) -> None:  # type: ignore[no-untyped-def]
    hits = index.search("cozy farming co-op")
    top = [h.game for h in hits[:2]]
    assert set(top) == {0, 3}
    first = next(h for h in hits if h.game == 0)
    found = {m.term: m.fields for m in first.matches}
    assert found["cozy"] == ("tags",)
    assert "farming" in found
    assert first.sparse_rank is not None


def test_filters_and_empty_questions(index) -> None:  # type: ignore[no-untyped-def]
    allowed = np.array([False, False, False, True, False, False])
    assert [h.game for h in index.search("farming", allowed=allowed)] == [3]
    assert index.search("the and of") == []


def test_taste_reorders_but_never_adds_or_returns_owned_games(index) -> None:  # type: ignore[no-untyped-def]
    hits = index.search("co-op base building factories")
    retrieved = [h.game for h in hits]
    scores = np.zeros(len(GAMES))
    scores[3] = 5.0  # the model likes Farm Together a lot
    scores[1] = 9.0  # and Hades, which the question did not retrieve
    fused = with_taste(hits, scores, owned={5})
    games = [g for g, _ in fused]
    assert 5 not in games
    assert set(games) == set(retrieved) - {5}
    # Liked by the model, Farm Together rises; the rest keep their retrieval order.
    assert games.index(3) <= [g for g in retrieved if g != 5].index(3)
    unliked = [g for g in games if scores[g] == 0.0 and g != 1]
    assert unliked == [g for g in retrieved if g in unliked]
    assert [g for g, _ in with_taste(hits, None, owned=set())] == retrieved


def test_one_description_per_game() -> None:
    with pytest.raises(ValueError, match="one description"):
        build(GAMES, DESCRIPTIONS[:2])


def test_the_shipped_space_round_trips_and_keeps_its_meaning(index) -> None:  # type: ignore[no-untyped-def]
    assert isinstance(index.dense, Lsa)
    meta, payload = encode_dense(index.dense, index.unit)
    assert meta["dim"] == 4
    assert meta["games"] == len(GAMES)
    assert len(payload) == 4 * (len(meta["terms"]) + len(GAMES))
    assert [index.dense.vocabulary[t] for t in meta["terms"]] == list(range(len(meta["terms"])))
    dense = decode_dense(meta, payload)
    # int8 costs a little precision and nothing else: the same directions, near-unit vectors.
    docs = [document(field_tokens(g, d)) for g, d in zip(GAMES, DESCRIPTIONS, strict=True)]
    exact, shipped = index.dense.embed(docs), dense.embed(docs)
    assert np.all(np.sum(exact * shipped, axis=1) > 0.99)
    assert np.allclose(np.linalg.norm(dense.unit, axis=1), 1.0, atol=0.03)
    # Everything the browser reads is float32 or int8 already, so a second trip changes nothing.
    again = decode_dense(*encode_dense(dense, dense.unit))  # type: ignore[arg-type]
    assert np.array_equal(again.unit, dense.unit)
    assert np.array_equal(again.components, dense.components)


def test_search_with_the_shipped_space_finds_what_the_exact_one_does(index) -> None:  # type: ignore[no-untyped-def]
    assert isinstance(index.dense, Lsa)
    shipped = build_with_dense(
        GAMES, DESCRIPTIONS, decode_dense(*encode_dense(index.dense, index.unit))
    )
    for q in ("cozy farming co-op", "roguelike action", "automation factories"):
        assert {h.game for h in shipped.search(q)[:2]} == {h.game for h in index.search(q)[:2]}
    hits = shipped.search("automation factories")
    assert any(h.dense_rank is not None for h in hits)


def test_a_shipped_space_must_fit_its_files(index) -> None:  # type: ignore[no-untyped-def]
    assert isinstance(index.dense, Lsa)
    meta, payload = encode_dense(index.dense, index.unit)
    with pytest.raises(ValueError, match=r"ask\.bin is"):
        decode_dense(meta, payload[:-1])
    dense = decode_dense(meta, payload)
    with pytest.raises(ValueError, match="one game vector per game"):
        build_with_dense(GAMES[:5], DESCRIPTIONS[:5], dense)
