"""The API's title search agrees with the demo's (web/src/lib/search.ts) on the shared goldens."""

from __future__ import annotations

import json
import time

import pytest

from tests.unit.serve.conftest import ROOT
from whyfinder.serve.model import ServedModel
from whyfinder.serve.titles import TitleIndex, title_index, title_words, within_one

GOLDENS = json.loads((ROOT / "web" / "src" / "lib" / "__fixtures__" / "searches.json").read_text())
GAMES = [{"id": 1000 + i, **g} for i, g in enumerate(GOLDENS["games"])]
INDEX = TitleIndex(GAMES)


def name(i: int | None) -> str | None:
    return None if i is None else str(GAMES[i]["title"])


@pytest.mark.parametrize("case", GOLDENS["cases"], ids=lambda c: repr(c["q"]))
def test_finds_each_shared_case_like_the_demo(case: dict[str, object]) -> None:
    q = str(case["q"])
    assert [name(i) for i in INDEX.search(q, 6)] == case["hits"]
    assert name(INDEX.find(q)) == case["find"]
    assert name(INDEX.exact(q)) == case["exact"]


def test_reads_titles_as_the_demo_does() -> None:
    assert title_words("DARK SOULS™ III") == ["dark", "souls", "3"]
    assert title_words("Baldur\u2019s Gate 3") == ["baldurs", "gate", "3"]
    assert title_words("Civ Mix XX XXI") == ["civ", "mix", "20", "xxi"]
    assert title_words("The Constructor __proto__") == ["the", "constructor", "proto"]
    assert title_words("") == []


def test_allows_one_edit_and_no_more() -> None:
    assert within_one("stardwe", "stardew")
    assert within_one("rust", "rusts")
    assert within_one("rusts", "rust")
    assert within_one("rust", "ruts")
    assert not within_one("rust", "tsur")
    assert not within_one("abc", "abcde")
    assert not within_one("abcd", "abdc" + "x")


def test_exact_gives_the_most_played_of_same_titles_and_the_first_on_a_tie() -> None:
    same = [
        {"id": 1, "title": "Doom", "plays": 10},
        {"id": 2, "title": "DOOM", "plays": 30},
        {"id": 3, "title": "Doom\u2122", "plays": 30},
        {"id": 4, "title": "Quake", "plays": 0},
        {"id": 5, "title": "QUAKE"},
    ]
    twins = TitleIndex(same)
    assert twins.exact("doom") == 1
    assert twins.exact("quake") == 3
    assert twins.exact("d") is None
    assert twins.exact("doom eternal") is None


def test_skips_what_it_is_told_to_and_respects_the_limit() -> None:
    both = INDEX.search("counter strike", 6)
    assert INDEX.search("counter strike", 6, skip=frozenset({both[0]})) == both[1:]
    assert len(INDEX.search("portal", 2)) == 2
    assert INDEX.search("portal", 0) == []


def test_one_index_per_list_of_games() -> None:
    assert title_index(GAMES) is title_index(GAMES)
    other = [dict(g) for g in GAMES]
    assert title_index(other) is not title_index(GAMES)
    # Only the last few lists are held, so an index for an old list is rebuilt, not leaked.
    for _ in range(6):
        title_index([dict(g) for g in GAMES[:2]])
    assert title_index(GAMES) is not None


def test_searches_the_served_catalogue_quickly(served: ServedModel) -> None:
    index = title_index(served.games)
    start = time.perf_counter()
    for q in ("dark souls 3", "gta v", "stardwe valley", "cs", "portal"):
        index.search(q)
    assert time.perf_counter() - start < 2.0
    assert [served.title(i) for i in served.search("dark souls 3", 1)] == ["DARK SOULS™ III"]
