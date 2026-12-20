"""The ask box over the served catalogue (ADR-0023): /ask on the browser engine's fixture."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.serving import PARAMS, ROOT
from whyfinder.serve.app import create_app
from whyfinder.serve.model import ServedModel

FIXTURE = ROOT / "web/src/engine/__fixtures__/catalogue"


@pytest.fixture(scope="module")
def catalogue() -> ServedModel:
    return ServedModel.load_catalogue(FIXTURE, PARAMS)


@pytest.fixture(scope="module")
def client(catalogue: ServedModel) -> TestClient:
    return TestClient(create_app(catalogue, git_sha="test"))


def test_the_catalogue_serves_the_same_picks_as_its_goldens(catalogue: ServedModel) -> None:
    goldens = json.loads((FIXTURE / "goldens.json").read_text())
    for case in goldens["cases"]:
        history = [(int(j), float(x)) for j, x in case["history"]]
        rec = catalogue.run(
            history,
            k=10,
            filters=__import__("whyfinder.serve.model", fromlist=["Filters"]).Filters(),
            diversity=True,
        )
        assert rec.picks == [p["pick"] for p in case["picks"]]
    assert catalogue.version == "blend-catalogue-1"


def test_a_question_alone_retrieves_matching_games_with_grounded_sentences(
    client: TestClient,
) -> None:
    r = client.post("/ask", json={"question": "roguelike horror", "k": 5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["retrieval"] == "bm25+lsa, fused with popularity by RRF"
    assert 1 <= len(body["picks"]) <= 5
    first = body["picks"][0]
    assert {m["term"] for m in first["matched"]} & {"roguelike", "horror"}
    assert first["sentence"].startswith(first["title"])
    assert first["written_by"] == "template"
    assert first["reasons"] == []
    assert all(p["rank"] == i for i, p in enumerate(body["picks"]))


def test_liked_games_fuse_taste_in_and_explain_shares(
    client: TestClient, catalogue: ServedModel
) -> None:
    liked = [str(catalogue.ids[0]), str(catalogue.ids[3])]
    r = client.post("/ask", json={"question": "co-op action", "liked_game_ids": liked})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["retrieval"].startswith("bm25+lsa, fused")
    assert body["liked_game_ids"] == liked
    assert not {p["game_id"] for p in body["picks"]} & set(liked)
    explained = [p for p in body["picks"] if p["reasons"]]
    assert explained, "some pick should owe its place to the liked games"
    for p in explained:
        assert "% of its score comes from" in p["sentence"]
        assert (
            abs(sum(x["share"] for x in p["reasons"]) - 1.0) < 1e-9
            or sum(x["share"] for x in p["reasons"]) <= 1.0
        )


def test_filters_in_the_question_hold(client: TestClient, catalogue: ServedModel) -> None:
    r = client.post("/ask", json={"question": "action, under $12"})
    assert r.status_code == 200
    for p in r.json()["picks"]:
        price = catalogue.games[catalogue.index[int(p["game_id"])]]["price"]
        assert price is not None
        assert price <= 12


def test_a_newer_game_says_how_it_was_reached(client: TestClient, catalogue: ServedModel) -> None:
    new = [i for i, g in enumerate(catalogue.games) if g.get("new")]
    title = catalogue.title(new[0])
    # Not the bare title: that would make it an anchor, one of your games, never a pick.
    r = client.post("/ask", json={"question": f"more about {catalogue.ids[new[0]]}"})
    picks = {p["title"]: p for p in r.json()["picks"]}
    assert picks[title]["newer_than_play_data"] is True
    assert "newer than the play data" in picks[title]["sentence"]


def test_the_slice_server_says_the_ask_box_needs_the_catalogue(served: ServedModel) -> None:
    r = TestClient(create_app(served, git_sha="test")).post("/ask", json={"question": "co-op"})
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize("question", ["", "   ", "\t\n", " \r\n "])
def test_ask_rejects_an_empty_or_blank_question(client: TestClient, question: str) -> None:
    r = client.post("/ask", json={"question": question})
    assert r.status_code == 422
    assert r.json()["errors"][0]["loc"] == ["body", "question"]


def test_ask_takes_a_question_with_spaces_around_it(client: TestClient) -> None:
    assert client.post("/ask", json={"question": "  co-op  "}).status_code == 200


def test_the_api_retrieves_with_the_space_the_browser_gets(catalogue: ServedModel) -> None:
    from whyfinder.rag.games import Dense

    assert catalogue.games_index is not None
    assert isinstance(catalogue.games_index.dense, Dense)
    goldens = json.loads((FIXTURE / "ask-goldens.json").read_text())
    for q, ranked in goldens["hybrid"].items():
        hits = catalogue.games_index.search(q, 10)
        assert [h.game for h in hits] == [d for d, *_ in ranked]


def test_a_catalogue_without_a_shipped_space_fits_one(tmp_path: Path) -> None:
    import shutil

    from whyfinder.rag.lsa import Lsa

    copy = tmp_path / "catalogue"
    shutil.copytree(FIXTURE, copy, ignore=shutil.ignore_patterns("ask.json", "ask.bin"))
    model = ServedModel.load_catalogue(copy, PARAMS)
    assert model.games_index is not None
    assert isinstance(model.games_index.dense, Lsa)
    assert model.games_index.search("roguelike horror")
