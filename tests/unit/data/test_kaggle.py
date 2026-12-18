"""Parsers for the Kaggle catalogue (ADR-0021) and the whole pipeline on it, through the CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest
from typer.testing import CliRunner

from tests.conftest import KAGGLE_GAMES, NEW_GAMES, PARAMS_YAML
from whyfinder.cli import app
from whyfinder.data.kaggle import CATALOGUE_SCHEMA, parse_catalogue, parse_recommendations, plain
from whyfinder.data.parse import REVIEW_SCHEMA, ParseError


def test_recommendations_keep_recommended_rows_in_the_review_columns(
    kaggle_raw_dir: Path, tmp_path: Path
) -> None:
    raw = kaggle_raw_dir / "recommendations" / "recommendations.csv"
    out = tmp_path / "reviews.parquet"
    stats = parse_recommendations(raw, out, tolerance=0.01)
    source = pd.read_csv(raw).dropna(subset=["review_id"])  # the short row is the malformed one
    source["is_recommended"] = source["is_recommended"].astype(bool)
    assert stats.malformed == 1
    assert stats.lines == len(source) + 1
    assert stats.not_recommended == int((~source["is_recommended"]).sum())
    assert stats.written == int(source["is_recommended"].sum())
    table = pq.read_table(out)
    assert table.schema == REVIEW_SCHEMA
    df = table.to_pandas()
    assert df["username"].map(type).eq(str).all()
    assert df["steam_user_id"].isna().all()
    assert df["early_access"].isna().all()
    first = source.loc[source["is_recommended"]].iloc[0]
    row = df.loc[df["review_id"] == first["review_id"]].iloc[0]
    assert (row["game"], row["hours"], row["date"], row["username"]) == (
        first["app_id"],
        first["hours"],
        first["date"],
        str(int(first["user_id"])),
    )


def test_recommendations_fail_past_the_tolerance(kaggle_raw_dir: Path, tmp_path: Path) -> None:
    raw = tmp_path / "bad.csv"
    raw.write_text(
        "app_id,helpful,funny,date,is_recommended,hours,user_id,review_id\n1,0,0\n2,0,0\n3,0,0,2020-01-01,true,1.0,1,1\n"
    )
    with pytest.raises(ParseError, match="2 of 3"):
        parse_recommendations(raw, tmp_path / "out.parquet", tolerance=0.1)


def test_catalogue_joins_three_sources_newer_metadata_first(
    kaggle_raw_dir: Path, tmp_path: Path
) -> None:
    r = kaggle_raw_dir
    out = tmp_path / "games.parquet"
    stats = parse_catalogue(
        r / "recommendations" / "games.csv",
        r / "recommendations" / "games_metadata.json",
        r / "catalogue" / "games.json",
        out,
        tolerance=0.1,
    )
    table = pq.read_table(out)
    assert table.schema == CATALOGUE_SCHEMA
    games = table.to_pandas().set_index("game")
    assert sorted(games.index) == sorted({*KAGGLE_GAMES, *NEW_GAMES})
    assert stats.written == len(games)
    assert stats.malformed == 1
    both, only_kaggle, new = KAGGLE_GAMES[0], KAGGLE_GAMES[-1], NEW_GAMES[0]
    assert games.loc[both, "title"] == f"Game {both}"  # FronkonGames' name wins
    assert games.loc[only_kaggle, "title"] == f"Kaggle Title {only_kaggle}"
    assert games.loc[only_kaggle, "description"] == f"Old description of {only_kaggle}."
    assert games.loc[only_kaggle, "sentiment"] == "Very Positive"
    assert pd.isna(games.loc[new, "sentiment"])
    assert games.loc[both, "description"] == f"A roguelike game & more about {both}."
    assert games.loc[101, "price"] == 0.0
    # Tags by votes, most first, ties by name; an empty FronkonGames list falls back to Kaggle's.
    assert list(games.loc[KAGGLE_GAMES[1], "tags"]) == ["Co-op", "Indie", "Strategy"]
    assert list(games.loc[both, "tags"]) == ["Action", "Indie"]
    assert games.loc[KAGGLE_GAMES[3], "early_access"]
    assert list(games.loc[both, "specs"]) == ["Single-player"]
    assert games.loc[both, "publisher"] == "Publisher 1, Co-publisher"
    assert pd.isna(games.loc[both, "metascore"])  # 0 means no score
    assert games.loc[new, "image"] == f"https://cdn.example/{new}/header.jpg"


def test_catalogue_must_be_keyed_by_app_id(kaggle_raw_dir: Path, tmp_path: Path) -> None:
    bad = tmp_path / "games.json"
    bad.write_text("[1, 2]")
    r = kaggle_raw_dir / "recommendations"
    with pytest.raises(ValueError, match="keyed by app ID"):
        parse_catalogue(r / "games.csv", r / "games_metadata.json", bad, tmp_path / "out.parquet")


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        (None, None),
        ("   ", None),
        ("<p></p>", None),
        ("Tom &amp; Jerry<br>run", "Tom & Jerry run"),
        ("word " * 200, ("word " * 80).strip() + "…"),
    ],
)
def test_plain_text(raw: object, want: str | None) -> None:
    assert plain(raw) == want


@pytest.fixture
def kaggle_workdir(kaggle_raw_dir: Path) -> Path:
    root = kaggle_raw_dir.parents[1]
    params = PARAMS_YAML.replace("source: ucsd", "source: kaggle")
    params = params.replace("parse_tolerance: 0.01", "parse_tolerance: 0.05")
    (root / "params.yaml").write_text(params)
    old = Path.cwd()
    os.chdir(root)
    yield root  # type: ignore[misc]
    os.chdir(old)


def test_the_pipeline_runs_unchanged_on_the_kaggle_catalogue(kaggle_workdir: Path) -> None:
    for stage in ["parse", "clean", "kcore", "split", "features", "subsample", "stats"]:
        result = CliRunner().invoke(app, ["data", stage])
        assert result.exit_code == 0, result.output
    stats = json.loads((kaggle_workdir / "data" / "stats.json").read_text())
    assert stats["parse"]["source"] == "kaggle"
    assert stats["parse"]["reviews"]["not_recommended"] > 0
    assert stats["parse"]["quote_reviews"]["written"] > 0  # the UCSD reviews kept for quotes
    assert stats["clean"]["dropped_unknown_game"] == 1
    assert stats["clean"]["date_max"] <= "2022-12-31"
    interim = kaggle_workdir / "data" / "interim"
    assert (interim / "ucsd_reviews.parquet").exists()
    assert (interim / "review_text.parquet").exists()
    games = pd.read_parquet(kaggle_workdir / "data" / "processed" / "games.parquet")
    assert {"description", "image", "positive", "negative", "release_year"} <= set(games.columns)
    assert set(NEW_GAMES) <= set(games["game"])  # in the catalogue though nobody played them


def test_fetch_asks_for_the_kaggle_sources(kaggle_workdir: Path) -> None:
    result = CliRunner().invoke(app, ["data", "fetch"], env={"KAGGLE_API_TOKEN": ""})
    assert result.exit_code != 0
    assert "no checksum recorded for recommendations/" in str(result.exception)


def test_object_items_decode_one_value_at_a_time(tmp_path: Path) -> None:
    from whyfinder.data.kaggle import iter_object_items

    path = tmp_path / "x.json"
    path.write_text(' { "1" : {"a": [1, {"b": "}"}]},\n "2":{} , "x": 3 }  ')
    assert list(iter_object_items(path)) == [("1", {"a": [1, {"b": "}"}]}), ("2", {}), ("x", 3)]
    path.write_text("{}")
    assert list(iter_object_items(path)) == []
    path.write_text('{"1": {} "2": {}}')
    with pytest.raises(ValueError, match="expected ','"):
        list(iter_object_items(path))
